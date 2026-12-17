from __future__ import annotations

from datetime import datetime, timezone
import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

from backend.app.services.anomaly_detection import (
    MINIMUM_NORMAL_TRAINING_ROWS,
    MODEL_CONFIGURATION,
    _atomic_write,
    _join_features_and_labels,
    _load_labels,
    _sha256,
    validate_feature_frame,
)
from backend.app.services.feature_engineering import FEATURE_COLUMNS, METADATA_COLUMNS
from backend.app.services.threshold_calibration import apply_anomaly_threshold

TRAINING_FRACTION = 0.70
FINAL_HOLDOUT_START = 150
PRODUCTION_THRESHOLD = 0.0
ROBUST_Z_THRESHOLD = 3.5
CALIBRATION_QUANTILE = 0.95
MINIMUM_CALIBRATION_NORMAL_ROWS = 20
RECOMMENDED_CALIBRATION_NORMAL_ROWS = 30

VALIDATION_WINDOWS = (
    {
        "name": "scenario_b",
        "fit_end": 40,
        "calibration_start": None,
        "calibration_end": None,
        "validation_start": 40,
        "validation_end": 70,
        "expected_scenario": "B",
    },
    {
        "name": "scenario_c",
        "fit_end": 40,
        "calibration_start": 40,
        "calibration_end": 70,
        "validation_start": 70,
        "validation_end": 105,
        "expected_scenario": "C",
    },
    {
        "name": "scenario_d",
        "fit_end": 70,
        "calibration_start": 70,
        "calibration_end": 105,
        "validation_start": 105,
        "validation_end": 140,
        "expected_scenario": "D",
    },
    {
        "name": "normal_tail",
        "fit_end": 105,
        "calibration_start": 105,
        "calibration_end": 140,
        "validation_start": 140,
        "validation_end": 150,
        "expected_scenario": None,
    },
)


def run_phase04_validation(
    feature_path: Path,
    labels_path: Path,
    output_dir: Path,
) -> dict[str, Path]:
    output_dir = output_dir.expanduser().resolve()
    protected_paths = {
        feature_path.expanduser().resolve(),
        labels_path.expanduser().resolve(),
        Path(__file__).resolve().parents[3] / "data" / "evaluation" / "model_evaluation.json",
        Path(__file__).resolve().parents[3] / "data" / "evaluation" / "holdout_predictions.csv",
        Path(__file__).resolve().parents[3]
        / "data"
        / "evaluation"
        / "threshold_calibration_experiment.json",
        output_dir / "model_evaluation.json",
        output_dir / "holdout_predictions.csv",
        output_dir / "threshold_calibration_experiment.json",
        Path(__file__).resolve().parents[3] / "models" / "isolation_forest.joblib",
    }
    if output_dir in protected_paths:
        raise ValueError("Validation output path conflicts with a protected baseline artifact")

    output_names = {
        "chronological_validation_report.json",
        "scenario_validation_report.json",
        "baseline_comparison_report.json",
        "threshold_stability_report.json",
    }
    if any((output_dir / name) in protected_paths for name in output_names):
        raise ValueError("Validation output path conflicts with a protected baseline artifact")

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
    if len(joined) <= FINAL_HOLDOUT_START:
        raise ValueError("Dataset does not contain the protected final holdout boundary")
    training_period = joined.iloc[:FINAL_HOLDOUT_START].copy()
    holdout = joined.iloc[FINAL_HOLDOUT_START:].copy()
    fold_results = [
        _evaluate_window(training_period, definition)
        for definition in VALIDATION_WINDOWS
    ]

    dataset_metadata = {
        "observation_count": len(joined),
        "training_period_observation_count": len(training_period),
        "protected_final_holdout_observation_count": len(holdout),
        "feature_count": len(FEATURE_COLUMNS),
        "ordered_feature_columns": list(FEATURE_COLUMNS),
        "feature_artifact_sha256": _sha256(feature_path),
        "labels_artifact_sha256": _sha256(labels_path),
        "training_period_start": str(training_period.iloc[0]["recorded_at"]),
        "training_period_end": str(training_period.iloc[-1]["recorded_at"]),
        "final_holdout_start": str(holdout.iloc[0]["recorded_at"]),
        "final_holdout_end": str(holdout.iloc[-1]["recorded_at"]),
    }
    metadata = {
        "experiment_timestamp": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset_metadata,
        "model_configuration": MODEL_CONFIGURATION.copy(),
        "random_seed": MODEL_CONFIGURATION["random_state"],
        "threshold_methodology": {
            "production_isolation_forest_threshold": PRODUCTION_THRESHOLD,
            "calibration_threshold": (
                "95th percentile of scores from known-normal observations in a "
                "separate, immediately preceding calibration segment; reporting only."
            ),
            "robust_baseline_threshold": ROBUST_Z_THRESHOLD,
            "final_holdout_labels_used": False,
        },
        "limitations": [
            "All internal validation uses one synthetic farm and flock.",
            "Scenario A occurs before the minimum 30 known-normal fitting observations and cannot be evaluated without violating the chronological/minimum-cohort requirement.",
            "Scenario E is in the protected final holdout; its outcomes are excluded from model fitting, threshold derivation, scoring, and reports.",
            "Scenario B is evaluated at the unchanged zero threshold only because there is no independent prior calibration segment of adequate size.",
            "Calibration segments contain fewer than 30 known-normal observations in some windows; their empirical 95th percentiles are exploratory and coarse.",
            "The normal-tail window contains no abnormalities, so classification ranking and recall are undefined there.",
            "Small synthetic scenario blocks do not establish real-farm generalization or operational alert performance.",
        ],
    }
    reports = {
        "chronological_validation_report.json": {
            **metadata,
            "validation_windows": fold_results,
        },
        "scenario_validation_report.json": {
            **metadata,
            "scenario_evaluation": _scenario_report(fold_results),
        },
        "baseline_comparison_report.json": {
            **metadata,
            "baseline_comparison": _baseline_report(fold_results),
        },
        "threshold_stability_report.json": {
            **metadata,
            "threshold_stability": _threshold_report(fold_results),
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Path] = {}
    for name, report in reports.items():
        path = output_dir / name
        _atomic_write(
            path,
            (json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(
                "utf-8"
            ),
        )
        outputs[name.removesuffix(".json")] = path
    return outputs


def _array_sha256(values: np.ndarray) -> str:
    import hashlib

    return hashlib.sha256(np.asarray(values, dtype=np.float64).tobytes()).hexdigest()


def _model_sha256(model: Pipeline) -> str:
    import hashlib

    return hashlib.sha256(pickle.dumps(model, protocol=pickle.HIGHEST_PROTOCOL)).hexdigest()


def _evaluate_window(
    training_period: pd.DataFrame,
    definition: dict[str, Any],
) -> dict[str, Any]:
    fit = training_period.iloc[: definition["fit_end"]].copy()
    validation = training_period.iloc[
        definition["validation_start"] : definition["validation_end"]
    ].copy()
    if fit.empty or validation.empty:
        raise ValueError(f"Validation window {definition['name']} has an empty cohort")
    if fit["recorded_at_utc"].max() >= validation["recorded_at_utc"].min():
        raise ValueError(f"Validation window {definition['name']} leaks future rows")

    fit_normal = fit.loc[fit["ground_truth"] == "normal"].copy()
    if len(fit_normal) < MINIMUM_NORMAL_TRAINING_ROWS:
        raise ValueError(
            f"Validation window {definition['name']} has only {len(fit_normal)} "
            "known-normal fitting observations"
        )
    fit_matrix = fit_normal.loc[:, FEATURE_COLUMNS]
    all_missing = fit_matrix.isna().all(axis=0)
    if all_missing.any():
        raise ValueError(
            "Features are entirely missing in the fitting cohort: "
            + ", ".join(fit_matrix.columns[all_missing].tolist())
        )
    model = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("model", IsolationForest(**MODEL_CONFIGURATION)),
        ]
    )
    model.fit(fit_matrix)

    validation_matrix = validation.loc[:, FEATURE_COLUMNS]
    isolation_scores = -model.decision_function(validation_matrix)
    robust_baseline = _fit_robust_baseline(fit_matrix)
    robust_scores = _robust_scores(robust_baseline, validation_matrix)

    calibration: dict[str, Any] | None = None
    thresholds: dict[str, float] = {
        "isolation_forest_auto_zero": PRODUCTION_THRESHOLD,
        "robust_deviation_3_5": ROBUST_Z_THRESHOLD,
    }
    calibration_start = definition["calibration_start"]
    calibration_end = definition["calibration_end"]
    if calibration_start is not None and calibration_end is not None:
        calibration = training_period.iloc[calibration_start:calibration_end].copy()
        if fit["recorded_at_utc"].max() >= calibration["recorded_at_utc"].min():
            raise ValueError(f"Validation window {definition['name']} has invalid calibration order")
        calibration_normal = calibration.loc[
            calibration["ground_truth"] == "normal"
        ]
        calibration_matrix = calibration_normal.loc[:, FEATURE_COLUMNS]
        if len(calibration_normal) >= MINIMUM_CALIBRATION_NORMAL_ROWS:
            calibration_scores = -model.decision_function(
                calibration_normal.loc[:, FEATURE_COLUMNS]
            )
            thresholds["isolation_forest_calibrated_q95"] = float(
                np.quantile(calibration_scores, CALIBRATION_QUANTILE, method="linear")
            )
        else:
            calibration_scores = np.array([], dtype=float)
        calibration_robust_scores = _robust_scores(
            robust_baseline,
            calibration_matrix,
        )
        if len(calibration_normal) >= MINIMUM_CALIBRATION_NORMAL_ROWS:
            thresholds["robust_deviation_calibrated_q95"] = float(
                np.quantile(
                    calibration_robust_scores,
                    CALIBRATION_QUANTILE,
                    method="linear",
                )
            )
        calibration = {
            "start": str(calibration.iloc[0]["recorded_at"]),
            "end": str(calibration.iloc[-1]["recorded_at"]),
            "observation_count": len(calibration),
            "known_normal_count": len(calibration_normal),
            "known_abnormal_count": int(calibration["ground_truth"].eq("abnormal").sum()),
            "missing_feature_cells": int(calibration_matrix.isna().sum().sum()),
            "minimum_normal_count_for_candidate_threshold": MINIMUM_CALIBRATION_NORMAL_ROWS,
            "recommended_normal_count_for_candidate_threshold": (
                RECOMMENDED_CALIBRATION_NORMAL_ROWS
            ),
            "candidate_thresholds_available": (
                len(calibration_normal) >= MINIMUM_CALIBRATION_NORMAL_ROWS
            ),
            "isolation_forest_normal_score_summary": (
                _score_summary(calibration_scores)
                if len(calibration_scores)
                else None
            ),
            "robust_baseline_normal_score_summary": (
                _score_summary(calibration_robust_scores)
                if len(calibration_robust_scores)
                else None
            ),
        }

    y = validation["ground_truth"].eq("abnormal").to_numpy(dtype=bool)
    scores = {
        "isolation_forest": isolation_scores,
        "robust_deviation": robust_scores,
    }
    threshold_metrics: dict[str, Any] = {}
    for method, threshold in thresholds.items():
        score_name = "robust_deviation" if method.startswith("robust") else "isolation_forest"
        threshold_metrics[method] = _classification_metrics(
            scores[score_name],
            y,
            threshold,
        )

    scenario = definition["expected_scenario"]
    actual_scenario = (
        validation["scenario_id"].eq(scenario).to_numpy(dtype=bool)
        if scenario
        else np.zeros(len(validation), dtype=bool)
    )
    scenario_metrics: dict[str, Any] | None = None
    if scenario:
        scenario_metrics = {
            "scenario_id": scenario,
            "observation_count": int(actual_scenario.sum()),
            "validation_window_observation_count": len(validation),
            "metrics_at_production_threshold": _classification_metrics(
                isolation_scores,
                actual_scenario,
                PRODUCTION_THRESHOLD,
            ),
            "score_distributions": {
                name: {
                    "scenario_observations": _score_summary(values[actual_scenario]),
                    "other_validation_observations": _score_summary(values[~actual_scenario]),
                }
                for name, values in scores.items()
            },
        }
    return {
        "name": definition["name"],
        "expected_scenario": scenario,
        "fit": {
            "start": str(fit.iloc[0]["recorded_at"]),
            "end": str(fit.iloc[-1]["recorded_at"]),
            "observation_count": len(fit),
            "known_normal_count": len(fit_normal),
            "known_abnormal_count": int(fit["ground_truth"].eq("abnormal").sum()),
            "missing_feature_cells": int(fit_matrix.isna().sum().sum()),
            "rows_with_missing_features": int(fit_matrix.isna().any(axis=1).sum()),
            "imputer_statistics_sha256": _array_sha256(
                model.named_steps["imputer"].statistics_
            ),
            "fitted_model_sha256": _model_sha256(model),
            "training_only_label_use": (
                "Known-normal labels select fitting rows; labels are not model inputs."
            ),
        },
        "validation": {
            "start": str(validation.iloc[0]["recorded_at"]),
            "end": str(validation.iloc[-1]["recorded_at"]),
            "observation_count": len(validation),
            "known_normal_count": int(validation["ground_truth"].eq("normal").sum()),
            "known_abnormal_count": int(validation["ground_truth"].eq("abnormal").sum()),
            "scenario_counts": {
                key: int(value)
                for key, value in validation.loc[
                    validation["ground_truth"].eq("abnormal"), "scenario_id"
                ].value_counts().sort_index().items()
            },
            "missing_feature_cells": int(validation_matrix.isna().sum().sum()),
            "rows_with_missing_features": int(validation_matrix.isna().any(axis=1).sum()),
            "missing_features": {
                str(column): int(count)
                for column, count in validation_matrix.isna().sum().items()
                if count
            },
            "score_summaries": {
                name: _labelled_score_summaries(values, y)
                for name, values in scores.items()
            },
            "ranking_metrics": {
                name: _ranking_metrics(values, y) for name, values in scores.items()
            },
            "thresholds": threshold_metrics,
            "scenario_metrics": scenario_metrics,
        },
        "calibration": calibration,
        "feature_investigation": _feature_investigation(
            fit_matrix,
            validation_matrix,
            validation["scenario_id"].to_numpy(dtype=str),
            validation["ground_truth"].eq("abnormal").to_numpy(dtype=bool),
            scenario,
        ),
    }


def _fit_robust_baseline(matrix: pd.DataFrame) -> dict[str, Any]:
    medians = matrix.median()
    deviations = matrix.subtract(medians).abs().median()
    scales = deviations * 1.4826
    fallback = matrix.quantile(0.75) - matrix.quantile(0.25)
    scales = scales.mask(scales <= 0, fallback / 1.349)
    active_columns = scales[scales > 0].index.tolist()
    if not active_columns:
        raise ValueError("Robust-deviation baseline has no variable fitting features")
    return {
        "medians": medians.loc[active_columns],
        "scales": scales.loc[active_columns],
        "active_columns": active_columns,
        "ignored_zero_scale_features": [
            column for column in FEATURE_COLUMNS if column not in active_columns
        ],
    }


def _robust_scores(baseline: dict[str, Any], matrix: pd.DataFrame) -> np.ndarray:
    columns = baseline["active_columns"]
    medians = baseline["medians"]
    scales = baseline["scales"]
    numeric = matrix.loc[:, columns]
    imputed = numeric.fillna(medians)
    deviations = imputed.subtract(medians).abs().divide(scales)
    return deviations.max(axis=1).to_numpy(dtype=float)


def _classification_metrics(
    scores: np.ndarray,
    actual: np.ndarray,
    threshold: float,
) -> dict[str, int | float]:
    predicted = apply_anomaly_threshold(scores, threshold)
    true_negative, false_positive, false_negative, true_positive = (
        int(value)
        for value in confusion_matrix(actual, predicted, labels=[False, True]).ravel()
    )
    return {
        "threshold": float(threshold),
        "true_positives": true_positive,
        "false_positives": false_positive,
        "true_negatives": true_negative,
        "false_negatives": false_negative,
        "precision": float(precision_score(actual, predicted, zero_division=0)),
        "recall": float(recall_score(actual, predicted, zero_division=0)),
        "f1_score": float(f1_score(actual, predicted, zero_division=0)),
        "false_positive_rate": (
            false_positive / (false_positive + true_negative)
            if false_positive + true_negative
            else None
        ),
    }


def _ranking_metrics(scores: np.ndarray, actual: np.ndarray) -> dict[str, float | int | None]:
    y = np.asarray(actual, dtype=bool)
    result: dict[str, float | int | None] = {
        "observation_count": len(y),
        "abnormal_count": int(y.sum()),
        "roc_auc": None,
        "average_precision": None,
    }
    if len(np.unique(y)) == 2:
        result["roc_auc"] = float(roc_auc_score(y, scores))
        result["average_precision"] = float(average_precision_score(y, scores))
    return result


def _labelled_score_summaries(
    scores: np.ndarray,
    actual: np.ndarray,
) -> dict[str, Any]:
    y = np.asarray(actual, dtype=bool)
    return {
        "known_normal": (
            _score_summary(scores[~y])
            if (~y).any()
            else None
        ),
        "known_abnormal": _score_summary(scores[y]) if y.any() else None,
    }


def _score_summary(scores: np.ndarray) -> dict[str, Any]:
    values = np.asarray(scores, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("Score summaries require finite, non-empty one-dimensional values")
    quantiles = np.quantile(values, (0.05, 0.25, 0.5, 0.75, 0.90, 0.95))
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
            "q50": float(quantiles[2]),
            "q75": float(quantiles[3]),
            "q90": float(quantiles[4]),
            "q95": float(quantiles[5]),
        },
    }


def _feature_investigation(
    fitting_matrix: pd.DataFrame,
    validation_matrix: pd.DataFrame,
    scenario_ids: np.ndarray,
    actual_abnormal: np.ndarray,
    expected_scenario: str | None,
) -> dict[str, Any]:
    median = fitting_matrix.median()
    mad = fitting_matrix.subtract(median).abs().median()
    iqr_scale = (
        fitting_matrix.quantile(0.75) - fitting_matrix.quantile(0.25)
    ) / 1.349
    scale = (mad * 1.4826).mask(mad <= 0, iqr_scale)
    active = scale[scale > 0].index.tolist()
    missing_counts = validation_matrix.isna().sum()
    correlations = fitting_matrix.loc[:, active].corr().abs()
    pairs: list[dict[str, Any]] = []
    for position, left in enumerate(active):
        for right in active[position + 1 :]:
            value = float(correlations.loc[left, right])
            if value >= 0.95:
                pairs.append(
                    {"feature_a": left, "feature_b": right, "absolute_correlation": value}
                )
    pairs.sort(key=lambda pair: pair["absolute_correlation"], reverse=True)

    scenario_features: list[dict[str, Any]] = []
    if expected_scenario is not None:
        scenario_mask = np.asarray(scenario_ids == expected_scenario) & np.asarray(
            actual_abnormal, dtype=bool
        )
        if scenario_mask.any():
            selected = validation_matrix.loc[scenario_mask, active]
            z = selected.subtract(median.loc[active]).abs().divide(scale.loc[active])
            feature_scores = z.median(axis=0).sort_values(ascending=False)
            scenario_features = [
                {
                    "feature": feature,
                    "median_absolute_robust_deviation": float(value),
                    "scenario_missing_count": int(
                        validation_matrix.loc[scenario_mask, feature].isna().sum()
                    ),
                }
                for feature, value in feature_scores.head(10).items()
            ]
    return {
        "method": (
            "Descriptive per-feature absolute robust deviations from fitting-normal "
            "median and MAD; no features were selected or removed."
        ),
        "scenario_deviation_features": scenario_features,
        "top_correlated_fitting_normal_pairs": pairs[:20],
        "correlated_fitting_normal_pair_count": len(pairs),
        "correlation_cutoff": 0.95,
        "zero_scale_feature_count": len(FEATURE_COLUMNS) - len(active),
        "missing_validation_feature_count": int(missing_counts.sum()),
        "validation_features_with_missing_values": {
            str(name): int(count)
            for name, count in missing_counts.items()
            if count
        },
        "fitting_feature_count": len(FEATURE_COLUMNS),
        "features_with_usable_robust_scale": len(active),
    }


def _scenario_report(folds: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for fold in folds:
        metrics = fold["validation"]["scenario_metrics"]
        if metrics is not None:
            result[metrics["scenario_id"]] = {
                "validation_window": fold["name"],
                "metrics": metrics,
            }
    return {
        "evaluated_scenarios": result,
        "not_evaluated": {
            "A": "The scenario occurs before 30 known-normal fitting observations are available.",
            "E": "Scenario E is confined to the protected final holdout and was excluded.",
        },
    }


def _baseline_report(folds: list[dict[str, Any]]) -> dict[str, Any]:
    comparisons: list[dict[str, Any]] = []
    for fold in folds:
        validation = fold["validation"]
        methods = {}
        for name in ("isolation_forest", "robust_deviation"):
            methods[name] = {
                "ranking": validation["ranking_metrics"][name],
                "production_or_fixed_threshold": validation["thresholds"][
                    "isolation_forest_auto_zero"
                    if name == "isolation_forest"
                    else "robust_deviation_3_5"
                ],
                "calibrated_q95": validation["thresholds"].get(
                    "isolation_forest_calibrated_q95"
                    if name == "isolation_forest"
                    else "robust_deviation_calibrated_q95"
                ),
            }
        comparisons.append(
            {
                "window": fold["name"],
                "fit_normal_count": fold["fit"]["known_normal_count"],
                "validation_counts": validation["scenario_counts"],
                "methods": methods,
            }
        )
    return {
        "methods": {
            "isolation_forest": (
                "Existing Isolation Forest with training-normal median imputation; "
                "ranking is measured independently of binary threshold."
            ),
            "robust_deviation": (
                "Maximum per-feature absolute deviation from fitting-normal median, "
                "scaled by 1.4826*MAD with IQR fallback; fixed |robust z| > 3.5. "
                "This deliberately simple, interpretable comparator may be sensitive "
                "to correlated features and the maximum-over-72 multiple-comparison effect."
            ),
        },
        "windows": comparisons,
    }


def _threshold_report(folds: list[dict[str, Any]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for fold in folds:
        validation = fold["validation"]
        for method, result in validation["thresholds"].items():
            rows.append(
                {
                    "window": fold["name"],
                    "method": method,
                    "threshold": result["threshold"],
                    "validation_normal_false_positive_rate": result[
                        "false_positive_rate"
                    ],
                    "validation_true_positives": result["true_positives"],
                    "validation_false_negatives": result["false_negatives"],
                    "calibration_normal_count": (
                        fold["calibration"]["known_normal_count"]
                        if fold["calibration"]
                        else None
                    ),
                }
            )
    return {
        "thresholds_are_experimental_only": True,
        "production_threshold_unchanged": PRODUCTION_THRESHOLD,
        "calibration_quantile": CALIBRATION_QUANTILE,
        "minimum_calibration_normal_count": MINIMUM_CALIBRATION_NORMAL_ROWS,
        "recommended_calibration_normal_count": RECOMMENDED_CALIBRATION_NORMAL_ROWS,
        "windows": rows,
        "interpretation": (
            "Validation FPR and detections are reported after thresholds were derived "
            "from earlier segments. They do not select a production threshold."
        ),
    }
