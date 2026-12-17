from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

import backend.app.services.phase04_v2_experiment as experiment_module
from backend.app.services.feature_engineering import FEATURE_COLUMNS
from backend.app.services.phase04_v2_experiment import (
    BENCHMARK_ROOT,
    CONFIGURATIONS,
    _binary_metrics,
    _calibrate_threshold,
    _evaluate_threshold,
    load_train_validation_inputs,
    run_phase04_v2_experiment,
)


def test_loader_returns_only_train_and_validation_partitions():
    (
        train_features,
        train_labels,
        validation_features,
        validation_labels,
        instances,
        partition_info,
    ) = load_train_validation_inputs(BENCHMARK_ROOT)

    assert len(train_features) == partition_info["train"]["observation_count"] == 1752
    assert len(validation_features) == partition_info["validation"]["observation_count"] == 584
    assert len(train_labels) == len(train_features)
    assert len(validation_labels) == len(validation_features)
    assert set(instances["partition"]) == {"train", "validation"}
    assert len(instances) == 30
    assert set(train_labels["record_id"]).isdisjoint(validation_labels["record_id"])
    assert tuple(train_features.columns[5:]) == FEATURE_COLUMNS


def test_threshold_calibration_preserves_observation_and_scenario_event_detection():
    features = pd.DataFrame(
        {
            "record_id": ["n1", "a1", "a2", "b1"],
            "flock_id": ["f1"] * 4,
            "recorded_at": [
                "2025-08-08T09:00:00+00:00",
                "2025-08-09T09:00:00+00:00",
                "2025-08-10T09:00:00+00:00",
                "2025-08-11T09:00:00+00:00",
            ],
        }
    )
    labels = pd.DataFrame(
        {
            "record_id": ["n1", "a1", "a2", "b1"],
            "ground_truth": ["normal", "abnormal", "abnormal", "abnormal"],
            "scenario_type": ["", "A", "A", "B"],
        }
    )
    instances = pd.DataFrame(
        [
            {
                "partition": "validation",
                "flock_id": "f1",
                "scenario_type": "A",
                "start_timestamp": pd.Timestamp("2025-08-09T09:00:00Z"),
                "recovery_end_timestamp": pd.Timestamp("2025-08-10T09:00:00Z"),
            },
            {
                "partition": "validation",
                "flock_id": "f1",
                "scenario_type": "B",
                "start_timestamp": pd.Timestamp("2025-08-11T09:00:00Z"),
                "recovery_end_timestamp": pd.Timestamp("2025-08-11T09:00:00Z"),
            },
        ]
    )
    scores = np.array([0.05, 0.8, 0.1, 0.7])
    reference = _evaluate_threshold(0.0, scores, labels, features, instances)

    threshold, selected = _calibrate_threshold(
        scores,
        labels,
        features,
        instances,
        reference,
    )

    assert threshold == pytest.approx(0.1)
    assert selected["observation"]["true_positives"] >= reference["observation"]["true_positives"]
    assert selected["observation"]["false_positives"] < reference["observation"]["false_positives"]
    for scenario in "ABCDE":
        assert (
            selected["scenario_instances"][scenario]["detected"]
            >= reference["scenario_instances"][scenario]["detected"]
        )


def test_binary_metrics_return_confusion_matrix_and_rates():
    metrics = _binary_metrics(
        np.array([False, False, True, True]),
        np.array([False, True, False, True]),
    )

    assert metrics["confusion_matrix"]["rows_actual_columns_predicted"] == [
        [1, 1],
        [1, 1],
    ]
    assert metrics["precision"] == pytest.approx(0.5)
    assert metrics["recall"] == pytest.approx(0.5)
    assert metrics["f1"] == pytest.approx(0.5)
    assert metrics["false_positive_rate"] == pytest.approx(0.5)


def test_scenario_metrics_label_one_vs_rest_confusion_matrix_correctly():
    from backend.app.services.phase04_v2_experiment import _scenario_metrics

    labels = pd.DataFrame(
        {
            "ground_truth": ["normal", "abnormal", "abnormal"],
            "scenario_type": ["", "A", "B"],
        }
    )
    results = _scenario_metrics(labels, np.array([False, True, True]))

    assert results["A"]["confusion_matrix"]["labels"] == ["not_A", "A"]
    assert results["A"]["confusion_matrix"]["rows_actual_columns_predicted"] == [
        [1, 1],
        [0, 1],
    ]


def test_experiment_writes_only_separate_validation_outputs(tmp_path, monkeypatch):
    test_configurations = tuple(
        {
            **configuration,
            "n_estimators": 12 + index,
        }
        for index, configuration in enumerate(CONFIGURATIONS)
    )
    monkeypatch.setattr(experiment_module, "CONFIGURATIONS", test_configurations)
    outputs = run_phase04_v2_experiment(
        tmp_path / "phase04_v2",
        BENCHMARK_ROOT,
    )
    report = json.loads(outputs["report"].read_text(encoding="utf-8"))
    predictions = pd.read_csv(outputs["validation_predictions"])

    assert report["holdout_accessed"] is False
    assert len(report["configurations"]) == len(CONFIGURATIONS) == 3
    assert report["selected_candidate"]["threshold"] is not None
    assert len(predictions) == 584
    assert set(predictions["ground_truth"]) == {"normal", "abnormal"}
    assert predictions["recorded_at"].max() <= "2025-10-19T23:59:59+00:00"
    assert outputs["report"].parent == outputs["validation_predictions"].parent


def test_experiment_refuses_to_replace_outputs_without_explicit_permission(tmp_path):
    output_dir = tmp_path / "phase04_v2"
    output_dir.mkdir(parents=True)
    (output_dir / "validation_report.json").write_text("reserved", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exist"):
        run_phase04_v2_experiment(output_dir, BENCHMARK_ROOT)
