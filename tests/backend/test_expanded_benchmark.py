from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from backend.app.services.csv_ingestion import PRIMARY_COLUMNS
from backend.app.services.expanded_benchmark import (
    INSTANCE_COLUMNS,
    LABEL_COLUMNS,
    generate_expanded_benchmark,
    load_generation_config,
    validate_expanded_benchmark,
)
from backend.app.services.feature_engineering import FEATURE_COLUMNS, METADATA_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROTECTED = (
    "data/raw/layer_observations.csv",
    "data/labels/scenario_labels.csv",
    "data/processed/processed_features.csv",
    "data/processed/feature_quality_report.json",
    "data/processed/data_quality_cases.csv",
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


def _hashes() -> dict[str, str]:
    result = {}
    for relative in PROTECTED:
        path = PROJECT_ROOT / relative
        if path.is_file():
            result[relative] = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    return result


@pytest.fixture(scope="module")
def generated_benchmark(tmp_path_factory):
    root = tmp_path_factory.mktemp("expanded-benchmark")
    outputs = generate_expanded_benchmark(root, load_generation_config())
    return root, outputs


def test_generation_is_deterministic_for_data_and_labels(tmp_path):
    config = load_generation_config()
    first = tmp_path / "first"
    second = tmp_path / "second"
    protected_before = _hashes()
    generate_expanded_benchmark(first, config)
    generate_expanded_benchmark(second, config)
    assert _hashes() == protected_before

    relative_paths = (
        "raw/layer_observations.csv",
        "labels/scenario_labels.csv",
        "labels/scenario_instances.csv",
        "configs/farms.json",
        "configs/flocks.json",
        "splits/split_manifest.json",
        "processed/processed_features.csv",
        "processed/feature_quality_report.json",
        "reports/benchmark_quality_report.json",
    )
    for relative in relative_paths:
        assert (first / relative).read_bytes() == (second / relative).read_bytes()
    first_manifest = json.loads(
        (first / "reports" / "benchmark_manifest.json").read_text(encoding="utf-8")
    )
    second_manifest = json.loads(
        (second / "reports" / "benchmark_manifest.json").read_text(encoding="utf-8")
    )
    assert first_manifest["file_sha256"] == second_manifest["file_sha256"]
    assert first_manifest["random_seed"] == 42017


def test_schema_counts_config_and_scenario_coverage(generated_benchmark):
    root, _ = generated_benchmark
    observations = pd.read_csv(root / "raw" / "layer_observations.csv")
    labels = pd.read_csv(root / "labels" / "scenario_labels.csv", keep_default_na=False)
    instances = pd.read_csv(root / "labels" / "scenario_instances.csv")
    farms = json.loads((root / "configs" / "farms.json").read_text(encoding="utf-8"))
    flocks = json.loads((root / "configs" / "flocks.json").read_text(encoding="utf-8"))

    assert tuple(observations.columns) == PRIMARY_COLUMNS
    assert tuple(labels.columns) == LABEL_COLUMNS
    assert tuple(instances.columns) == INSTANCE_COLUMNS
    assert len(observations) == 4 * 2 * 365
    assert len(farms) == 4
    assert len(flocks) == 8
    assert observations["record_id"].is_unique
    assert labels["record_id"].is_unique
    assert observations["farm_id"].nunique() == len(farms)
    assert observations["flock_id"].nunique() == len(flocks)
    assert labels.loc[labels["ground_truth"] == "normal", "scenario_type"].eq("").all()
    assert labels.loc[labels["ground_truth"] == "abnormal", "scenario_instance_id"].ne("").all()
    assert instances["scenario_instance_id"].is_unique
    assert instances.groupby(["partition", "scenario_type"]).size().eq(3).all()


def test_daily_timelines_and_existing_ingestion_constraints(generated_benchmark):
    root, _ = generated_benchmark
    observations = pd.read_csv(
        root / "raw" / "layer_observations.csv",
        keep_default_na=False,
    )
    for _, timeline in observations.groupby("flock_id", sort=False):
        timestamps = pd.to_datetime(timeline["recorded_at"], utc=True)
        assert timestamps.is_monotonic_increasing
        assert timestamps.diff().dropna().eq(pd.Timedelta(days=1)).all()
        assert timeline["placement_date"].nunique() == 1
        assert timeline["farm_id"].nunique() == 1
        assert timeline["flock_id"].nunique() == 1

    measured = observations.assign(
        activity=pd.to_numeric(observations["activity_level"]),
        indoor_hum_avg=pd.to_numeric(observations["indoor_humidity_avg_pct"]),
        indoor_hum_max=pd.to_numeric(observations["indoor_humidity_max_pct"]),
        outdoor_hum=pd.to_numeric(observations["outdoor_humidity_pct"]),
        birds=pd.to_numeric(observations["live_birds"]),
        sick=pd.to_numeric(observations["sick_bird_count"]),
        mortality=pd.to_numeric(observations["mortality_count"]),
        eggs=pd.to_numeric(observations["eggs_collected"]),
        broken=pd.to_numeric(observations["broken_eggs"]),
        dirty=pd.to_numeric(observations["dirty_eggs"]),
    )
    assert measured["activity"].between(0, 1).all()
    assert measured["indoor_hum_avg"].between(0, 100).all()
    assert measured["indoor_hum_max"].between(measured["indoor_hum_avg"], 100).all()
    assert measured["outdoor_hum"].between(0, 100).all()
    assert (measured["sick"] <= measured["birds"]).all()
    assert (measured["mortality"] <= measured["birds"]).all()
    assert (measured["broken"] <= measured["eggs"]).all()
    assert (measured["dirty"] <= measured["eggs"]).all()


def test_event_intervals_labels_recovery_and_partition_integrity(generated_benchmark):
    root, _ = generated_benchmark
    instances = pd.read_csv(root / "labels" / "scenario_instances.csv")
    labels = pd.read_csv(root / "labels" / "scenario_labels.csv", keep_default_na=False)
    manifest = json.loads(
        (root / "splits" / "split_manifest.json").read_text(encoding="utf-8")
    )
    assert set(instances["severity"]) == {"mild", "moderate", "severe"}
    assert len(instances["progression_pattern"].unique()) >= 3
    assert len(instances["recovery_behavior"].unique()) >= 3
    for partition, summary in manifest["partitions"].items():
        assert summary["observation_count"] == 365 * 8 * (
            0.6 if partition == "train" else 0.2
        )
        current = instances.loc[instances["partition"] == partition]
        assert len(current) == 15
        assert set(current["scenario_type"]) == set("ABCDE")
        for instance in current.itertuples(index=False):
            assert summary["start_date"] <= instance.start_timestamp[:10]
            assert instance.recovery_end_timestamp[:10] <= summary["end_date"]
            event_labels = labels.loc[
                labels["scenario_instance_id"] == instance.scenario_instance_id
            ]
            assert set(event_labels["scenario_phase"]) == {"active", "recovery"}
            assert event_labels["ground_truth"].eq("abnormal").all()

    for _, group in instances.groupby("flock_id"):
        intervals = sorted(
            (row.start_timestamp[:10], row.recovery_end_timestamp[:10])
            for row in group.itertuples(index=False)
        )
        for previous, current in zip(intervals, intervals[1:]):
            assert previous[1] < current[0]


def test_feature_artifact_uses_existing_contract_and_excludes_labels(generated_benchmark):
    root, _ = generated_benchmark
    observations = pd.read_csv(root / "raw" / "layer_observations.csv")
    features = pd.read_csv(root / "processed" / "processed_features.csv")
    quality = json.loads(
        (root / "processed" / "feature_quality_report.json").read_text(encoding="utf-8")
    )
    assert tuple(features.columns) == (*METADATA_COLUMNS, *FEATURE_COLUMNS)
    assert len(FEATURE_COLUMNS) == 72
    assert len(features) == len(observations) == 2920
    assert features["record_id"].tolist() == observations["record_id"].tolist()
    for column in METADATA_COLUMNS:
        assert features[column].tolist() == observations[column].tolist()
    assert all(pd.api.types.is_numeric_dtype(features[column]) for column in FEATURE_COLUMNS)
    assert (set(LABEL_COLUMNS) - {"record_id"}).isdisjoint(features.columns)
    assert quality["temporal_engineering_isolated_by_flock"] is True
    assert set(quality["per_flock_reports"]) == set(features["flock_id"])
    assert features["recorded_at"].is_monotonic_increasing
    assert quality["model_feature_columns"] == list(FEATURE_COLUMNS)


def test_validation_manifest_hashes_and_protected_assets(generated_benchmark):
    root, _ = generated_benchmark
    before = _hashes()
    result = validate_expanded_benchmark(root)
    assert result == {
        "status": "valid",
        "observation_count": 2920,
        "farm_count": 4,
        "flock_count": 8,
        "normal_count": result["normal_count"],
        "abnormal_count": result["abnormal_count"],
        "scenario_instances": 45,
        "feature_count": 72,
        "protected_final_holdout_rows": 584,
    }
    assert result["normal_count"] + result["abnormal_count"] == 2920
    assert result["normal_count"] > result["abnormal_count"]
    assert _hashes() == before


def test_generation_refuses_to_overwrite_existing_benchmark(generated_benchmark):
    root, _ = generated_benchmark
    with pytest.raises(FileExistsError, match="already exist"):
        generate_expanded_benchmark(root, load_generation_config())


def test_generation_manifest_marks_synthetic_data_and_artifact_hashes(generated_benchmark):
    root, _ = generated_benchmark
    manifest = json.loads(
        (root / "reports" / "benchmark_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["synthetic"] is True
    assert "not real poultry-farm measurements" in manifest["synthetic_data_disclaimer"]
    assert manifest["farm_count"] == 4
    assert manifest["flock_count"] == 8
    assert manifest["scenario_instance_count"] == 45
    for relative, expected_hash in manifest["file_sha256"].items():
        actual = hashlib.sha256((root / relative).read_bytes()).hexdigest().upper()
        assert actual == expected_hash
