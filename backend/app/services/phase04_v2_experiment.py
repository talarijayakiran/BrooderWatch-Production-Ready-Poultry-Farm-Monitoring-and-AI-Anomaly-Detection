from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline

from backend.app.services.anomaly_detection import validate_feature_frame
from backend.app.services.feature_engineering import FEATURE_COLUMNS, METADATA_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BENCHMARK_ROOT = PROJECT_ROOT / "data" / "benchmarks" / "expanded_v1"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "evaluation" / "experiments" / "phase04_v2"
LABEL_COLUMNS = (
    "record_id",
    "ground_truth",
    "scenario_type",
    "scenario_instance_id",
    "scenario_phase",
)
CONFIGURATIONS: tuple[dict[str, Any], ...] = (
    {
        "name": "current_200_auto",
        "n_estimators": 200,
        "max_samples": "auto",
        "contamination": "auto",
        "random_state": 42,
        "n_jobs": 1,
    },
    {
        "name": "more_trees_400_auto",
        "n_estimators": 400,
        "max_samples": "auto",
        "contamination": "auto",
        "random_state": 42,
        "n_jobs": 1,
    },
    {
        "name": "larger_sample_200_512",
        "n_estimators": 200,
        "max_samples": 512,
        "contamination": "auto",
        "random_state": 42,
        "n_jobs": 1,
    },
)
PARTITIONS = ("train", "validation")


def _read_csv_prefix(path: Path, row_count: int) -> pd.DataFrame:
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError(f"CSV has no header: {path.name}")
        rows = []
        for _ in range(row_count):
            try:
                row = next(reader)
            except StopIteration as exc:
                raise ValueError(
                    f"{path.name} ended before the requested train/validation rows"
                ) from exc
            rows.append(row)
    return pd.DataFrame(rows, columns=reader.fieldnames)


def load_train_validation_inputs(
    benchmark_root: Path = BENCHMARK_ROOT,
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    dict[str, Any],
]:
    """Read only the chronological train and validation prefixes, never holdout rows."""
    split = json.loads(
        (benchmark_root / "splits" / "split_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    partition_info = {
        name: split["partitions"][name]
        for name in PARTITIONS
    }
    train_count = int(partition_info["train"]["observation_count"])
    validation_count = int(partition_info["validation"]["observation_count"])
    feature_count = train_count + validation_count
    instance_count = sum(
        int(partition_info[name]["scenario_instance_count"])
        for name in PARTITIONS
    )
    features = _read_csv_prefix(
        benchmark_root / "processed" / "processed_features.csv",
        feature_count,
    )
    labels = _read_csv_prefix(
        benchmark_root / "labels" / "scenario_labels.csv",
        feature_count,
    )
    instances = _read_csv_prefix(
        benchmark_root / "labels" / "scenario_instances.csv",
        instance_count,
    )
    if tuple(labels.columns) != LABEL_COLUMNS:
        raise ValueError("Benchmark scenario labels do not match their expected schema")
    if labels["record_id"].duplicated().any() or set(labels["record_id"]) != set(
        features["record_id"]
    ):
        raise ValueError("Train/validation feature and label identities do not match")
    if not bool(instances["partition"].isin(PARTITIONS).all()):
        raise ValueError("Scenario-instance prefix contains a non-train/validation event")
    expected_instances = {
        name: int(partition_info[name]["scenario_instance_count"])
        for name in PARTITIONS
    }
    actual_instances = instances["partition"].value_counts().to_dict()
    if actual_instances != expected_instances:
        raise ValueError("Train/validation scenario-instance counts do not match manifest")

    features = validate_feature_frame(features, require_chronological=True)
    train_end = pd.Timestamp(partition_info["train"]["end_date"], tz="UTC")
    validation_start = pd.Timestamp(partition_info["validation"]["start_date"], tz="UTC")
    validation_end = pd.Timestamp(partition_info["validation"]["end_date"], tz="UTC")
    timestamps = pd.to_datetime(features["recorded_at"], utc=True)
    train_mask = timestamps.dt.date <= train_end.date()
    validation_mask = (
        (timestamps.dt.date >= validation_start.date())
        & (timestamps.dt.date <= validation_end.date())
    )
    if int(train_mask.sum()) != train_count or int(validation_mask.sum()) != validation_count:
        raise ValueError("Feature dates do not match the train/validation manifest boundaries")
    if (
        timestamps.loc[train_mask].min().date()
        != pd.Timestamp(partition_info["train"]["start_date"], tz="UTC").date()
        or timestamps.loc[train_mask].max().date() != train_end.date()
        or timestamps.loc[validation_mask].min().date()
        != validation_start.date()
        or timestamps.loc[validation_mask].max().date() != validation_end.date()
    ):
        raise ValueError("Train/validation feature date ranges do not match the manifest")

    feature_ids = features["record_id"].astype(str).tolist()
    label_ids = labels["record_id"].astype(str).tolist()
    if feature_ids != label_ids:
        raise ValueError("Train/validation labels are not aligned to feature row order")
    train_features = features.loc[train_mask].reset_index(drop=True)
    validation_features = features.loc[validation_mask].reset_index(drop=True)
    train_labels = labels.loc[train_mask.to_numpy()].reset_index(drop=True)
    validation_labels = labels.loc[validation_mask.to_numpy()].reset_index(drop=True)
    instances = instances.copy()
    for column in ("start_timestamp", "active_end_timestamp", "recovery_end_timestamp"):
        instances[column] = pd.to_datetime(instances[column], utc=True, errors="raise")
    return (
        train_features,
        train_labels,
        validation_features,
        validation_labels,
        instances,
        partition_info,
    )


def _fit_pipeline(
    train_features: pd.DataFrame,
    train_labels: pd.DataFrame,
    configuration: dict[str, Any],
) -> tuple[Pipeline, int]:
    normal_mask = train_labels["ground_truth"].eq("normal")
    normal_training = train_features.loc[normal_mask, FEATURE_COLUMNS]
    if len(normal_training) < 30:
        raise ValueError("Known-normal training cohort must contain at least 30 rows")
    if normal_training.isna().all(axis=0).any():
        raise ValueError("A model feature is entirely missing in the normal training cohort")
    model_configuration = {
        key: value for key, value in configuration.items() if key != "name"
    }
    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("model", IsolationForest(**model_configuration)),
        ]
    )
    pipeline.fit(normal_training)
    return pipeline, len(normal_training)


def _scores(pipeline: Pipeline, features: pd.DataFrame) -> np.ndarray:
    anomaly_scores = -pipeline.decision_function(features.loc[:, FEATURE_COLUMNS])
    if not np.isfinite(anomaly_scores).all():
        raise ValueError("Model produced non-finite anomaly scores")
    return anomaly_scores


def _event_hits(
    predicted: np.ndarray,
    features: pd.DataFrame,
    instances: pd.DataFrame,
    *,
    partition: str = "validation",
) -> dict[str, dict[str, int]]:
    hit_counts = {
        scenario: {"detected": 0, "total": 0}
        for scenario in "ABCDE"
    }
    timestamps_us = np.asarray(
        [
            pd.Timestamp(value).as_unit("us").value
            for value in features["recorded_at"]
        ],
        dtype=np.int64,
    )
    for event in instances.itertuples(index=False):
        if event.partition != partition:
            continue
        start_us = pd.Timestamp(event.start_timestamp).as_unit("us").value
        end_us = pd.Timestamp(event.recovery_end_timestamp).as_unit("us").value
        mask = (
            features["flock_id"].eq(event.flock_id).to_numpy()
            & (timestamps_us >= start_us)
            & (timestamps_us <= end_us)
        )
        hit_counts[event.scenario_type]["total"] += 1
        if bool(np.any(predicted[mask])):
            hit_counts[event.scenario_type]["detected"] += 1
    return hit_counts


def _binary_metrics(
    actual: np.ndarray,
    predicted: np.ndarray,
    *,
    positive_label: str = "abnormal",
    negative_label: str = "normal",
) -> dict[str, Any]:
    tn, fp, fn, tp = (
        int(value)
        for value in confusion_matrix(actual, predicted, labels=[False, True]).ravel()
    )
    return {
        "confusion_matrix": {
            "labels": [negative_label, positive_label],
            "rows_actual_columns_predicted": [[tn, fp], [fn, tp]],
        },
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
        "precision": float(precision_score(actual, predicted, zero_division=0)),
        "recall": float(recall_score(actual, predicted, zero_division=0)),
        "f1": float(f1_score(actual, predicted, zero_division=0)),
        "false_positive_rate": float(fp / (fp + tn)) if fp + tn else None,
    }


def _scenario_metrics(
    labels: pd.DataFrame,
    predicted: np.ndarray,
) -> dict[str, dict[str, Any]]:
    actual_scenario = labels["scenario_type"].astype(str)
    actual_abnormal = labels["ground_truth"].eq("abnormal")
    results = {}
    for scenario in "ABCDE":
        actual = (actual_abnormal & actual_scenario.eq(scenario)).to_numpy()
        results[scenario] = _binary_metrics(
            actual,
            predicted,
            positive_label=scenario,
            negative_label=f"not_{scenario}",
        )
    return results


def _evaluate_threshold(
    threshold: float,
    scores: np.ndarray,
    labels: pd.DataFrame,
    features: pd.DataFrame,
    instances: pd.DataFrame,
) -> dict[str, Any]:
    predicted = scores >= threshold
    actual = labels["ground_truth"].eq("abnormal").to_numpy()
    return {
        "threshold": float(threshold),
        "observation": _binary_metrics(actual, predicted),
        "by_scenario": _scenario_metrics(labels, predicted),
        "scenario_instances": _event_hits(predicted, features, instances),
        "predicted_anomaly_count": int(predicted.sum()),
    }


def _calibrate_threshold(
    scores: np.ndarray,
    labels: pd.DataFrame,
    features: pd.DataFrame,
    instances: pd.DataFrame,
    reference: dict[str, Any],
) -> tuple[float, dict[str, Any]]:
    candidate_thresholds = sorted(
        set(float(value) for value in scores) | {0.0}
    )
    feasible = []
    for threshold in candidate_thresholds:
        metrics = _evaluate_threshold(threshold, scores, labels, features, instances)
        if metrics["observation"]["true_positives"] < reference["observation"][
            "true_positives"
        ]:
            continue
        if any(
            metrics["scenario_instances"][scenario]["detected"]
            < reference["scenario_instances"][scenario]["detected"]
            for scenario in "ABCDE"
        ):
            continue
        feasible.append((threshold, metrics))
    if not feasible:
        raise RuntimeError("Threshold calibration could not preserve baseline detection")
    threshold, selected = max(feasible, key=lambda result: result[0])
    return threshold, selected


def _choose_candidate(results: list[dict[str, Any]]) -> dict[str, Any]:
    return min(
        results,
        key=lambda result: (
            result["calibrated_validation"]["observation"]["false_positives"],
            -sum(
                item["detected"]
                for item in result["calibrated_validation"]["scenario_instances"].values()
            ),
            -result["calibrated_validation"]["observation"]["precision"],
            result["configuration"]["n_estimators"],
        ),
    )


def run_phase04_v2_experiment(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    benchmark_root: Path = BENCHMARK_ROOT,
    *,
    overwrite: bool = False,
) -> dict[str, Path]:
    output_dir = output_dir.expanduser().resolve()
    report_path = output_dir / "validation_report.json"
    predictions_path = output_dir / "validation_predictions.csv"
    if not overwrite and (report_path.exists() or predictions_path.exists()):
        raise FileExistsError(
            "Phase 04 v2 experiment outputs already exist; use --overwrite to replace them"
        )
    (
        train_features,
        train_labels,
        validation_features,
        validation_labels,
        instances,
        partition_info,
    ) = load_train_validation_inputs(benchmark_root)
    baseline_pipeline, normal_training_count = _fit_pipeline(
        train_features,
        train_labels,
        CONFIGURATIONS[0],
    )
    baseline_scores = _scores(baseline_pipeline, validation_features)
    baseline = _evaluate_threshold(
        0.0,
        baseline_scores,
        validation_labels,
        validation_features,
        instances,
    )

    configurations = []
    pipelines = []
    for index, configuration in enumerate(CONFIGURATIONS):
        if index == 0:
            pipeline = baseline_pipeline
            fitted_count = normal_training_count
            scores = baseline_scores
        else:
            pipeline, fitted_count = _fit_pipeline(
                train_features,
                train_labels,
                configuration,
            )
            scores = _scores(pipeline, validation_features)
        if fitted_count != normal_training_count:
            raise RuntimeError("Candidate model changed the training cohort size")
        pipelines.append(pipeline)
        threshold, calibrated = _calibrate_threshold(
            scores,
            validation_labels,
            validation_features,
            instances,
            baseline,
        )
        configurations.append(
            {
                "configuration": configuration,
                "normal_training_observation_count": fitted_count,
                "baseline_threshold": 0.0,
                "baseline_validation": _evaluate_threshold(
                    0.0,
                    scores,
                    validation_labels,
                    validation_features,
                    instances,
                ),
                "calibrated_threshold": threshold,
                "calibrated_validation": calibrated,
            }
        )
    candidate = _choose_candidate(configurations)
    selected_index = next(
        index
        for index, result in enumerate(configurations)
        if result["configuration"]["name"] == candidate["configuration"]["name"]
    )
    selected_scores = _scores(pipelines[selected_index], validation_features)
    prediction_frame = validation_features.loc[:, METADATA_COLUMNS].copy()
    prediction_frame["ground_truth"] = validation_labels["ground_truth"].to_numpy()
    prediction_frame["scenario_type"] = validation_labels["scenario_type"].to_numpy()
    prediction_frame["scenario_instance_id"] = validation_labels[
        "scenario_instance_id"
    ].to_numpy()
    prediction_frame["anomaly_score"] = selected_scores
    prediction_frame["is_anomaly"] = (
        selected_scores >= candidate["calibrated_threshold"]
    )

    report = {
        "experiment": "phase04_v2_expanded_benchmark_validation",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "synthetic_benchmark": True,
        "holdout_accessed": False,
        "holdout_used_for_training_or_selection": False,
        "feature_count": len(FEATURE_COLUMNS),
        "feature_columns": list(FEATURE_COLUMNS),
        "split": {
            name: {
                "start_date": partition_info[name]["start_date"],
                "end_date": partition_info[name]["end_date"],
                "observation_count": int(partition_info[name]["observation_count"]),
                "scenario_instance_count": int(
                    partition_info[name]["scenario_instance_count"]
                ),
            }
            for name in PARTITIONS
        },
        "training": {
            "cohort": "known-normal observations from the training partition only",
            "normal_observation_count": normal_training_count,
            "preprocessing_fit_scope": "training normal rows only",
        },
        "validation": {
            "observation_count": len(validation_features),
            "normal_observation_count": int(
                validation_labels["ground_truth"].eq("normal").sum()
            ),
            "abnormal_observation_count": int(
                validation_labels["ground_truth"].eq("abnormal").sum()
            ),
            "reference_current_configuration_threshold_0": baseline,
        },
        "threshold_calibration": {
            "method": (
                "Choose the highest validation anomaly-score threshold that preserves "
                "the current configuration's validation abnormal true-positive count "
                "and per-scenario independent-instance detection counts."
            ),
            "score_direction": "-IsolationForest.decision_function; larger is more anomalous",
            "comparison": "anomaly when score >= threshold",
            "validation_metrics_are_calibration_metrics": True,
        },
        "selection_rule": (
            "Among configurations whose calibrated threshold preserves the reference "
            "observation true positives and each scenario's detected-instance count, "
            "select the fewest validation false positives; ties prefer more detected "
            "instances, then precision, then fewer estimators."
        ),
        "configurations": configurations,
        "selected_candidate": {
            "name": candidate["configuration"]["name"],
            "configuration": candidate["configuration"],
            "threshold": candidate["calibrated_threshold"],
            "validation_metrics": candidate["calibrated_validation"],
        },
        "limitations": [
            "All benchmark data is synthetic; it does not establish operational or real-farm performance.",
            "Only three independent instances per scenario are present in each partition; scenario-level estimates are exploratory.",
            "Threshold calibration and reported calibrated metrics use the same validation partition and are therefore optimistic.",
            "No holdout rows or labels were read or used; final unbiased evaluation remains pending.",
            "Known-normal labels select the training cohort, so this is label-assisted model fitting.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    prediction_frame.to_csv(
        predictions_path,
        index=False,
        lineterminator="\n",
        float_format="%.17g",
    )
    return {"report": report_path, "validation_predictions": predictions_path}
