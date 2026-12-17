import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest

from backend.app.services.anomaly_detection import (
    FEATURE_COLUMNS,
)
from backend.app.services.phase04_validation import (
    PRODUCTION_THRESHOLD,
    ROBUST_Z_THRESHOLD,
    _classification_metrics,
    run_phase04_validation,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FEATURES = PROJECT_ROOT / "data" / "processed" / "processed_features.csv"
SOURCE_LABELS = PROJECT_ROOT / "data" / "labels" / "scenario_labels.csv"
PROTECTED = (
    PROJECT_ROOT / "data" / "raw" / "layer_observations.csv",
    PROJECT_ROOT / "data" / "labels" / "scenario_labels.csv",
    PROJECT_ROOT / "data" / "processed" / "processed_features.csv",
    PROJECT_ROOT / "models" / "isolation_forest.joblib",
    PROJECT_ROOT / "data" / "evaluation" / "model_evaluation.json",
    PROJECT_ROOT / "data" / "evaluation" / "holdout_predictions.csv",
    PROJECT_ROOT / "data" / "evaluation" / "threshold_calibration_experiment.json",
)


def copy_sources(root: Path) -> tuple[Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    features = root / "processed_features.csv"
    labels = root / "scenario_labels.csv"
    shutil.copyfile(SOURCE_FEATURES, features)
    shutil.copyfile(SOURCE_LABELS, labels)
    return features, labels


def generate_reports(root: Path) -> dict[str, dict]:
    features, labels = copy_sources(root)
    paths = run_phase04_validation(features, labels, root / "reports")
    return {
        key: json.loads(path.read_text(encoding="utf-8"))
        for key, path in paths.items()
    }


def test_validation_windows_are_chronological_and_exclude_final_holdout(tmp_path):
    reports = generate_reports(tmp_path)
    report = reports["chronological_validation_report"]

    assert report["dataset"]["training_period_observation_count"] == 150
    assert report["dataset"]["protected_final_holdout_observation_count"] == 65
    previous_end = None
    for window in report["validation_windows"]:
        fit = window["fit"]
        validation = window["validation"]
        assert fit["end"] < validation["start"]
        if previous_end is not None:
            assert validation["start"] >= previous_end
        previous_end = validation["end"]
        assert not validation["start"].startswith("2025-09-28")
        assert fit["known_normal_count"] >= 30
        assert window["expected_scenario"] in (None, "B", "C", "D")
    assert report["dataset"]["final_holdout_start"] == "2025-09-28T09:00:00+00:00"
    assert report["threshold_methodology"]["final_holdout_labels_used"] is False


def test_training_only_preprocessing_excludes_later_validation_values(tmp_path):
    baseline = tmp_path / "baseline"
    changed = tmp_path / "changed"
    baseline_features, baseline_labels = copy_sources(baseline)
    changed_features, changed_labels = copy_sources(changed)

    features = pd.read_csv(changed_features, keep_default_na=False)
    features[FEATURE_COLUMNS[0]] = features[FEATURE_COLUMNS[0]].astype(str)
    features.loc[40:69, FEATURE_COLUMNS[0]] = "999999999"
    features.to_csv(changed_features, index=False, lineterminator="\n")

    baseline_report = json.loads(
        run_phase04_validation(
            baseline_features,
            baseline_labels,
            baseline / "reports",
        )["chronological_validation_report"].read_text(encoding="utf-8")
    )
    changed_report = json.loads(
        run_phase04_validation(
            changed_features,
            changed_labels,
            changed / "reports",
        )["chronological_validation_report"].read_text(encoding="utf-8")
    )
    base_fit = baseline_report["validation_windows"][0]["fit"]
    changed_fit = changed_report["validation_windows"][0]["fit"]

    assert base_fit["imputer_statistics_sha256"] == changed_fit[
        "imputer_statistics_sha256"
    ]
    assert base_fit["fitted_model_sha256"] == changed_fit["fitted_model_sha256"]


def test_validation_labels_do_not_change_fitted_model_or_thresholds(tmp_path):
    baseline = tmp_path / "baseline"
    changed = tmp_path / "changed"
    baseline_reports = generate_reports(baseline)
    changed_features, changed_labels = copy_sources(changed)
    labels = pd.read_csv(changed_labels, dtype=str, keep_default_na=False)
    labels.loc[40, "ground_truth"] = "abnormal"
    labels.loc[40, "scenario_id"] = "B"
    labels.loc[40, "scenario_category"] = "validation-label-only"
    labels.loc[40, "scenario_window_id"] = "validation-label-only"
    labels.to_csv(changed_labels, index=False, lineterminator="\n")
    changed_paths = run_phase04_validation(
        changed_features,
        changed_labels,
        changed / "reports",
    )
    changed_report = json.loads(
        changed_paths["chronological_validation_report"].read_text(encoding="utf-8")
    )

    base_window = baseline_reports["chronological_validation_report"][
        "validation_windows"
    ][0]
    changed_window = changed_report["validation_windows"][0]
    assert base_window["fit"]["fitted_model_sha256"] == changed_window["fit"][
        "fitted_model_sha256"
    ]
    assert base_window["validation"]["thresholds"][
        "isolation_forest_auto_zero"
    ]["threshold"] == PRODUCTION_THRESHOLD
    assert base_window["validation"]["thresholds"][
        "isolation_forest_auto_zero"
    ]["threshold"] == changed_window["validation"]["thresholds"][
        "isolation_forest_auto_zero"
    ]["threshold"]


def test_final_holdout_label_changes_do_not_change_validation_results(tmp_path):
    baseline = tmp_path / "baseline"
    changed = tmp_path / "changed"
    baseline_reports = generate_reports(baseline)
    changed_features, changed_labels = copy_sources(changed)
    labels = pd.read_csv(changed_labels, dtype=str, keep_default_na=False)
    labels.loc[150:, "ground_truth"] = "normal"
    labels.loc[150:, "scenario_id"] = ""
    labels.loc[150:, "scenario_category"] = "normal"
    labels.loc[150:, "scenario_window_id"] = ""
    labels.to_csv(changed_labels, index=False, lineterminator="\n")
    changed_paths = run_phase04_validation(
        changed_features,
        changed_labels,
        changed / "reports",
    )
    changed_report = json.loads(
        changed_paths["chronological_validation_report"].read_text(encoding="utf-8")
    )

    assert baseline_reports["chronological_validation_report"][
        "validation_windows"
    ] == changed_report["validation_windows"]


def test_scenario_metrics_are_correct_and_unrepresented_scenarios_are_not_claimed(
    tmp_path,
):
    reports = generate_reports(tmp_path)
    scenario_report = reports["scenario_validation_report"]["scenario_evaluation"]

    assert set(scenario_report["evaluated_scenarios"]) == {"B", "C", "D"}
    assert "A" in scenario_report["not_evaluated"]
    assert "E" in scenario_report["not_evaluated"]
    for item in scenario_report["evaluated_scenarios"].values():
        metrics = item["metrics"]
        assert metrics["observation_count"] == 7
        assert metrics["validation_window_observation_count"] >= 30
        assert 0 <= metrics["metrics_at_production_threshold"]["precision"] <= 1
        assert 0 <= metrics["metrics_at_production_threshold"]["recall"] <= 1
        assert 0 <= metrics["metrics_at_production_threshold"]["f1_score"] <= 1
        assert metrics["score_distributions"]["isolation_forest"][
            "scenario_observations"
        ]["observation_count"] == 7


def test_fixed_and_calibrated_thresholds_are_reported_without_production_change(
    tmp_path,
):
    reports = generate_reports(tmp_path)
    report = reports["threshold_stability_report"]["threshold_stability"]

    assert report["production_threshold_unchanged"] == PRODUCTION_THRESHOLD
    assert report["thresholds_are_experimental_only"] is True
    assert report["minimum_calibration_normal_count"] == 20
    assert report["recommended_calibration_normal_count"] == 30
    calibrated = [
        row
        for row in report["windows"]
        if row["method"] == "isolation_forest_calibrated_q95"
    ]
    assert {row["window"] for row in calibrated} == {"scenario_c", "scenario_d", "normal_tail"}
    assert all(row["threshold"] > PRODUCTION_THRESHOLD for row in calibrated)
    assert all(row["calibration_normal_count"] < 30 for row in calibrated)
    assert all(
        row["method"] != "robust_deviation_3_5"
        or row["threshold"] == ROBUST_Z_THRESHOLD
        for row in report["windows"]
    )


def test_classification_metrics_match_known_thresholded_example():
    result = _classification_metrics(
        np.array([0.0, 0.1, 0.2, 0.3]),
        np.array([False, True, False, True]),
        threshold=0.15,
    )

    assert result == {
        "threshold": 0.15,
        "true_positives": 1,
        "false_positives": 1,
        "true_negatives": 1,
        "false_negatives": 1,
        "precision": 0.5,
        "recall": 0.5,
        "f1_score": 0.5,
        "false_positive_rate": 0.5,
    }


def test_robust_baseline_is_reproducible_and_ranking_is_separate(tmp_path):
    first = generate_reports(tmp_path / "first")
    second = generate_reports(tmp_path / "second")

    first_report = first["baseline_comparison_report"]["baseline_comparison"]
    second_report = second["baseline_comparison_report"]["baseline_comparison"]
    assert first_report == second_report
    assert len(first_report["windows"]) == 4
    for window in first_report["windows"]:
        assert "ranking" in window["methods"]["isolation_forest"]
        assert "production_or_fixed_threshold" in window["methods"]["isolation_forest"]
        assert "maximum-over-72 multiple-comparison effect" in first_report["methods"][
            "robust_deviation"
        ]


def test_protected_artifacts_are_unchanged_and_outputs_cannot_overwrite_baseline(
    tmp_path,
):
    before = {path: path.read_bytes() for path in PROTECTED}
    features, labels = copy_sources(tmp_path)
    with pytest.raises(ValueError, match="conflicts with a protected baseline artifact"):
        run_phase04_validation(
            features,
            labels,
            PROJECT_ROOT / "data" / "evaluation" / "model_evaluation.json",
        )

    reports = run_phase04_validation(features, labels, tmp_path / "isolated-evaluation")
    assert set(reports) == {
        "chronological_validation_report",
        "scenario_validation_report",
        "baseline_comparison_report",
        "threshold_stability_report",
    }
    assert all(path.is_file() for path in reports.values())
    assert all(path.read_bytes() == value for path, value in before.items())
