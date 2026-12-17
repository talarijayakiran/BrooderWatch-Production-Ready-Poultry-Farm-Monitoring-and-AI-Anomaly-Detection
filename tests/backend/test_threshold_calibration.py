import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest

from backend.app.services.anomaly_detection import FEATURE_COLUMNS, METADATA_COLUMNS
from backend.app.services.threshold_calibration import (
    _fit_and_calibrate,
    apply_anomaly_threshold,
    run_threshold_calibration_experiment,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FEATURES = PROJECT_ROOT / "data" / "processed" / "processed_features.csv"
SOURCE_LABELS = PROJECT_ROOT / "data" / "labels" / "scenario_labels.csv"


def copy_sources(root: Path) -> tuple[Path, Path]:
    features = root / "processed_features.csv"
    labels = root / "scenario_labels.csv"
    shutil.copyfile(SOURCE_FEATURES, features)
    shutil.copyfile(SOURCE_LABELS, labels)
    return features, labels


def read_report(root: Path, label_name: str = "scenario_labels.csv") -> dict:
    output = root / "threshold_calibration_experiment.json"
    run_threshold_calibration_experiment(
        root / "processed_features.csv",
        root / label_name,
        output,
    )
    return json.loads(output.read_text(encoding="utf-8"))


def test_experiment_uses_ordered_chronological_segments_and_no_random_split(tmp_path):
    features, labels = copy_sources(tmp_path)
    original_report = read_report(tmp_path)

    frame = pd.read_csv(
        features,
        dtype={column: str for column in METADATA_COLUMNS},
        keep_default_na=False,
    ).iloc[::-1]
    frame.to_csv(features, index=False, lineterminator="\n")
    reversed_input_report = read_report(tmp_path)

    selected = original_report["selected_internal_split"]
    assert selected["fit_period"] == {
        "start": "2025-05-01T09:00:00+00:00",
        "end": "2025-08-08T09:00:00+00:00",
    }
    assert selected["calibration_period"] == {
        "start": "2025-08-09T09:00:00+00:00",
        "end": "2025-09-27T09:00:00+00:00",
    }
    assert original_report["protocol"]["random_splitting"] is False
    assert original_report["protocol"]["final_holdout_used_for_fit_or_calibration"] is False
    assert original_report["candidate_thresholds"] == reversed_input_report[
        "candidate_thresholds"
    ]
    assert labels.is_file()


def test_internal_split_comparison_counts_only_chronological_training_rows(tmp_path):
    copy_sources(tmp_path)
    report = read_report(tmp_path)
    comparison = report["internal_split_comparison"]

    assert comparison == [
        {
            "fitting_observations": 90,
            "calibration_observations": 60,
            "fitting_normal_observations": 76,
            "fitting_abnormal_observations": 14,
            "calibration_normal_observations": 46,
            "calibration_abnormal_observations": 14,
        },
        {
            "fitting_observations": 100,
            "calibration_observations": 50,
            "fitting_normal_observations": 79,
            "fitting_abnormal_observations": 21,
            "calibration_normal_observations": 43,
            "calibration_abnormal_observations": 7,
        },
        {
            "fitting_observations": 105,
            "calibration_observations": 45,
            "fitting_normal_observations": 84,
            "fitting_abnormal_observations": 21,
            "calibration_normal_observations": 38,
            "calibration_abnormal_observations": 7,
        },
        {
            "fitting_observations": 110,
            "calibration_observations": 40,
            "fitting_normal_observations": 89,
            "fitting_abnormal_observations": 21,
            "calibration_normal_observations": 33,
            "calibration_abnormal_observations": 7,
        },
    ]


def test_final_holdout_label_changes_do_not_change_internal_thresholds(tmp_path):
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_root.mkdir()
    second_root.mkdir()
    copy_sources(first_root)
    _, labels_path = copy_sources(second_root)
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False)
    labels.loc[150:, "ground_truth"] = labels.loc[150:, "ground_truth"].map(
        {"normal": "abnormal", "abnormal": "normal"}
    )
    labels.loc[150:, "scenario_id"] = "HOLDOUT-LABEL-ONLY"
    labels.loc[150:, "scenario_category"] = "holdout-only"
    labels.loc[150:, "scenario_window_id"] = "holdout-only"
    labels.to_csv(labels_path, index=False, lineterminator="\n")

    first = read_report(first_root)
    second = read_report(second_root)

    assert first["selected_internal_split"] == second["selected_internal_split"]
    first_calibration = [
        {key: value for key, value in item.items() if key != "final_holdout_reporting_only"}
        for item in first["candidate_thresholds"]
    ]
    second_calibration = [
        {key: value for key, value in item.items() if key != "final_holdout_reporting_only"}
        for item in second["candidate_thresholds"]
    ]
    assert first_calibration == second_calibration
    assert first["experiment"]["feature_artifact_sha256"] == second["experiment"][
        "feature_artifact_sha256"
    ]


def test_calibration_thresholds_are_reproducible(tmp_path):
    copy_sources(tmp_path)
    first = read_report(tmp_path)
    second = read_report(tmp_path)

    assert first["candidate_thresholds"] == second["candidate_thresholds"]
    assert first["selected_internal_split"] == second["selected_internal_split"]


def test_anomaly_score_direction_and_threshold_application():
    scores = np.array([-0.1, 0.0, 0.1, 0.2])

    np.testing.assert_array_equal(
        apply_anomaly_threshold(scores, 0.0),
        np.array([False, False, True, True]),
    )
    np.testing.assert_array_equal(
        apply_anomaly_threshold(scores, 0.1),
        np.array([False, False, False, True]),
    )
    with pytest.raises(ValueError, match="finite one-dimensional"):
        apply_anomaly_threshold(np.array([0.0, np.inf]), 0.0)


def test_candidates_are_derived_only_from_calibration_normal_scores(tmp_path):
    copy_sources(tmp_path)
    report = read_report(tmp_path)
    candidates = report["candidate_thresholds"]

    assert report["selected_internal_split"]["fitting_normal_observation_count"] == 79
    assert report["selected_internal_split"]["calibration_normal_observation_count"] == 43
    assert candidates[0]["threshold"] == 0.0
    assert candidates[0]["calibration_flagged_normal_observations"] == 17
    assert candidates[0]["calibration_false_positive_rate"] == pytest.approx(17 / 43)
    for candidate in candidates[1:]:
        assert candidate["method"].startswith("known-normal empirical")
        assert candidate["calibration_normal_observations"] == 43
        assert candidate["calibration_false_positive_rate"] == pytest.approx(
            candidate["calibration_flagged_normal_observations"] / 43
        )


def test_small_calibration_normal_cohort_fails_explicitly():
    rows = 130
    frame = pd.DataFrame(
        {
            "ground_truth": ["normal"] * 129 + ["abnormal"],
            **{column: np.arange(rows, dtype=float) for column in FEATURE_COLUMNS},
        }
    )

    with pytest.raises(ValueError, match="Internal calibration normal cohort is too small"):
        _fit_and_calibrate(frame, fit_rows=100)


def test_experiment_does_not_change_baseline_model_or_evaluation_artifact(tmp_path):
    model_path = PROJECT_ROOT / "models" / "isolation_forest.joblib"
    evaluation_path = PROJECT_ROOT / "data" / "evaluation" / "model_evaluation.json"
    before_model = model_path.read_bytes()
    before_evaluation = evaluation_path.read_bytes()
    copy_sources(tmp_path)
    read_report(tmp_path)

    assert model_path.read_bytes() == before_model
    assert evaluation_path.read_bytes() == before_evaluation


def test_experiment_refuses_protected_baseline_output_paths(tmp_path):
    features, labels = copy_sources(tmp_path)
    evaluation_path = PROJECT_ROOT / "data" / "evaluation" / "model_evaluation.json"
    before_evaluation = evaluation_path.read_bytes()

    with pytest.raises(ValueError, match="overwrite a protected baseline artifact"):
        run_threshold_calibration_experiment(features, labels, evaluation_path)

    assert evaluation_path.read_bytes() == before_evaluation


def test_existing_phase04_baseline_behavior_remains_reported(tmp_path):
    copy_sources(tmp_path)
    report = read_report(tmp_path)

    baseline = report["baseline_reference"]
    assert baseline["production_model_fit_normal_count"] == 122
    assert baseline["final_holdout_reporting_only"]["true_positives"] == 7
    assert baseline["final_holdout_reporting_only"]["false_positives"] == 43
    assert baseline["final_holdout_reporting_only"]["true_negatives"] == 15
    assert baseline["final_holdout_reporting_only"]["false_negatives"] == 0
    assert report["experiment"]["production_model_changed"] is False
    assert report["experiment"]["production_threshold_changed"] is False
