from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from backend.app.services.anomaly_detection import (
    MINIMUM_NORMAL_TRAINING_ROWS,
    MODEL_CONFIGURATION,
    _atomic_write,
    _join_features_and_labels,
    _load_labels,
    _sha256,
    load_model_bundle,
    validate_feature_frame,
)
from backend.app.services.feature_engineering import FEATURE_COLUMNS, METADATA_COLUMNS

TRAINING_FRACTION = 0.70
INTERNAL_FIT_ROWS = 100
INTERNAL_SPLIT_CANDIDATES = (90, 100, 105, 110)
MINIMUM_CALIBRATION_NORMAL_ROWS = 30
CALIBRATION_QUANTILES = (0.90, 0.95, 0.975, 0.99)
AUTO_THRESHOLD = 0.0
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def apply_anomaly_threshold(scores: np.ndarray, threshold: float) -> np.ndarray:
    """Apply the shared score convention: larger scores are more anomalous."""
    values = np.asarray(scores, dtype=float)
    if values.ndim != 1 or not np.isfinite(values).all():
        raise ValueError("Anomaly scores must be a finite one-dimensional array")
    if not math.isfinite(threshold):
        raise ValueError("Anomaly threshold must be finite")
    return values > threshold


def run_threshold_calibration_experiment(
    feature_path: Path,
    labels_path: Path,
    output_path: Path,
) -> Path:
    output_path = output_path.expanduser().resolve()
    protected_paths = {
        feature_path.expanduser().resolve(),
        labels_path.expanduser().resolve(),
        PROJECT_ROOT / "models" / "isolation_forest.joblib",
        PROJECT_ROOT / "data" / "evaluation" / "model_evaluation.json",
        PROJECT_ROOT / "data" / "evaluation" / "holdout_predictions.csv",
    }
    if output_path in protected_paths:
        raise ValueError("Experiment output path would overwrite a protected baseline artifact")

    features = validate_feature_frame(
        pd.read_csv(
            feature_path,
            dtype={column: str for column in METADATA_COLUMNS},
            keep_default_na=False,
        ),
        require_chronological=False,
    )
    labels = _load_labels(labels_path)
    joined = _join_features_and_labels(features, labels).sort_values(
        "recorded_at_utc",
        kind="mergesort",
        ignore_index=True,
    )
    row_count = len(joined)
    training_end = math.floor(row_count * TRAINING_FRACTION)
    if training_end <= 0 or training_end >= row_count:
        raise ValueError("Chronological split produced an empty training or holdout period")

    training_period = joined.iloc[:training_end].copy()
    holdout = joined.iloc[training_end:].copy()
    split = _fit_and_calibrate(training_period, INTERNAL_FIT_ROWS)
    experiment_pipeline: Pipeline = split["pipeline"]
    calibration_scores = split["calibration_scores"]
    candidates = _make_candidates(calibration_scores)

    # Holdout labels are read only after the fit/calibration cohorts and thresholds are fixed.
    holdout_matrix = holdout.loc[:, FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce")
    experiment_holdout_scores = -experiment_pipeline.decision_function(holdout_matrix)
    holdout_truth = holdout["ground_truth"].eq("abnormal").to_numpy(dtype=bool)
    for candidate in candidates:
        candidate["final_holdout_reporting_only"] = _binary_metrics(
            experiment_holdout_scores,
            holdout_truth,
            float(candidate["threshold"]),
        )

    production_bundle = load_model_bundle(
        PROJECT_ROOT / "models" / "isolation_forest.joblib"
    )
    all_features = joined.loc[:, (*METADATA_COLUMNS, *FEATURE_COLUMNS)]
    production_scores = -production_bundle.pipeline.decision_function(
        all_features.loc[:, FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce")
    )
    baseline_summaries = _labelled_score_summaries(
        production_scores,
        joined["ground_truth"].eq("abnormal").to_numpy(dtype=bool),
        training_end,
    )
    production_holdout = _binary_metrics(
        production_scores[training_end:],
        holdout_truth,
        AUTO_THRESHOLD,
    )
    production_holdout["roc_auc"] = _roc_auc(
        holdout_truth,
        production_scores[training_end:],
    )
    production_holdout["average_precision"] = _average_precision(
        holdout_truth,
        production_scores[training_end:],
    )

    fit_period = training_period.iloc[:INTERNAL_FIT_ROWS]
    calibration_period = training_period.iloc[INTERNAL_FIT_ROWS:]
    split_comparison = _split_cohort_counts(training_period)
    report: dict[str, Any] = {
        "experiment": {
            "name": "chronological training-only threshold calibration",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "production_model_changed": False,
            "production_threshold_changed": False,
            "baseline_evaluation_overwritten": False,
            "feature_count": len(FEATURE_COLUMNS),
            "ordered_feature_columns": list(FEATURE_COLUMNS),
            "feature_artifact_sha256": _sha256(feature_path),
            "labels_artifact_sha256": _sha256(labels_path),
        },
        "protocol": {
            "final_holdout_preserved": True,
            "final_holdout_used_for_fit_or_calibration": False,
            "split": (
                "Chronologically sorted rows 1-100 fit the experiment model; "
                "rows 101-150 calibrate thresholds; rows 151 onward are final holdout."
            ),
            "fit_cohort_labels": "Labels within the fitting segment select known-normal rows only.",
            "calibration_labels": "Only known-normal labels within the calibration segment determine thresholds.",
            "score_convention": "-decision_function; higher scores are more anomalous.",
            "threshold_application": "An observation is flagged when anomaly_score > threshold.",
            "random_splitting": False,
        },
        "baseline_reference": {
            "production_model_fit_normal_count": production_bundle.metadata["training"][
                "normal_training_observation_count"
            ],
            "threshold": AUTO_THRESHOLD,
            "score_distributions": baseline_summaries,
            "final_holdout_reporting_only": production_holdout,
        },
        "internal_split_comparison": split_comparison,
        "selected_internal_split": {
            "fit_period": _period_summary(fit_period),
            "calibration_period": _period_summary(calibration_period),
            "fitting_observation_count": len(fit_period),
            "fitting_normal_observation_count": split["fit_normal_count"],
            "fitting_abnormal_observation_count": split["fit_abnormal_count"],
            "calibration_observation_count": len(calibration_period),
            "calibration_normal_observation_count": split["calibration_normal_count"],
            "calibration_abnormal_observation_count": split["calibration_abnormal_count"],
            "calibration_normal_score_summary": _score_summary(calibration_scores),
            "experiment_model_configuration": MODEL_CONFIGURATION.copy(),
        },
        "candidate_thresholds": candidates,
        "limitations": [
            "Only one synthetic farm and flock are represented.",
            "The 43 known-normal calibration observations provide coarse tail estimates; a 95th percentile is represented by only a few observations.",
            "The calibration interval is short and later temporal distribution change can invalidate its threshold.",
            "The experiment model is fitted on 79 normal observations, unlike the production baseline fitted on 122; its thresholds are not transferable to the production artifact.",
            "Final-holdout metrics are reporting-only for this experiment and were not used to select a split, threshold, model, or feature.",
            "No experimental threshold is approved for production.",
        ],
    }
    _atomic_write(
        output_path,
        (json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(
            "utf-8"
        ),
    )
    return output_path


def _fit_and_calibrate(training_period: pd.DataFrame, fit_rows: int) -> dict[str, Any]:
    if fit_rows <= 0 or fit_rows >= len(training_period):
        raise ValueError("Internal split must leave non-empty fitting and calibration periods")
    fit_period = training_period.iloc[:fit_rows]
    calibration_period = training_period.iloc[fit_rows:]
    fitting_normal = fit_period.loc[fit_period["ground_truth"] == "normal"]
    calibration_normal = calibration_period.loc[
        calibration_period["ground_truth"] == "normal"
    ]
    if len(fitting_normal) < MINIMUM_NORMAL_TRAINING_ROWS:
        raise ValueError(
            "Internal fitting normal cohort is too small: "
            f"{len(fitting_normal)} rows; at least {MINIMUM_NORMAL_TRAINING_ROWS} required"
        )
    if len(calibration_normal) < MINIMUM_CALIBRATION_NORMAL_ROWS:
        raise ValueError(
            "Internal calibration normal cohort is too small: "
            f"{len(calibration_normal)} rows; at least "
            f"{MINIMUM_CALIBRATION_NORMAL_ROWS} required"
        )

    fitting_matrix = fitting_normal.loc[:, FEATURE_COLUMNS]
    all_missing = fitting_matrix.isna().all(axis=0)
    if all_missing.any():
        raise ValueError(
            "Features are entirely missing in the internal fitting cohort: "
            + ", ".join(fitting_matrix.columns[all_missing].tolist())
        )
    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("model", IsolationForest(**MODEL_CONFIGURATION)),
        ]
    )
    pipeline.fit(fitting_matrix)
    calibration_matrix = calibration_normal.loc[:, FEATURE_COLUMNS]
    calibration_scores = -pipeline.decision_function(calibration_matrix)
    return {
        "pipeline": pipeline,
        "calibration_scores": calibration_scores,
        "fit_normal_count": len(fitting_normal),
        "fit_abnormal_count": int(fit_period["ground_truth"].eq("abnormal").sum()),
        "calibration_normal_count": len(calibration_normal),
        "calibration_abnormal_count": int(
            calibration_period["ground_truth"].eq("abnormal").sum()
        ),
    }


def _make_candidates(calibration_scores: np.ndarray) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    thresholds = [
        {
            "method": "Isolation Forest automatic threshold (zero)",
            "threshold": AUTO_THRESHOLD,
            "calibration_quantile": None,
        }
    ]
    thresholds.extend(
        {
            "method": f"known-normal empirical {quantile:g} quantile",
            "threshold": float(np.quantile(calibration_scores, quantile, method="linear")),
            "calibration_quantile": quantile,
        }
        for quantile in CALIBRATION_QUANTILES
    )
    for threshold in thresholds:
        flagged = apply_anomaly_threshold(
            calibration_scores,
            float(threshold["threshold"]),
        )
        candidates.append(
            {
                **threshold,
                "calibration_normal_observations": len(calibration_scores),
                "calibration_flagged_normal_observations": int(flagged.sum()),
                "calibration_false_positive_rate": float(flagged.mean()),
            }
        )
    return candidates


def _binary_metrics(
    scores: np.ndarray,
    actual_abnormal: np.ndarray,
    threshold: float,
) -> dict[str, int | float]:
    predicted = apply_anomaly_threshold(scores, threshold)
    actual = np.asarray(actual_abnormal, dtype=bool)
    if actual.ndim != 1 or len(actual) != len(predicted):
        raise ValueError("Actual labels and anomaly scores must have matching lengths")
    true_positive = int((predicted & actual).sum())
    false_positive = int((predicted & ~actual).sum())
    true_negative = int((~predicted & ~actual).sum())
    false_negative = int((~predicted & actual).sum())
    return {
        "true_positives": true_positive,
        "false_positives": false_positive,
        "true_negatives": true_negative,
        "false_negatives": false_negative,
        "false_positive_rate": (
            false_positive / (false_positive + true_negative)
            if false_positive + true_negative
            else 0.0
        ),
        "precision": (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        ),
        "recall": (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else 0.0
        ),
    }


def _labelled_score_summaries(
    scores: np.ndarray,
    actual_abnormal: np.ndarray,
    training_end: int,
) -> dict[str, dict[str, int | float]]:
    result: dict[str, dict[str, int | float]] = {}
    boundaries = (("training_period", 0, training_end), ("final_holdout", training_end, len(scores)))
    for period, start, end in boundaries:
        period_scores = scores[start:end]
        period_labels = actual_abnormal[start:end]
        result[f"{period}_known_normal"] = _score_summary(period_scores[~period_labels])
        result[f"{period}_known_abnormal"] = _score_summary(period_scores[period_labels])
    return result


def _score_summary(scores: np.ndarray) -> dict[str, int | float]:
    values = np.asarray(scores, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("Score summaries require finite, non-empty one-dimensional values")
    quantiles = np.quantile(values, (0.05, 0.25, 0.75, 0.90, 0.95, 0.975, 0.99))
    return {
        "observation_count": len(values),
        "minimum": float(values.min()),
        "maximum": float(values.max()),
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "standard_deviation": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
        "quantiles": {
            "q05": float(quantiles[0]),
            "q25": float(quantiles[1]),
            "q75": float(quantiles[2]),
            "q90": float(quantiles[3]),
            "q95": float(quantiles[4]),
            "q97_5": float(quantiles[5]),
            "q99": float(quantiles[6]),
        },
    }


def _split_cohort_counts(training_period: pd.DataFrame) -> list[dict[str, int]]:
    comparisons: list[dict[str, int]] = []
    for fit_rows in INTERNAL_SPLIT_CANDIDATES:
        fitting = training_period.iloc[:fit_rows]
        calibration = training_period.iloc[fit_rows:]
        comparisons.append(
            {
                "fitting_observations": len(fitting),
                "calibration_observations": len(calibration),
                "fitting_normal_observations": int(fitting["ground_truth"].eq("normal").sum()),
                "fitting_abnormal_observations": int(
                    fitting["ground_truth"].eq("abnormal").sum()
                ),
                "calibration_normal_observations": int(
                    calibration["ground_truth"].eq("normal").sum()
                ),
                "calibration_abnormal_observations": int(
                    calibration["ground_truth"].eq("abnormal").sum()
                ),
            }
        )
    return comparisons


def _period_summary(period: pd.DataFrame) -> dict[str, str]:
    return {
        "start": str(period.iloc[0]["recorded_at"]),
        "end": str(period.iloc[-1]["recorded_at"]),
    }


def _roc_auc(actual: np.ndarray, scores: np.ndarray) -> float | None:
    if len(np.unique(actual)) < 2:
        return None
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(actual, scores))


def _average_precision(actual: np.ndarray, scores: np.ndarray) -> float | None:
    if not np.asarray(actual, dtype=bool).any():
        return None
    from sklearn.metrics import average_precision_score

    return float(average_precision_score(actual, scores))
