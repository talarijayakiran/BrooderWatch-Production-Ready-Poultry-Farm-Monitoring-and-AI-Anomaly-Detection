from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.app.services.feature_engineering import FEATURE_COLUMNS, METADATA_COLUMNS
from backend.app.services.phase04_v2_experiment import (
    BENCHMARK_ROOT,
    DEFAULT_OUTPUT_DIR,
    LABEL_COLUMNS,
    _binary_metrics,
    _event_hits,
    _fit_pipeline,
    _read_csv_prefix,
    _scenario_metrics,
    _scores,
)
from backend.app.services.anomaly_detection import validate_feature_frame

BASELINE_CONFIGURATION: dict[str, Any] = {
    "name": "current_200_auto",
    "n_estimators": 200,
    "max_samples": "auto",
    "contamination": "auto",
    "random_state": 42,
    "n_jobs": 1,
}
CANDIDATE_CONFIGURATION: dict[str, Any] = {
    "name": "larger_sample_200_512",
    "n_estimators": 200,
    "max_samples": 512,
    "contamination": "auto",
    "random_state": 42,
    "n_jobs": 1,
}
BASELINE_THRESHOLD = 0.0
CANDIDATE_THRESHOLD = -0.00865960
FINAL_REPORT_NAME = "final_holdout_report.json"
FINAL_PREDICTIONS_NAME = "final_holdout_predictions.csv"


def _read_csv_slice(path: Path, start_row: int, row_count: int) -> pd.DataFrame:
    if start_row < 0 or row_count < 0:
        raise ValueError("CSV slice bounds must be non-negative")
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError(f"CSV has no header: {path.name}")
        for _ in range(start_row):
            try:
                next(reader)
            except StopIteration as exc:
                raise ValueError(
                    f"{path.name} ended before the requested slice"
                ) from exc
        rows = []
        for _ in range(row_count):
            try:
                rows.append(next(reader))
            except StopIteration as exc:
                raise ValueError(
                    f"{path.name} ended before the requested slice"
                ) from exc
    return pd.DataFrame(rows, columns=reader.fieldnames)


def _read_partition_manifest(benchmark_root: Path) -> dict[str, Any]:
    split = json.loads(
        (benchmark_root / "splits" / "split_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    partitions = split.get("partitions")
    if not isinstance(partitions, dict) or set(partitions) != {
        "train",
        "validation",
        "holdout",
    }:
        raise ValueError("Benchmark split manifest does not define all three partitions")
    return partitions


def _validate_partition_dates(
    features: pd.DataFrame,
    partition: dict[str, Any],
    partition_name: str,
) -> None:
    if len(features) != int(partition["observation_count"]):
        raise ValueError(f"{partition_name} feature count differs from split manifest")
    timestamps = pd.to_datetime(features["recorded_at"], utc=True)
    if not timestamps.is_monotonic_increasing or timestamps.duplicated().any():
        raise ValueError(f"{partition_name} feature timestamps are not unique and ordered")
    observed_dates = timestamps.dt.date
    expected_start = pd.Timestamp(partition["start_date"], tz="UTC").date()
    expected_end = pd.Timestamp(partition["end_date"], tz="UTC").date()
    if observed_dates.min() != expected_start or observed_dates.max() != expected_end:
        raise ValueError(f"{partition_name} feature dates differ from split manifest")
    if ((observed_dates < expected_start) | (observed_dates > expected_end)).any():
        raise ValueError(f"{partition_name} has observations outside its date boundaries")


def _evaluation_metrics(
    scores: np.ndarray,
    threshold: float,
    features: pd.DataFrame,
    labels: pd.DataFrame,
    instances: pd.DataFrame,
) -> dict[str, Any]:
    if len(scores) != len(features) or len(labels) != len(features):
        raise ValueError("Holdout scores, features, and labels are not row-aligned")
    predicted = scores >= threshold
    actual = labels["ground_truth"].eq("abnormal").to_numpy()
    return {
        "threshold": threshold,
        "observation": _binary_metrics(actual, predicted),
        "by_scenario": _scenario_metrics(labels, predicted),
        "scenario_instances": _event_hits(
            predicted,
            features,
            instances,
            partition="holdout",
        ),
        "predicted_anomaly_count": int(predicted.sum()),
    }


def run_final_holdout_evaluation(
    benchmark_root: Path = BENCHMARK_ROOT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    overwrite: bool = False,
) -> dict[str, Path]:
    """Train frozen models on train rows, score holdout, then read holdout labels."""
    benchmark_root = benchmark_root.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    report_path = output_dir / FINAL_REPORT_NAME
    predictions_path = output_dir / FINAL_PREDICTIONS_NAME
    if not overwrite and (report_path.exists() or predictions_path.exists()):
        raise FileExistsError(
            "Final holdout outputs already exist; pass overwrite=True to replace them"
        )

    partitions = _read_partition_manifest(benchmark_root)
    train_count = int(partitions["train"]["observation_count"])
    validation_count = int(partitions["validation"]["observation_count"])
    holdout_count = int(partitions["holdout"]["observation_count"])
    if holdout_count != 584:
        raise ValueError(f"Expected the approved 584-row holdout, found {holdout_count}")
    train_labels = _read_csv_prefix(
        benchmark_root / "labels" / "scenario_labels.csv",
        train_count,
    )
    if tuple(train_labels.columns) != LABEL_COLUMNS:
        raise ValueError("Training labels do not match the benchmark label schema")
    train_features = validate_feature_frame(
        _read_csv_prefix(
            benchmark_root / "processed" / "processed_features.csv",
            train_count,
        ),
        require_chronological=True,
    )
    if train_features["record_id"].astype(str).tolist() != train_labels[
        "record_id"
    ].astype(str).tolist():
        raise ValueError("Training features and labels are not aligned")
    _validate_partition_dates(train_features, partitions["train"], "Training")

    baseline_pipeline, normal_train_count = _fit_pipeline(
        train_features,
        train_labels,
        BASELINE_CONFIGURATION,
    )
    candidate_pipeline, candidate_normal_count = _fit_pipeline(
        train_features,
        train_labels,
        CANDIDATE_CONFIGURATION,
    )
    if normal_train_count != candidate_normal_count:
        raise RuntimeError("Frozen baseline and candidate used different training cohorts")

    feature_offset = train_count + validation_count
    holdout_features = validate_feature_frame(
        _read_csv_slice(
            benchmark_root / "processed" / "processed_features.csv",
            feature_offset,
            holdout_count,
        ),
        require_chronological=True,
    )
    _validate_partition_dates(holdout_features, partitions["holdout"], "Holdout")
    baseline_scores = _scores(baseline_pipeline, holdout_features)
    candidate_scores = _scores(candidate_pipeline, holdout_features)
    if len(baseline_scores) != holdout_count or len(candidate_scores) != holdout_count:
        raise RuntimeError("Both models must score exactly the approved holdout rows")

    # Holdout labels and events are read only after both fitted models have scored.
    holdout_labels = _read_csv_slice(
        benchmark_root / "labels" / "scenario_labels.csv",
        feature_offset,
        holdout_count,
    )
    if tuple(holdout_labels.columns) != LABEL_COLUMNS:
        raise ValueError("Holdout labels do not match the benchmark label schema")
    if holdout_features["record_id"].astype(str).tolist() != holdout_labels[
        "record_id"
    ].astype(str).tolist():
        raise ValueError("Holdout features and labels are not aligned")
    instance_offset = (
        int(partitions["train"]["scenario_instance_count"])
        + int(partitions["validation"]["scenario_instance_count"])
    )
    holdout_instance_count = int(partitions["holdout"]["scenario_instance_count"])
    holdout_instances = _read_csv_slice(
        benchmark_root / "labels" / "scenario_instances.csv",
        instance_offset,
        holdout_instance_count,
    )
    if not bool(holdout_instances["partition"].eq("holdout").all()):
        raise ValueError("Holdout scenario-instance slice contains another partition")
    for column in ("start_timestamp", "active_end_timestamp", "recovery_end_timestamp"):
        holdout_instances[column] = pd.to_datetime(
            holdout_instances[column],
            utc=True,
            errors="raise",
        )

    baseline_metrics = _evaluation_metrics(
        baseline_scores,
        BASELINE_THRESHOLD,
        holdout_features,
        holdout_labels,
        holdout_instances,
    )
    candidate_metrics = _evaluation_metrics(
        candidate_scores,
        CANDIDATE_THRESHOLD,
        holdout_features,
        holdout_labels,
        holdout_instances,
    )
    prediction_frame = holdout_features.loc[:, METADATA_COLUMNS].copy()
    prediction_frame["ground_truth"] = holdout_labels["ground_truth"].to_numpy()
    prediction_frame["scenario_type"] = holdout_labels["scenario_type"].to_numpy()
    prediction_frame["scenario_instance_id"] = holdout_labels[
        "scenario_instance_id"
    ].to_numpy()
    prediction_frame["baseline_anomaly_score"] = baseline_scores
    prediction_frame["baseline_is_anomaly"] = baseline_scores >= BASELINE_THRESHOLD
    prediction_frame["candidate_anomaly_score"] = candidate_scores
    prediction_frame["candidate_is_anomaly"] = (
        candidate_scores >= CANDIDATE_THRESHOLD
    )

    report = {
        "experiment": "phase04_v2_final_expanded_holdout_evaluation",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "synthetic_benchmark": True,
        "holdout_used_for_training_or_threshold_selection": False,
        "holdout_labels_read_after_training_and_scoring": True,
        "candidate_frozen": True,
        "feature_count": len(FEATURE_COLUMNS),
        "feature_columns": list(FEATURE_COLUMNS),
        "training": {
            "partition": "train",
            "observation_count": train_count,
            "normal_training_observation_count": normal_train_count,
            "preprocessing_fit_scope": "known-normal training rows only",
            "training_dates": {
                "start": partitions["train"]["start_date"],
                "end": partitions["train"]["end_date"],
            },
        },
        "validation_partition_unused_for_final_training": {
            "observation_count": validation_count,
            "dates": {
                "start": partitions["validation"]["start_date"],
                "end": partitions["validation"]["end_date"],
            },
        },
        "holdout": {
            "observation_count": holdout_count,
            "dates": {
                "start": partitions["holdout"]["start_date"],
                "end": partitions["holdout"]["end_date"],
            },
            "metrics_are_final_holdout_reporting_only": True,
        },
        "baseline": {
            "configuration": BASELINE_CONFIGURATION,
            "threshold": BASELINE_THRESHOLD,
            "results": baseline_metrics,
        },
        "candidate": {
            "configuration": CANDIDATE_CONFIGURATION,
            "threshold": CANDIDATE_THRESHOLD,
            "threshold_source": "Frozen from the completed validation-only experiment.",
            "results": candidate_metrics,
        },
        "limitations": [
            "The benchmark is synthetic and does not establish real-farm performance.",
            "There are only three independent scenario instances per scenario in the holdout; instance-level rates are descriptive and imprecise.",
            "The threshold was selected on validation data; holdout results are a single final estimate and must not trigger retuning in this experiment.",
            "Known-normal labels select the training cohort, so fitting is label-assisted.",
            "All farms are represented in every chronological partition; unseen-farm generalization is not evaluated.",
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
    return {"report": report_path, "predictions": predictions_path}
