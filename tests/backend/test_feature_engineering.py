import csv
import hashlib
import io
import json
from pathlib import Path

import pandas as pd
import pytest

from backend.app.services.csv_ingestion import PRIMARY_COLUMNS
from backend.app.services.feature_engineering import (
    FEATURE_COLUMNS,
    FEATURE_CONTRACT,
    METADATA_COLUMNS,
    TEMPORAL_SIGNALS,
    engineer_features,
)
from backend.scripts.generate_dataset import generate_dataset
from backend.scripts.generate_features import generate_feature_artifacts

FARM_CONFIG = {
    "farm_id": "SYN-FARM-001",
    "timezone": "UTC",
}
FLOCK_CONFIG = {
    "farm_id": "SYN-FARM-001",
    "flock_id": "SYN-LAYER-001",
    "placement_date": "2025-01-01",
}


def make_observations(count=215):
    observations, _ = generate_dataset()
    return pd.DataFrame(observations[:count], columns=PRIMARY_COLUMNS)


def write_csv(path: Path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_bytes(output.getvalue().encode("utf-8"))


def test_exact_input_schema_is_required():
    observations = make_observations(2)

    with pytest.raises(ValueError, match="exact ordered primary schema"):
        engineer_features(observations.drop(columns=["wind_speed_kmh"]), FARM_CONFIG, FLOCK_CONFIG)

    with pytest.raises(ValueError, match="exact ordered primary schema"):
        engineer_features(
            observations.loc[:, [*PRIMARY_COLUMNS[1:], PRIMARY_COLUMNS[0]]],
            FARM_CONFIG,
            FLOCK_CONFIG,
        )

    with pytest.raises(ValueError, match="exact ordered primary schema"):
        engineer_features(
            observations.assign(scenario_id="A"),
            FARM_CONFIG,
            FLOCK_CONFIG,
        )


def test_feature_count_and_output_rows_are_preserved():
    features, report = engineer_features(make_observations(), FARM_CONFIG, FLOCK_CONFIG)

    assert len(features) == 215
    assert len(FEATURE_COLUMNS) == 72
    assert tuple(features.columns) == (*METADATA_COLUMNS, *FEATURE_COLUMNS)
    assert report["input_observation_count"] == 215
    assert report["output_observation_count"] == 215
    assert report["generated_feature_count"] == 72
    assert features["record_id"].tolist() == make_observations()["record_id"].tolist()
    assert features["farm_id"].tolist() == make_observations()["farm_id"].tolist()
    assert features["flock_id"].tolist() == make_observations()["flock_id"].tolist()
    assert features["recorded_at"].tolist() == make_observations()["recorded_at"].tolist()
    assert features["placement_date"].tolist() == make_observations()["placement_date"].tolist()
    assert tuple(report["model_feature_columns"]) == FEATURE_COLUMNS
    assert not set(METADATA_COLUMNS).intersection(FEATURE_COLUMNS)
    assert all(
        pd.api.types.is_numeric_dtype(features[column])
        for column in FEATURE_COLUMNS
    )


def test_flock_age_uses_observation_date_and_configured_farm_timezone():
    features, _ = engineer_features(make_observations(2), FARM_CONFIG, FLOCK_CONFIG)

    assert features["flock_age_days"].tolist() == [120, 121]
    assert FEATURE_CONTRACT["flock_age_days"]["formula"] == (
        "Date(recorded_at in configured farm timezone) - placement_date"
    )


def test_population_normalized_features_and_egg_quality_ratios():
    observations = make_observations(1)
    features, _ = engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)
    row = observations.iloc[0]
    result = features.iloc[0]

    assert result["water_litres_per_live_bird"] == pytest.approx(
        float(row["water_litres"]) / int(row["live_birds"])
    )
    assert result["feed_kg_per_live_bird"] == pytest.approx(
        float(row["feed_kg"]) / int(row["live_birds"])
    )
    assert result["eggs_per_live_bird"] == pytest.approx(
        int(row["eggs_collected"]) / int(row["live_birds"])
    )
    assert result["broken_egg_ratio"] == pytest.approx(
        int(row["broken_eggs"]) / int(row["eggs_collected"])
    )
    assert result["dirty_egg_ratio"] == pytest.approx(
        int(row["dirty_eggs"]) / int(row["eggs_collected"])
    )
    assert not any("mortality_rate" in column for column in features.columns)


def test_environmental_ranges_are_maximum_minus_average():
    features, _ = engineer_features(make_observations(1), FARM_CONFIG, FLOCK_CONFIG)
    source = make_observations(1).iloc[0]
    output = features.iloc[0]

    assert output["indoor_temperature_range_c"] == pytest.approx(
        float(source["indoor_temp_max_c"]) - float(source["indoor_temp_avg_c"])
    )
    assert output["indoor_humidity_range_pct"] == pytest.approx(
        float(source["indoor_humidity_max_pct"]) - float(source["indoor_humidity_avg_pct"])
    )


def test_lag_and_one_observation_change_use_only_previous_value():
    observations = make_observations(10)
    features, _ = engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)
    signal = "live_birds"

    assert pd.isna(features.loc[0, f"{signal}_lag_1"])
    assert pd.isna(features.loc[0, f"{signal}_change_1"])
    assert features.loc[1, f"{signal}_lag_1"] == int(observations.loc[0, signal])
    assert features.loc[1, f"{signal}_change_1"] == (
        int(observations.loc[1, signal]) - int(observations.loc[0, signal])
    )


def test_rolling_mean_and_sample_standard_deviation_match_previous_windows():
    observations = make_observations(10)
    features, _ = engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)
    values = observations["live_birds"].astype(int)

    assert pd.isna(features.loc[2, "live_birds_rolling_mean_3"])
    assert features.loc[3, "live_birds_rolling_mean_3"] == pytest.approx(
        values.iloc[0:3].mean()
    )
    assert pd.isna(features.loc[6, "live_birds_rolling_mean_7"])
    assert features.loc[7, "live_birds_rolling_mean_7"] == pytest.approx(
        values.iloc[0:7].mean()
    )
    assert features.loc[7, "live_birds_rolling_std_7"] == pytest.approx(
        values.iloc[0:7].std(ddof=1)
    )


def test_historical_windows_exclude_the_current_observation():
    original = make_observations(9)
    changed = original.copy(deep=True)
    changed.loc[7, "ammonia_ppm"] = "999"

    original_features, _ = engineer_features(original, FARM_CONFIG, FLOCK_CONFIG)
    changed_features, _ = engineer_features(changed, FARM_CONFIG, FLOCK_CONFIG)

    for name in (
        "ammonia_ppm_rolling_mean_3",
        "ammonia_ppm_rolling_mean_7",
        "ammonia_ppm_rolling_std_7",
    ):
        assert original_features.loc[7, name] == pytest.approx(changed_features.loc[7, name])
    assert original_features.loc[7, "ammonia_ppm_change_1"] != changed_features.loc[
        7, "ammonia_ppm_change_1"
    ]


def test_out_of_order_timestamps_are_rejected_without_sorting():
    observations = make_observations(3)
    observations.iloc[[0, 1]] = observations.iloc[[1, 0]].to_numpy()

    with pytest.raises(ValueError, match="not strictly increasing"):
        engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)


def test_duplicate_record_ids_and_duplicate_timestamps_are_rejected():
    duplicate_id = make_observations(2)
    duplicate_id.loc[1, "record_id"] = duplicate_id.loc[0, "record_id"]
    with pytest.raises(ValueError, match="failed validation"):
        engineer_features(duplicate_id, FARM_CONFIG, FLOCK_CONFIG)

    duplicate_timestamp = make_observations(2)
    duplicate_timestamp.loc[1, "recorded_at"] = duplicate_timestamp.loc[0, "recorded_at"]
    with pytest.raises(ValueError, match="duplicate timestamps"):
        engineer_features(duplicate_timestamp, FARM_CONFIG, FLOCK_CONFIG)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("water_litres", ""),
        ("feed_kg", "not-a-number"),
        ("recorded_at", "not-a-timestamp"),
        ("placement_date", "2025-02-30"),
    ],
)
def test_missing_or_invalid_source_values_are_rejected(field, value):
    observations = make_observations(2)
    observations.loc[1, field] = value

    with pytest.raises(ValueError, match="failed validation"):
        engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)


def test_zero_denominators_produce_missing_values_and_are_reported():
    observations = make_observations(2)
    observations.loc[0, ["live_birds", "mortality_count", "sick_bird_count"]] = [
        "0",
        "0",
        "0",
    ]
    observations.loc[1, ["eggs_collected", "broken_eggs", "dirty_eggs"]] = [
        "0",
        "0",
        "0",
    ]
    features, report = engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)

    assert pd.isna(features.loc[0, "water_litres_per_live_bird"])
    assert pd.isna(features.loc[0, "feed_kg_per_live_bird"])
    assert pd.isna(features.loc[0, "eggs_per_live_bird"])
    assert pd.isna(features.loc[1, "broken_egg_ratio"])
    assert pd.isna(features.loc[1, "dirty_egg_ratio"])
    assert report["zero_denominator_conditions"]["live_birds"]["record_ids"] == [
        observations.loc[0, "record_id"]
    ]
    assert report["zero_denominator_conditions"]["eggs_collected"]["record_ids"] == [
        observations.loc[1, "record_id"]
    ]


def test_temporal_warm_up_and_feature_quality_report_are_explicit():
    features, report = engineer_features(make_observations(10), FARM_CONFIG, FLOCK_CONFIG)

    assert report["warm_up_rows"] == {
        "lag_1": 1,
        "change_1": 1,
        "rolling_mean_3": 3,
        "rolling_mean_7": 7,
        "rolling_std_7": 7,
    }
    for signal in TEMPORAL_SIGNALS:
        assert report["missing_values_per_feature"][f"{signal}_lag_1"] == 1
        assert report["missing_values_per_feature"][f"{signal}_rolling_mean_3"] == 3
        assert report["missing_values_per_feature"][f"{signal}_rolling_mean_7"] == 7
        assert report["missing_values_per_feature"][f"{signal}_rolling_std_7"] == 7
    assert report["invalid_source_records"] == {"count": 0, "record_ids": []}
    assert report["chronological_validation"]["strictly_increasing"] is True
    assert report["chronological_validation"]["sort_applied"] is False
    assert report["output_observation_count"] == len(features)


def test_feature_matrix_has_no_identifiers_or_scenario_label_leakage():
    features, _ = engineer_features(make_observations(), FARM_CONFIG, FLOCK_CONFIG)
    label_columns = {
        "scenario_id",
        "scenario_name",
        "anomaly_label",
        "anomaly_type",
        "expected_scenario",
        "ground_truth",
        "scenario_category",
        "scenario_window_id",
    }

    assert tuple(features.columns[: len(METADATA_COLUMNS)]) == METADATA_COLUMNS
    assert not set(features.columns).intersection(label_columns)
    assert not set(FEATURE_COLUMNS).intersection(set(METADATA_COLUMNS) | label_columns)
    assert all(
        pd.api.types.is_numeric_dtype(features[column]) for column in FEATURE_COLUMNS
    )


def test_repeated_execution_is_deterministic_and_does_not_mutate_source():
    observations = make_observations()
    original = observations.copy(deep=True)
    first_features, first_report = engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)
    second_features, second_report = engineer_features(observations, FARM_CONFIG, FLOCK_CONFIG)

    pd.testing.assert_frame_equal(first_features, second_features)
    assert first_report == second_report
    pd.testing.assert_frame_equal(observations, original)


def test_configuration_identity_and_placement_must_match_source():
    observations = make_observations(2)

    with pytest.raises(ValueError, match="farm identity"):
        engineer_features(observations, {**FARM_CONFIG, "farm_id": "OTHER"}, FLOCK_CONFIG)

    with pytest.raises(ValueError, match="flock identity"):
        engineer_features(observations, FARM_CONFIG, {**FLOCK_CONFIG, "flock_id": "OTHER"})

    with pytest.raises(ValueError, match="placement_date"):
        engineer_features(
            observations,
            FARM_CONFIG,
            {**FLOCK_CONFIG, "placement_date": "2025-01-02"},
        )


def test_feature_pipeline_writes_repeatable_artifacts_without_touching_raw_input(tmp_path):
    observations, _ = generate_dataset()
    raw_path = tmp_path / "raw" / "layer_observations.csv"
    farm_path = tmp_path / "configs" / "farm_config.json"
    flock_path = tmp_path / "configs" / "flock_config.json"
    write_csv(raw_path, PRIMARY_COLUMNS, observations)
    farm_path.parent.mkdir(parents=True, exist_ok=True)
    farm_path.write_text(json.dumps(FARM_CONFIG), encoding="utf-8")
    flock_path.write_text(json.dumps(FLOCK_CONFIG), encoding="utf-8")
    raw_hash_before = hashlib.sha256(raw_path.read_bytes()).hexdigest()

    artifacts = generate_feature_artifacts(tmp_path)
    first_csv = artifacts["features"].read_bytes()
    first_report = artifacts["quality_report"].read_bytes()
    second_artifacts = generate_feature_artifacts(tmp_path)

    assert raw_hash_before == hashlib.sha256(raw_path.read_bytes()).hexdigest()
    assert second_artifacts["features"].read_bytes() == first_csv
    assert second_artifacts["quality_report"].read_bytes() == first_report
    result = pd.read_csv(artifacts["features"])
    report = json.loads(artifacts["quality_report"].read_text(encoding="utf-8"))
    assert len(result) == 215
    assert tuple(result.columns) == (*METADATA_COLUMNS, *FEATURE_COLUMNS)
    assert result.loc[:, METADATA_COLUMNS].astype(str).to_dict("records") == [
        {column: str(row[column]) for column in METADATA_COLUMNS}
        for row in observations
    ]
    assert report["generated_feature_count"] == 72
    assert tuple(report["model_feature_columns"]) == FEATURE_COLUMNS
    assert not set(METADATA_COLUMNS).intersection(report["model_feature_columns"])
    assert all(
        pd.api.types.is_numeric_dtype(result[column]) for column in FEATURE_COLUMNS
    )
    assert not set(result.columns).intersection(
        {"scenario_id", "ground_truth", "scenario_category", "mortality_rate"}
    )
