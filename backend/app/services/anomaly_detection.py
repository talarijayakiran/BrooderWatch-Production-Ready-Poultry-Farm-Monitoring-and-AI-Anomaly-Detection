from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import platform
import tempfile
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from pydantic import BaseModel, ConfigDict

from backend.app.services.feature_engineering import (
    FEATURE_COLUMNS,
    METADATA_COLUMNS,
)

logger = logging.getLogger(__name__)

MODEL_VERSION = "0.1.0"
RANDOM_SEED = 42
TRAINING_FRACTION = 0.70
MINIMUM_NORMAL_TRAINING_ROWS = 30
MODEL_CONFIGURATION: dict[str, object] = {
    "n_estimators": 200,
    "max_samples": "auto",
    "contamination": "auto",
    "random_state": RANDOM_SEED,
    "n_jobs": 1,
}
LABEL_COLUMNS = (
    "record_id",
    "ground_truth",
    "scenario_id",
    "scenario_category",
    "scenario_window_id",
)
PREDICTION_COLUMNS = (
    "record_id",
    "farm_id",
    "flock_id",
    "recorded_at",
    "is_anomaly",
    "anomaly_label",
    "anomaly_score",
    "model_version",
)
EXPECTED_FEATURE_ARTIFACT_COLUMNS = (*METADATA_COLUMNS, *FEATURE_COLUMNS)


class AnomalyPredictionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str
    farm_id: str
    flock_id: str
    recorded_at: str
    is_anomaly: bool
    anomaly_label: str
    anomaly_score: float
    model_version: str


class PredictionBatchResponse(BaseModel):
    model_version: str
    prediction_count: int
    predictions: list[AnomalyPredictionResponse]


class ModelArtifactError(RuntimeError):
    """Raised when the expected local model artifact is missing or invalid."""


@dataclass(frozen=True)
class ModelBundle:
    pipeline: Pipeline
    metadata: dict[str, Any]


def validate_feature_frame(
    features: pd.DataFrame,
    *,
    require_chronological: bool = True,
) -> pd.DataFrame:
    """Validate the stored feature artifact and return features in contract order."""
    if tuple(features.columns) != EXPECTED_FEATURE_ARTIFACT_COLUMNS:
        raise ValueError(
            "Processed feature artifact does not match the ordered metadata and feature contract"
        )
    if features.empty:
        raise ValueError("Processed feature artifact contains no observations")
    if features.loc[:, METADATA_COLUMNS].isna().any().any():
        raise ValueError("Processed feature metadata contains missing values")
    blank_metadata = features.loc[:, METADATA_COLUMNS].astype(str).apply(
        lambda column: column.str.strip().eq("")
    )
    if blank_metadata.any().any():
        raise ValueError("Processed feature metadata contains blank values")
    record_ids = features["record_id"].astype(str)
    if record_ids.str.strip().eq("").any() or record_ids.duplicated().any():
        raise ValueError("Processed feature record_id values must be non-empty and unique")

    try:
        parsed_timestamps = [
            datetime.fromisoformat(str(value))
            for value in features["recorded_at"].tolist()
        ]
    except ValueError as exc:
        raise ValueError(
            "Processed feature timestamps must be valid offset-aware timestamps"
        ) from exc
    if any(
        timestamp.tzinfo is None or timestamp.utcoffset() is None
        for timestamp in parsed_timestamps
    ):
        raise ValueError("Processed feature timestamps must be valid offset-aware timestamps")
    timestamps = pd.Series(
        [timestamp.astimezone(timezone.utc) for timestamp in parsed_timestamps],
        index=features.index,
    )
    if timestamps.duplicated().any():
        raise ValueError("Processed feature timestamps must be unique")
    if require_chronological and not timestamps.is_monotonic_increasing:
        raise ValueError("Processed feature observations must be chronologically ordered")

    numeric = features.loc[:, FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce")
    original_features = features.loc[:, FEATURE_COLUMNS]
    source_values_present = original_features.notna() & original_features.apply(
        lambda column: column.astype(str).str.strip().ne("")
    )
    non_numeric = numeric.isna() & source_values_present
    if non_numeric.any().any():
        raise ValueError("Processed model features must be numeric")
    finite_values = numeric.to_numpy(dtype=np.float64, na_value=np.nan)
    if np.isinf(finite_values).any():
        raise ValueError("Processed model features must not contain infinite values")
    if numeric.isna().all(axis=0).any():
        empty_columns = numeric.columns[numeric.isna().all(axis=0)].tolist()
        raise ValueError(
            "Processed model feature columns are entirely missing: "
            + ", ".join(empty_columns)
        )

    validated = features.loc[:, METADATA_COLUMNS].copy()
    validated.loc[:, FEATURE_COLUMNS] = numeric
    return validated


def predict_anomalies(bundle: ModelBundle, features: pd.DataFrame) -> list[dict[str, object]]:
    validated = validate_feature_frame(features)
    matrix = validated.loc[:, FEATURE_COLUMNS]
    predictions = bundle.pipeline.predict(matrix)
    decision_scores = bundle.pipeline.decision_function(matrix)
    anomaly_scores = -decision_scores
    if not np.isfinite(anomaly_scores).all():
        raise ValueError("Model produced non-finite anomaly scores")

    output: list[dict[str, object]] = []
    for row, prediction, score in zip(
        validated.loc[:, METADATA_COLUMNS].to_dict("records"),
        predictions,
        anomaly_scores,
    ):
        is_anomaly = int(prediction) == -1
        output.append(
            {
                "record_id": str(row["record_id"]),
                "farm_id": str(row["farm_id"]),
                "flock_id": str(row["flock_id"]),
                "recorded_at": str(row["recorded_at"]),
                "is_anomaly": is_anomaly,
                "anomaly_label": "anomaly" if is_anomaly else "normal",
                "anomaly_score": float(score),
                "model_version": str(bundle.metadata["model_version"]),
            }
        )
    return output


def train_and_evaluate(
    feature_path: Path,
    labels_path: Path,
    model_path: Path,
    evaluation_dir: Path,
) -> dict[str, Path]:
    features = validate_feature_frame(
        pd.read_csv(
            feature_path,
            dtype={column: str for column in METADATA_COLUMNS},
            keep_default_na=False,
        ),
        require_chronological=False,
    )
    labels = _load_labels(labels_path)
    joined = _join_features_and_labels(features, labels)
    joined = joined.sort_values(
        "recorded_at_utc",
        kind="mergesort",
        ignore_index=True,
    )

    row_count = len(joined)
    cutoff = math.floor(row_count * TRAINING_FRACTION)
    if cutoff <= 0 or cutoff >= row_count:
        raise ValueError("Chronological split produced an empty training or holdout period")
    training_period = joined.iloc[:cutoff].copy()
    holdout = joined.iloc[cutoff:].copy()
    training_normal = training_period.loc[
        training_period["ground_truth"] == "normal"
    ].copy()
    if len(training_normal) < MINIMUM_NORMAL_TRAINING_ROWS:
        raise ValueError(
            "Normal training cohort is too small: "
            f"{len(training_normal)} rows; at least {MINIMUM_NORMAL_TRAINING_ROWS} required"
        )

    training_matrix = training_normal.loc[:, FEATURE_COLUMNS]
    all_missing = training_matrix.isna().all(axis=0)
    if all_missing.any():
        raise ValueError(
            "Feature columns are entirely missing in the normal training cohort: "
            + ", ".join(training_matrix.columns[all_missing].tolist())
        )

    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            (
                "model",
                IsolationForest(**MODEL_CONFIGURATION),
            ),
        ]
    )
    pipeline.fit(training_matrix)

    training_start = str(training_period.iloc[0]["recorded_at"])
    training_end = str(training_period.iloc[-1]["recorded_at"])
    holdout_start = str(holdout.iloc[0]["recorded_at"])
    holdout_end = str(holdout.iloc[-1]["recorded_at"])
    cutoff_timestamp = str(training_period.iloc[-1]["recorded_at"])
    training_abnormal_count = int(
        (training_period["ground_truth"] == "abnormal").sum()
    )
    feature_hash = _sha256(feature_path)
    labels_hash = _sha256(labels_path)
    model_metadata: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "model_type": "IsolationForest",
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_count": len(FEATURE_COLUMNS),
        "model_configuration": MODEL_CONFIGURATION.copy(),
        "random_seed": RANDOM_SEED,
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "python": platform.python_version(),
        },
        "dataset_artifacts_sha256": {
            "processed_features.csv": feature_hash,
            "scenario_labels.csv": labels_hash,
        },
        "threshold_behavior": {
            "contamination": "auto",
            "prediction": "IsolationForest.predict: -1 anomaly, 1 normal",
            "decision_function": "negative values are anomalies; zero is the decision threshold",
            "score_samples": "lower raw values are more anomalous",
            "anomaly_score": "-decision_function; higher values indicate more anomalous observations",
            "anomaly_score_threshold": 0.0,
            "threshold_optimized_on_holdout": False,
        },
        "preprocessing": {
            "imputer": "SimpleImputer(strategy='median')",
            "fit_scope": "normal observations in the chronological training period only",
            "scaler": "none; Isolation Forest is tree-based",
        },
        "training": {
            "protocol": "first 70 percent of chronologically sorted observations",
            "training_fraction": TRAINING_FRACTION,
            "cutoff_recorded_at": cutoff_timestamp,
            "date_range": {"start": training_start, "end": training_end},
            "period_observation_count": len(training_period),
            "normal_training_observation_count": len(training_normal),
            "abnormal_training_period_observation_count": training_abnormal_count,
            "cohort_construction": (
                "Labels were used only to select known-normal observations within "
                "the training period; labels were not model inputs."
            ),
            "minimum_normal_training_observations": MINIMUM_NORMAL_TRAINING_ROWS,
            "data_description": "One synthetic farm and one synthetic flock.",
        },
        "evaluation": {
            "holdout_fraction": 1 - TRAINING_FRACTION,
            "date_range": {"start": holdout_start, "end": holdout_end},
            "observation_count": len(holdout),
        },
    }
    bundle = ModelBundle(pipeline=pipeline, metadata=model_metadata)

    holdout_predictions = predict_anomalies(
        bundle,
        holdout.loc[:, EXPECTED_FEATURE_ARTIFACT_COLUMNS],
    )
    holdout_labels = holdout.loc[:, LABEL_COLUMNS].copy()
    report = _build_evaluation_report(
        holdout_predictions,
        holdout_labels,
        model_metadata,
        feature_path,
        labels_path,
    )
    model_metadata["evaluation"] = report["evaluation_period"]

    evaluation_dir.mkdir(parents=True, exist_ok=True)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path = model_path.expanduser().resolve()
    artifact = {
        "artifact_format_version": 1,
        "pipeline": pipeline,
        "metadata": model_metadata,
    }
    evaluation_path = evaluation_dir / "model_evaluation.json"
    predictions_path = evaluation_dir / "holdout_predictions.csv"
    _atomic_joblib_dump(model_path, artifact)
    _atomic_write(
        evaluation_path,
        (json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(
            "utf-8"
        ),
    )
    _atomic_write(
        predictions_path,
        _serialize_predictions(holdout_predictions),
    )
    logger.info(
        "Trained Isolation Forest: normal_training_rows=%d holdout_rows=%d features=%d",
        len(training_normal),
        len(holdout),
        len(FEATURE_COLUMNS),
    )
    metrics = report["holdout"]["metrics"]
    logger.info(
        "Chronological holdout: precision=%s recall=%s f1=%s roc_auc=%s "
        "false_positive_rate=%s",
        metrics["precision"],
        metrics["recall"],
        metrics["f1_score"],
        metrics["roc_auc"],
        report["holdout"]["false_positive_rate"],
    )
    return {
        "model": model_path,
        "evaluation": evaluation_path.resolve(),
        "predictions": predictions_path.resolve(),
    }


def load_model_bundle(model_path: Path) -> ModelBundle:
    if not model_path.is_file():
        raise FileNotFoundError("Anomaly model artifact is not available")
    try:
        artifact = joblib.load(model_path)
    except Exception as exc:
        raise ModelArtifactError("Anomaly model artifact could not be loaded") from exc
    if (
        not isinstance(artifact, dict)
        or artifact.get("artifact_format_version") != 1
        or not isinstance(artifact.get("pipeline"), Pipeline)
        or not isinstance(artifact.get("metadata"), dict)
    ):
        raise ModelArtifactError("Anomaly model artifact has an invalid structure")
    metadata = artifact["metadata"]
    if (
        metadata.get("model_type") != "IsolationForest"
        or metadata.get("model_version") != MODEL_VERSION
        or metadata.get("feature_columns") != list(FEATURE_COLUMNS)
        or metadata.get("feature_count") != len(FEATURE_COLUMNS)
    ):
        raise ModelArtifactError("Anomaly model artifact does not match the feature contract")
    pipeline = artifact["pipeline"]
    if (
        not isinstance(pipeline.named_steps.get("imputer"), SimpleImputer)
        or not isinstance(pipeline.named_steps.get("model"), IsolationForest)
        or pipeline.named_steps["model"].n_features_in_ != len(FEATURE_COLUMNS)
    ):
        raise ModelArtifactError("Anomaly model artifact has incompatible preprocessing")
    try:
        if pipeline.named_steps["imputer"].statistics_.shape != (len(FEATURE_COLUMNS),):
            raise ModelArtifactError("Anomaly model artifact has incompatible imputer state")
    except (AttributeError, KeyError) as exc:
        raise ModelArtifactError("Anomaly model artifact is not fitted") from exc
    return ModelBundle(pipeline=pipeline, metadata=metadata)


def _load_labels(path: Path) -> pd.DataFrame:
    labels = pd.read_csv(path, dtype=str, keep_default_na=False)
    if tuple(labels.columns) != LABEL_COLUMNS:
        raise ValueError("Scenario labels do not match the exact expected label schema")
    if labels.empty:
        raise ValueError("Scenario labels contain no observations")
    if labels["record_id"].str.strip().eq("").any() or labels["record_id"].duplicated().any():
        raise ValueError("Scenario label record_id values must be non-empty and unique")
    if not labels["ground_truth"].isin(("normal", "abnormal")).all():
        raise ValueError("Scenario labels must use normal or abnormal ground_truth values")
    abnormal = labels["ground_truth"] == "abnormal"
    if labels.loc[abnormal, "scenario_id"].str.strip().eq("").any():
        raise ValueError("Abnormal scenario labels must include a scenario_id")
    return labels


def _join_features_and_labels(
    features: pd.DataFrame,
    labels: pd.DataFrame,
) -> pd.DataFrame:
    try:
        joined = features.merge(
            labels,
            on="record_id",
            how="outer",
            validate="one_to_one",
            indicator=True,
        )
    except pd.errors.MergeError as exc:
        raise ValueError("Feature and scenario-label identities are not one-to-one") from exc
    unmatched = joined["_merge"] != "both"
    if unmatched.any():
        raise ValueError(
            "Feature and scenario-label record_id sets do not match exactly "
            f"({int(unmatched.sum())} unmatched rows)"
        )
    timestamps = pd.to_datetime(joined["recorded_at"], utc=True, errors="coerce")
    if timestamps.isna().any() or timestamps.duplicated().any():
        raise ValueError("Joined observations must have valid unique timestamps")
    joined["recorded_at_utc"] = timestamps
    return joined.drop(columns="_merge")


def _build_evaluation_report(
    predictions: list[dict[str, object]],
    labels: pd.DataFrame,
    model_metadata: dict[str, Any],
    feature_path: Path,
    labels_path: Path,
) -> dict[str, object]:
    prediction_frame = pd.DataFrame(predictions)
    if prediction_frame["record_id"].tolist() != labels["record_id"].tolist():
        raise ValueError("Holdout prediction identities are not aligned with labels")
    actual = labels["ground_truth"].eq("abnormal").to_numpy(dtype=bool)
    predicted = prediction_frame["is_anomaly"].to_numpy(dtype=bool)
    anomaly_scores = prediction_frame["anomaly_score"].to_numpy(dtype=float)
    true_negative, false_positive, false_negative, true_positive = (
        int(value) for value in confusion_matrix(actual, predicted, labels=[False, True]).ravel()
    )
    true_positive_count = int(actual.sum())
    normal_count = int((~actual).sum())
    predicted_anomaly_count = int(predicted.sum())

    metrics: dict[str, object] = {
        "true_positives": true_positive,
        "true_negatives": true_negative,
        "false_positives": false_positive,
        "false_negatives": false_negative,
        "precision": _metric(
            precision_score,
            actual,
            predicted,
            denominator=predicted_anomaly_count,
            denominator_reason="No observations were predicted as anomalous.",
        ),
        "recall": _metric(
            recall_score,
            actual,
            predicted,
            denominator=true_positive_count,
            denominator_reason="The holdout contains no abnormal observations.",
        ),
        "f1_score": _metric(
            f1_score,
            actual,
            predicted,
            denominator=(2 * true_positive + false_positive + false_negative),
            denominator_reason="The holdout and predictions contain no positive cases.",
        ),
        "accuracy": float(accuracy_score(actual, predicted)),
        "balanced_accuracy": (
            float(balanced_accuracy_score(actual, predicted))
            if len(np.unique(actual)) == 2
            else None
        ),
        "confusion_matrix": {
            "labels": ["normal", "abnormal"],
            "rows_actual_columns_predicted": [
                [true_negative, false_positive],
                [false_negative, true_positive],
            ],
        },
        "roc_auc": (
            float(roc_auc_score(actual, anomaly_scores))
            if len(np.unique(actual)) == 2
            else None
        ),
        "average_precision": (
            float(average_precision_score(actual, anomaly_scores))
            if true_positive_count > 0
            else None
        ),
    }
    metric_reasons = {
        "balanced_accuracy": (
            None
            if metrics["balanced_accuracy"] is not None
            else "Undefined because the holdout does not contain both classes."
        ),
        "roc_auc": (
            None
            if metrics["roc_auc"] is not None
            else "Undefined because ROC-AUC requires both holdout classes."
        ),
        "average_precision": (
            None
            if metrics["average_precision"] is not None
            else "Undefined because the holdout contains no abnormal observations."
        ),
        "precision": metrics["precision"]["reason"],
        "recall": metrics["recall"]["reason"],
        "f1_score": metrics["f1_score"]["reason"],
    }
    for name in ("precision", "recall", "f1_score"):
        metrics[name] = metrics[name]["value"]

    scenario_results: dict[str, object] = {}
    for scenario_id in sorted(set(labels["scenario_id"]) - {""}):
        indexes = labels["scenario_id"].eq(scenario_id).to_numpy()
        scenario_actual = actual[indexes]
        scenario_predicted = predicted[indexes]
        scenario_abnormal = int(scenario_actual.sum())
        scenario_detected = int((scenario_actual & scenario_predicted).sum())
        scenario_results[scenario_id] = {
            "observation_count": int(indexes.sum()),
            "abnormal_observation_count": scenario_abnormal,
            "detected_abnormal_observation_count": scenario_detected,
            "detection_rate": (
                scenario_detected / scenario_abnormal if scenario_abnormal else None
            ),
        }

    evaluation_period = model_metadata["evaluation"]
    training = model_metadata["training"]
    feature_hash = _sha256(feature_path)
    labels_hash = _sha256(labels_path)
    return {
        "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
        "protocol": {
            "name": "chronological 70/30 normal-baseline holdout",
            "chronological_sort": "recorded_at parsed as UTC instants",
            "training_fraction": TRAINING_FRACTION,
            "holdout_fraction": 1 - TRAINING_FRACTION,
            "labels_used_for_training": (
                "Training-period labels select known-normal rows only. "
                "This is label-assisted cohort construction, not a fully label-blind deployment simulation."
            ),
            "holdout_labels_used_for_model_or_threshold_selection": False,
        },
        "dataset": {
            "observation_count": training["period_observation_count"]
            + evaluation_period["observation_count"],
            "feature_count": len(FEATURE_COLUMNS),
            "ordered_feature_columns": list(FEATURE_COLUMNS),
            "training_period": {
                "start": training["date_range"]["start"],
                "end": training["date_range"]["end"],
                "observation_count": training["period_observation_count"],
                "normal_training_count": training["normal_training_observation_count"],
                "abnormal_training_period_count": training[
                    "abnormal_training_period_observation_count"
                ],
            },
            "holdout_period": evaluation_period,
            "synthetic": True,
            "farm_count": 1,
            "flock_count": 1,
            "feature_artifact_sha256": feature_hash,
            "labels_artifact_sha256": labels_hash,
        },
        "evaluation_period": evaluation_period,
        "training_cohort": {
            "construction": training["cohort_construction"],
            "normal_observation_count": training["normal_training_observation_count"],
            "preprocessing_fit_scope": (
                "SimpleImputer median statistics fitted on normal training rows only."
            ),
            "missing_value_handling": (
                "Temporal warm-up missing values are median-imputed using training-only statistics."
            ),
        },
        "model": {
            "type": "IsolationForest",
            "version": MODEL_VERSION,
            "configuration": MODEL_CONFIGURATION.copy(),
            "random_seed": RANDOM_SEED,
            "threshold_behavior": model_metadata["threshold_behavior"],
        },
        "holdout": {
            "total_observations": len(labels),
            "normal_observations": normal_count,
            "abnormal_observations": true_positive_count,
            "predicted_anomalies": predicted_anomaly_count,
            "predicted_normal": int(len(predicted) - predicted_anomaly_count),
            "anomaly_detection_rate": (
                predicted_anomaly_count / len(predicted) if len(predicted) else None
            ),
            "anomaly_detection_rate_definition": (
                "Predicted anomalous observations divided by total holdout observations."
            ),
            "false_positive_rate": (
                false_positive / normal_count if normal_count else None
            ),
            "confusion_matrix": metrics["confusion_matrix"],
            "metrics": metrics,
            "undefined_metric_reasons": metric_reasons,
            "scenario_coverage": {
                "represented_scenarios": sorted(scenario_results),
                "scenario_count": len(scenario_results),
                "results": scenario_results,
                "unrepresented_dataset_scenarios_are_not_claimed": True,
            },
        },
        "limitations": [
            "The dataset is synthetic and represents one farm and one flock.",
            "Results measure a controlled synthetic benchmark, not real-farm accuracy or generalization.",
            "Training-cohort construction uses training-period labels to select known-normal observations.",
            "The Isolation Forest auto threshold is a baseline and is not optimized or claimed to be optimal.",
            "An anomaly indicates unusual observed behavior, not a diagnosis or confirmed cause.",
        ],
    }


def _metric(
    metric_function: Any,
    actual: np.ndarray,
    predicted: np.ndarray,
    *,
    denominator: int,
    denominator_reason: str,
) -> dict[str, object]:
    if denominator == 0:
        return {"value": None, "reason": denominator_reason}
    return {
        "value": float(metric_function(actual, predicted, zero_division=0)),
        "reason": None,
    }


def _serialize_predictions(predictions: list[dict[str, object]]) -> bytes:
    frame = pd.DataFrame(predictions, columns=PREDICTION_COLUMNS)
    return frame.to_csv(index=False, lineterminator="\n", float_format="%.17g").encode(
        "utf-8"
    )


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _atomic_joblib_dump(path: Path, artifact: dict[str, object]) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        joblib.dump(artifact, temporary_path)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
