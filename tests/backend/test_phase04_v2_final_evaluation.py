from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import backend.app.services.phase04_v2_final_evaluation as final_module
from backend.app.services.phase04_v2_experiment import BENCHMARK_ROOT
from backend.app.services.phase04_v2_final_evaluation import (
    BASELINE_CONFIGURATION,
    BASELINE_THRESHOLD,
    CANDIDATE_CONFIGURATION,
    CANDIDATE_THRESHOLD,
    FINAL_PREDICTIONS_NAME,
    FINAL_REPORT_NAME,
    run_final_holdout_evaluation,
    _read_csv_slice,
)


def _protected_hashes() -> dict[str, str]:
    project_root = Path(__file__).resolve().parents[2]
    paths = (
        "data/raw/layer_observations.csv",
        "data/labels/scenario_labels.csv",
        "data/processed/processed_features.csv",
        "data/processed/feature_quality_report.json",
        "data/configs/farm_config.json",
        "data/configs/flock_config.json",
        "data/dataset_manifest.json",
        "data/evaluation/model_evaluation.json",
        "data/evaluation/holdout_predictions.csv",
        "data/evaluation/threshold_calibration_experiment.json",
        "data/evaluation/chronological_validation_report.json",
        "data/evaluation/scenario_validation_report.json",
        "data/evaluation/baseline_comparison_report.json",
        "data/evaluation/threshold_stability_report.json",
        "models/isolation_forest.joblib",
    )
    return {
        relative: hashlib.sha256((project_root / relative).read_bytes()).hexdigest()
        for relative in paths
    }


def test_candidate_and_baseline_are_frozen():
    assert BASELINE_CONFIGURATION == {
        "name": "current_200_auto",
        "n_estimators": 200,
        "max_samples": "auto",
        "contamination": "auto",
        "random_state": 42,
        "n_jobs": 1,
    }
    assert CANDIDATE_CONFIGURATION == {
        "name": "larger_sample_200_512",
        "n_estimators": 200,
        "max_samples": 512,
        "contamination": "auto",
        "random_state": 42,
        "n_jobs": 1,
    }
    assert BASELINE_THRESHOLD == 0.0
    assert CANDIDATE_THRESHOLD == -0.00865960


def test_csv_slice_reads_only_the_requested_rows(tmp_path):
    path = tmp_path / "slice.csv"
    path.write_text("id,value\none,1\ntwo,2\n\"malformed", encoding="utf-8")

    frame = _read_csv_slice(path, 0, 2)

    assert frame.to_dict("records") == [
        {"id": "one", "value": "1"},
        {"id": "two", "value": "2"},
    ]


def test_final_evaluation_trains_on_train_and_reads_labels_after_scoring(
    tmp_path,
    monkeypatch,
):
    protected_before = _protected_hashes()
    fit_calls = []
    score_calls = []
    label_slice_reads = []
    real_read_slice = final_module._read_csv_slice

    def fake_fit(train_features, train_labels, configuration):
        fit_calls.append(
            (
                train_features["record_id"].tolist(),
                train_labels["record_id"].tolist(),
                train_features["recorded_at"].tolist(),
                dict(configuration),
            )
        )
        return dict(configuration), int(train_labels["ground_truth"].eq("normal").sum())

    def fake_scores(pipeline, features):
        score_calls.append((pipeline["name"], features["record_id"].tolist()))
        return np.where(np.arange(len(features)) % 4 == 0, 0.01, -0.02)

    def checked_read_slice(path, start_row, row_count):
        result = real_read_slice(path, start_row, row_count)
        if Path(path).name == "scenario_labels.csv" and start_row > 0:
            label_slice_reads.append((start_row, row_count, len(score_calls)))
        return result

    monkeypatch.setattr(final_module, "_fit_pipeline", fake_fit)
    monkeypatch.setattr(final_module, "_scores", fake_scores)
    monkeypatch.setattr(final_module, "_read_csv_slice", checked_read_slice)
    outputs = run_final_holdout_evaluation(
        BENCHMARK_ROOT,
        tmp_path / "phase04_v2",
    )

    report = json.loads(outputs["report"].read_text(encoding="utf-8"))
    predictions = pd.read_csv(outputs["predictions"])
    assert [call[3] for call in fit_calls] == [
        BASELINE_CONFIGURATION,
        CANDIDATE_CONFIGURATION,
    ]
    assert all(len(call[0]) == len(call[1]) == 1752 for call in fit_calls)
    assert all(
        "2025-01-01" <= timestamp[:10] <= "2025-08-07"
        for _, _, timestamps, _ in fit_calls
        for timestamp in timestamps
    )
    assert len(score_calls) == 2
    assert all(len(ids) == 584 for _, ids in score_calls)
    assert label_slice_reads == [(2336, 584, 2)]
    assert report["candidate"]["configuration"] == CANDIDATE_CONFIGURATION
    assert report["candidate"]["threshold"] == CANDIDATE_THRESHOLD
    assert report["holdout"]["observation_count"] == 584
    assert report["holdout_used_for_training_or_threshold_selection"] is False
    assert report["holdout_labels_read_after_training_and_scoring"] is True
    assert len(predictions) == 584
    assert FINAL_REPORT_NAME == outputs["report"].name
    assert FINAL_PREDICTIONS_NAME == outputs["predictions"].name
    assert _protected_hashes() == protected_before


def test_final_evaluation_refuses_existing_outputs_without_permission(tmp_path):
    output_dir = tmp_path / "phase04_v2"
    output_dir.mkdir(parents=True)
    (output_dir / FINAL_REPORT_NAME).write_text("reserved", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exist"):
        run_final_holdout_evaluation(BENCHMARK_ROOT, output_dir)
