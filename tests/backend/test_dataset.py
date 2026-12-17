import json
from datetime import date

import pytest

from backend.app.services.csv_ingestion import PRIMARY_COLUMNS, validate_csv
from backend.scripts.generate_dataset import (
    DEFAULT_SEED,
    OBSERVATION_COUNT,
    SCENARIOS,
    generate_artifacts,
    generate_dataset,
)


def test_dataset_has_exact_row_and_label_distribution():
    observations, labels = generate_dataset()

    assert len(observations) == OBSERVATION_COUNT == 215
    assert len(labels) == 215
    assert sum(label["ground_truth"] == "normal" for label in labels) == 180
    assert sum(label["ground_truth"] == "abnormal" for label in labels) == 35
    assert {
        scenario["scenario_id"]: sum(
            label["scenario_id"] == scenario["scenario_id"] for label in labels
        )
        for scenario in SCENARIOS
    } == {scenario["scenario_id"]: 7 for scenario in SCENARIOS}


def test_dataset_preserves_primary_schema_and_label_separation():
    observations, labels = generate_dataset()

    assert tuple(observations[0]) == PRIMARY_COLUMNS
    assert all(tuple(record) == PRIMARY_COLUMNS for record in observations)
    assert not {"ground_truth", "scenario_id", "scenario_category", "scenario_window_id"}.intersection(
        observations[0]
    )
    assert all(set(label) == {
        "record_id",
        "ground_truth",
        "scenario_id",
        "scenario_category",
        "scenario_window_id",
    } for label in labels)


def test_dataset_ids_are_unique_and_every_label_maps_to_a_record():
    observations, labels = generate_dataset()
    record_ids = [record["record_id"] for record in observations]

    assert len(record_ids) == len(set(record_ids))
    assert {label["record_id"] for label in labels} == set(record_ids)


def test_dataset_is_chronological_continuous_and_uses_one_placement_date():
    observations, _ = generate_dataset()
    timestamps = [record["recorded_at"] for record in observations]

    assert timestamps == sorted(timestamps)
    for previous, current in zip(timestamps, timestamps[1:]):
        assert (date.fromisoformat(current[:10]) - date.fromisoformat(previous[:10])).days == 1
    assert len({record["placement_date"] for record in observations}) == 1
    assert all(record["recorded_at"][:10] >= record["placement_date"] for record in observations)


def test_scenario_windows_are_separate_and_temporally_distributed():
    _, labels = generate_dataset()
    abnormal_indexes = [index for index, label in enumerate(labels) if label["ground_truth"] == "abnormal"]
    assert len(abnormal_indexes) == 35
    assert [index for index in abnormal_indexes if index + 1 not in abnormal_indexes] == [
        scenario["start_index"] + 6 for scenario in SCENARIOS
    ]
    assert len({label["scenario_window_id"] for label in labels if label["scenario_window_id"]}) == 5


def test_scenario_categories_and_signal_patterns_are_distinct():
    observations, labels = generate_dataset()
    normal_ids = {label["record_id"] for label in labels if label["ground_truth"] == "normal"}
    normal = [row for row in observations if row["record_id"] in normal_ids]
    scenarios = {
        scenario_id: [
            row
            for row, label in zip(observations, labels)
            if label["scenario_id"] == scenario_id
        ]
        for scenario_id in ("A", "B", "C", "D", "E")
    }
    categories = {
        scenario_id: {label["scenario_category"] for label in labels if label["scenario_id"] == scenario_id}
        for scenario_id in scenarios
    }

    def mean(rows, field):
        return sum(float(row[field]) for row in rows) / len(rows)

    def per_bird_mean(rows, field):
        return sum(float(row[field]) / int(row["live_birds"]) for row in rows) / len(rows)

    assert categories == {
        "A": {"environmental_stress"},
        "B": {"water_consumption_anomaly"},
        "C": {"feed_consumption_anomaly"},
        "D": {"egg_production_decline"},
        "E": {"combined_abnormal_pattern"},
    }
    assert mean(scenarios["A"], "indoor_temp_avg_c") > mean(normal, "indoor_temp_avg_c") + 1
    assert mean(scenarios["A"], "indoor_humidity_avg_pct") > mean(normal, "indoor_humidity_avg_pct") + 8
    assert mean(scenarios["A"], "ammonia_ppm") > mean(normal, "ammonia_ppm") + 2
    assert per_bird_mean(scenarios["B"], "water_litres") > per_bird_mean(normal, "water_litres") * 1.15
    assert per_bird_mean(scenarios["C"], "feed_kg") < per_bird_mean(normal, "feed_kg") * 0.9
    assert mean(
        [{"value": int(row["eggs_collected"]) / int(row["live_birds"])} for row in scenarios["D"]],
        "value",
    ) < mean(
        [{"value": int(row["eggs_collected"]) / int(row["live_birds"])} for row in normal],
        "value",
    ) * 0.9
    assert mean(scenarios["E"], "indoor_temp_avg_c") > mean(normal, "indoor_temp_avg_c") + 1
    assert mean(scenarios["E"], "indoor_humidity_avg_pct") > mean(normal, "indoor_humidity_avg_pct") + 8
    assert mean(scenarios["E"], "ammonia_ppm") > mean(normal, "ammonia_ppm") + 2
    assert per_bird_mean(scenarios["E"], "water_litres") > per_bird_mean(normal, "water_litres") * 1.1
    assert per_bird_mean(scenarios["E"], "feed_kg") < per_bird_mean(normal, "feed_kg") * 0.95


def test_generated_dataset_passes_ingestion_validation():
    observations, _ = generate_dataset()
    from backend.scripts.generate_dataset import _serialize_csv

    content = _serialize_csv(PRIMARY_COLUMNS, observations)
    result = validate_csv(content)

    assert result.is_valid
    assert result.total_rows == 215
    assert result.validation_payload()["accepted_rows"] == 215


def test_generation_is_deterministic_for_same_seed():
    first = generate_dataset(DEFAULT_SEED)
    second = generate_dataset(DEFAULT_SEED)

    assert first == second


def test_generated_artifacts_include_manifest_and_future_artifacts_are_pending(tmp_path):
    generate_artifacts(tmp_path)
    manifest_path = tmp_path / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert (tmp_path / "raw" / "layer_observations.csv").is_file()
    assert manifest["seed"] == DEFAULT_SEED
    assert manifest["observation_count"] == 215
    assert manifest["normal_observations"] == 180
    assert manifest["abnormal_observations"] == 35
    assert manifest["artifacts"]["processed/processed_features.csv"] == "pending Phase 03"
    assert manifest["artifacts"]["evaluation/model_evaluation.json"].startswith("pending Phase 04")
    assert manifest["artifacts"]["reference_guidance/"].startswith("pending")
    assert not (tmp_path / "processed" / "processed_features.csv").exists()
    assert not (tmp_path / "evaluation" / "model_evaluation.json").exists()
    assert not (tmp_path / "raw" / "weather_observations.csv").exists()


def test_generation_refuses_to_overwrite_existing_dataset_artifacts(tmp_path):
    generate_artifacts(tmp_path)
    primary = tmp_path / "raw" / "layer_observations.csv"
    original = primary.read_bytes()

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        generate_artifacts(tmp_path)

    assert primary.read_bytes() == original
    assert len(list(tmp_path.rglob("*.csv"))) >= 3


def test_all_generated_artifact_bytes_are_reproducible(tmp_path):
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    generate_artifacts(first_root)
    generate_artifacts(second_root)

    first_artifacts = {
        path.relative_to(first_root): path.read_bytes()
        for path in first_root.rglob("*")
        if path.is_file()
    }
    second_artifacts = {
        path.relative_to(second_root): path.read_bytes()
        for path in second_root.rglob("*")
        if path.is_file()
    }

    assert first_artifacts == second_artifacts
