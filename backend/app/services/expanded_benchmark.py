from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.app.services.csv_ingestion import PRIMARY_COLUMNS, validate_csv
from backend.app.services.feature_engineering import (
    FEATURE_COLUMNS,
    METADATA_COLUMNS,
    engineer_features,
)

BENCHMARK_ROOT = Path(__file__).resolve().parents[3] / "data" / "benchmarks" / "expanded_v1"
OBSERVATION_NAME = "layer_observations.csv"
LABEL_COLUMNS = (
    "record_id",
    "ground_truth",
    "scenario_type",
    "scenario_instance_id",
    "scenario_phase",
)
INSTANCE_COLUMNS = (
    "scenario_instance_id",
    "farm_id",
    "flock_id",
    "scenario_type",
    "start_timestamp",
    "active_end_timestamp",
    "recovery_end_timestamp",
    "severity",
    "progression_pattern",
    "recovery_behavior",
    "scenario_variant",
    "partition",
)
SPLIT_NAMES = ("train", "validation", "holdout")
SEVERITIES = ("mild", "moderate", "severe")
PROGRESSION_PATTERNS = (
    "step",
    "gradual_ramp",
    "oscillating",
    "delayed_onset",
)
RECOVERY_BEHAVIORS = ("rapid", "gradual", "partial", "persistent")
MAX_EVENT_RECOVERY_GAP = 7

FARM_PROFILES = (
    {"farm_id": "EXP1-FARM-01", "display_name": "Synthetic North Farm", "temperature_shift": -1.5, "humidity_shift": 4.0},
    {"farm_id": "EXP1-FARM-02", "display_name": "Synthetic Coastal Farm", "temperature_shift": 1.0, "humidity_shift": 8.0},
    {"farm_id": "EXP1-FARM-03", "display_name": "Synthetic Inland Farm", "temperature_shift": 2.0, "humidity_shift": -5.0},
    {"farm_id": "EXP1-FARM-04", "display_name": "Synthetic Valley Farm", "temperature_shift": 0.0, "humidity_shift": 1.5},
)


def load_generation_config(path: Path = BENCHMARK_ROOT / "configs" / "generation_config.json") -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    _validate_generation_config(config)
    return config


def generate_expanded_benchmark(
    output_root: Path = BENCHMARK_ROOT,
    config: dict[str, Any] | None = None,
    *,
    overwrite: bool = False,
) -> dict[str, Path]:
    config = config or load_generation_config()
    _validate_generation_config(config)
    output_root = output_root.expanduser().resolve()
    generation_config_path = output_root / "configs" / "generation_config.json"
    if output_root.exists() and not overwrite:
        existing = [
            path
            for path in output_root.rglob("*")
            if path.is_file() and path != generation_config_path
        ]
        if existing:
            raise FileExistsError(
                "Expanded benchmark outputs already exist; pass overwrite=True "
                "only when intentionally regenerating this benchmark"
            )

    split_bounds = _partition_bounds(config)
    farms, flocks = _build_configurations(config)
    instances = _schedule_instances(config, flocks, split_bounds)
    observations: list[dict[str, Any]] = []
    labels: list[dict[str, str]] = []
    for flock_position, flock in enumerate(flocks):
        farm = next(item for item in farms if item["farm_id"] == flock["farm_id"])
        timeline, timeline_labels = _generate_timeline(
            config,
            farm,
            flock,
            flock_position,
            instances,
        )
        observations.extend(timeline)
        labels.extend(timeline_labels)

    observations_frame = pd.DataFrame(observations, columns=PRIMARY_COLUMNS)
    labels_frame = pd.DataFrame(labels, columns=LABEL_COLUMNS)
    observations_frame = observations_frame.sort_values(
        ["recorded_at", "farm_id", "flock_id"],
        kind="mergesort",
        ignore_index=True,
    )
    labels_frame = labels_frame.set_index("record_id").loc[
        observations_frame["record_id"]
    ].reset_index()
    instances_frame = pd.DataFrame(instances, columns=INSTANCE_COLUMNS).sort_values(
        ["start_timestamp", "farm_id", "flock_id", "scenario_instance_id"],
        kind="mergesort",
        ignore_index=True,
    )

    processed_features, quality_by_flock = _engineer_all_flocks(
        observations_frame,
        farms,
        flocks,
    )
    quality_report = _feature_quality_report(quality_by_flock, processed_features)
    split_manifest = _build_split_manifest(
        config,
        observations_frame,
        labels_frame,
        instances_frame,
        split_bounds,
    )
    quality_report = {
        **quality_report,
        "split_strategy": split_manifest["strategy"],
        "split_manifest": split_manifest,
    }

    _validate_dataset(
        config,
        observations_frame,
        labels_frame,
        instances_frame,
        farms,
        flocks,
        split_manifest,
        processed_features,
        quality_by_flock,
    )
    _write_benchmark(
        output_root,
        config,
        farms,
        flocks,
        observations_frame,
        labels_frame,
        instances_frame,
        split_manifest,
        processed_features,
        quality_report,
    )
    return {
        "observations": output_root / "raw" / OBSERVATION_NAME,
        "labels": output_root / "labels" / "scenario_labels.csv",
        "instances": output_root / "labels" / "scenario_instances.csv",
        "split_manifest": output_root / "splits" / "split_manifest.json",
        "features": output_root / "processed" / "processed_features.csv",
        "feature_quality_report": output_root / "processed" / "feature_quality_report.json",
        "quality_report": output_root / "reports" / "benchmark_quality_report.json",
        "manifest": output_root / "reports" / "benchmark_manifest.json",
    }


def validate_expanded_benchmark(root: Path = BENCHMARK_ROOT) -> dict[str, Any]:
    root = root.expanduser().resolve()
    config = load_generation_config(root / "configs" / "generation_config.json")
    observations = pd.read_csv(
        root / "raw" / OBSERVATION_NAME,
        dtype=str,
        keep_default_na=False,
    )
    labels = pd.read_csv(
        root / "labels" / "scenario_labels.csv",
        dtype=str,
        keep_default_na=False,
    )
    instances = pd.read_csv(
        root / "labels" / "scenario_instances.csv",
        dtype=str,
        keep_default_na=False,
    )
    farms = json.loads((root / "configs" / "farms.json").read_text(encoding="utf-8"))
    flocks = json.loads((root / "configs" / "flocks.json").read_text(encoding="utf-8"))
    split_manifest = json.loads(
        (root / "splits" / "split_manifest.json").read_text(encoding="utf-8")
    )
    features = pd.read_csv(
        root / "processed" / "processed_features.csv",
        dtype={column: str for column in METADATA_COLUMNS},
        keep_default_na=False,
    )
    expected_features, group_quality = _engineer_all_flocks(
        observations,
        farms,
        flocks,
    )
    _validate_dataset(
        config,
        observations,
        labels,
        instances,
        farms,
        flocks,
        split_manifest,
        features,
        group_quality,
    )
    _assert_feature_values_match(features, expected_features)
    manifest_path = root / "reports" / "benchmark_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for relative_path, expected_hash in manifest["file_sha256"].items():
        path = root / relative_path
        if not path.is_file() or _sha256(path) != expected_hash:
            raise ValueError(f"Benchmark artifact hash mismatch: {relative_path}")
    return {
        "status": "valid",
        "observation_count": len(observations),
        "farm_count": len(farms),
        "flock_count": len(flocks),
        "normal_count": int(labels["ground_truth"].eq("normal").sum()),
        "abnormal_count": int(labels["ground_truth"].eq("abnormal").sum()),
        "scenario_instances": len(instances),
        "feature_count": len(FEATURE_COLUMNS),
        "protected_final_holdout_rows": split_manifest["partitions"]["holdout"][
            "observation_count"
        ],
    }


def _validate_generation_config(config: dict[str, Any]) -> None:
    required = {
        "benchmark_version",
        "generator_version",
        "schema_version",
        "feature_contract_version",
        "random_seed",
        "farm_count",
        "flocks_per_farm",
        "observation_frequency",
        "start_date",
        "duration_days",
        "partition_fractions",
        "scenario_instances_per_type_per_partition",
        "scenario_types",
        "synthetic_data_disclaimer",
    }
    missing = required - set(config)
    if missing:
        raise ValueError(f"Generation configuration is missing: {sorted(missing)}")
    if config["farm_count"] != len(FARM_PROFILES):
        raise ValueError("This generator requires exactly four configured synthetic farm profiles")
    if config["observation_frequency"] != "daily":
        raise ValueError("Expanded benchmark generator supports daily observations only")
    if config["duration_days"] != 365:
        raise ValueError("Expanded benchmark generator requires a 365-day configuration")
    fractions = config["partition_fractions"]
    if set(fractions) != set(SPLIT_NAMES) or not math.isclose(sum(fractions.values()), 1.0):
        raise ValueError("Partition fractions must define train, validation, holdout and sum to 1")
    if config["scenario_types"] != ["A", "B", "C", "D", "E"]:
        raise ValueError("Generation configuration must define scenario types A through E in order")
    if config["scenario_instances_per_type_per_partition"] < 2:
        raise ValueError("At least two independent instances per scenario/partition are required")
    date.fromisoformat(config["start_date"])


def _partition_bounds(config: dict[str, Any]) -> dict[str, tuple[int, int]]:
    count = int(config["duration_days"])
    train_end = math.floor(count * config["partition_fractions"]["train"])
    validation_end = math.floor(
        count
        * (
            config["partition_fractions"]["train"]
            + config["partition_fractions"]["validation"]
        )
    )
    return {
        "train": (0, train_end),
        "validation": (train_end, validation_end),
        "holdout": (validation_end, count),
    }


def _build_configurations(config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    farms = [
        {
            **profile,
            "synthetic": True,
            "timezone": "UTC",
            "notes": config["synthetic_data_disclaimer"],
        }
        for profile in FARM_PROFILES
    ]
    flocks: list[dict[str, Any]] = []
    for farm_index, farm in enumerate(farms):
        for flock_index in range(int(config["flocks_per_farm"])):
            serial = farm_index * int(config["flocks_per_farm"]) + flock_index + 1
            flocks.append(
                {
                    "farm_id": farm["farm_id"],
                    "flock_id": f"EXP1-FLOCK-{serial:02d}",
                    "flock_type": "layer",
                    "placement_date": (
                        date.fromisoformat(config["start_date"]) - timedelta(days=180 + 37 * serial)
                    ).isoformat(),
                    "synthetic": True,
                    "flock_position": serial - 1,
                    "synthetic_generation": {
                        "initial_population_for_generation_only": 7200 + 350 * serial,
                        "notes": "Generator parameter only; not a new observation field or mortality denominator.",
                    },
                }
            )
    return farms, flocks


def _schedule_instances(
    config: dict[str, Any],
    flocks: list[dict[str, Any]],
    split_bounds: dict[str, tuple[int, int]],
) -> list[dict[str, Any]]:
    seed = int(config["random_seed"])
    rng = np.random.default_rng(seed + 11)
    instances: list[dict[str, Any]] = []
    serial = 1
    for partition in SPLIT_NAMES:
        partition_start, partition_end = split_bounds[partition]
        requested = len(config["scenario_types"]) * int(
            config["scenario_instances_per_type_per_partition"]
        )
        slots = [
            (flock, offset)
            for flock in flocks
            for offset in (12, 44)
        ]
        if requested > len(slots):
            raise ValueError(
                f"Partition {partition} requests {requested} scenario instances, "
                f"but only {len(slots)} non-overlapping flock slots are available"
            )
        rng.shuffle(slots)
        assigned_slots = iter(slots[:requested])
        for scenario_type in config["scenario_types"]:
            for _ in range(int(config["scenario_instances_per_type_per_partition"])):
                duration = int(rng.integers(5, 10))
                recovery = int(rng.integers(8, 12))
                flock, offset = next(assigned_slots)
                start = partition_start + offset
                active_end = start + duration - 1
                recovery_end = active_end + recovery
                if recovery_end + MAX_EVENT_RECOVERY_GAP >= partition_end:
                    raise ValueError(
                        f"Scheduled {scenario_type} event crosses the {partition} boundary"
                    )
                severity = SEVERITIES[int(rng.integers(0, len(SEVERITIES)))]
                progression = PROGRESSION_PATTERNS[int(rng.integers(0, len(PROGRESSION_PATTERNS)))]
                recovery_behavior = RECOVERY_BEHAVIORS[int(rng.integers(0, len(RECOVERY_BEHAVIORS)))]
                scenario_variant = _scenario_variant(scenario_type, rng)
                flock_position = int(flock["flock_position"])
                origin = date.fromisoformat(config["start_date"])
                instances.append(
                    {
                        "scenario_instance_id": f"EXP1-EVENT-{serial:04d}",
                        "farm_id": flock["farm_id"],
                        "flock_id": flock["flock_id"],
                        "scenario_type": scenario_type,
                        "start_index": start,
                        "active_end_index": active_end,
                        "recovery_end_index": recovery_end,
                        "severity": severity,
                        "progression_pattern": progression,
                        "recovery_behavior": recovery_behavior,
                        "scenario_variant": scenario_variant,
                        "partition": partition,
                        "start_timestamp": _recorded_at(
                            origin + timedelta(days=start),
                            flock_position,
                        ),
                        "active_end_timestamp": _recorded_at(
                            origin + timedelta(days=active_end),
                            flock_position,
                        ),
                        "recovery_end_timestamp": _recorded_at(
                            origin + timedelta(days=recovery_end),
                            flock_position,
                        ),
                        "event_seed": seed + serial * 7919,
                    }
                )
                serial += 1
    return instances


def _generate_timeline(
    config: dict[str, Any],
    farm: dict[str, Any],
    flock: dict[str, Any],
    flock_position: int,
    all_instances: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    seed = int(config["random_seed"])
    rng = np.random.default_rng(seed + 101 * (flock_position + 1))
    start_date = date.fromisoformat(config["start_date"])
    dates = [start_date + timedelta(days=index) for index in range(config["duration_days"])]
    local_instances = [
        item for item in all_instances if item["flock_id"] == flock["flock_id"]
    ]
    initial_population = int(
        flock["synthetic_generation"]["initial_population_for_generation_only"]
    )
    live_birds = initial_population
    seasonal_phase = (flock_position * 0.41) + (farm["temperature_shift"] * 0.03)
    weather_noise = np.zeros(config["duration_days"], dtype=float)
    for index in range(1, len(weather_noise)):
        weather_noise[index] = 0.82 * weather_noise[index - 1] + rng.normal(0, 1.8)
    humidity_noise = np.zeros(config["duration_days"], dtype=float)
    for index in range(1, len(humidity_noise)):
        humidity_noise[index] = 0.72 * humidity_noise[index - 1] + rng.normal(0, 4.0)

    by_day: dict[int, tuple[dict[str, Any], str]] = {}
    for instance in local_instances:
        for index in range(instance["start_index"], instance["recovery_end_index"] + 1):
            phase = "active" if index <= instance["active_end_index"] else "recovery"
            if index in by_day:
                raise ValueError(f"Scenario overlap in flock timeline at day index {index}")
            by_day[index] = (instance, phase)

    observations: list[dict[str, Any]] = []
    labels: list[dict[str, str]] = []
    daily_offset_minutes = flock_position * 7
    for index, observed_date in enumerate(dates):
        season = math.sin(2 * math.pi * (index - 35) / 365 + seasonal_phase)
        outdoor_temp = (
            19.0
            + 8.0 * season
            + farm["temperature_shift"]
            + weather_noise[index]
            + rng.normal(0, 1.1)
        )
        outdoor_humidity = float(
            np.clip(
                68.0 - 12.0 * season + farm["humidity_shift"] + humidity_noise[index],
                28,
                98,
            )
        )
        storm = max(0.0, (outdoor_humidity - 72.0) / 28.0)
        rainfall = float(max(0.0, rng.gamma(1.2, 1.8) - 1.9 + storm * rng.uniform(0, 7)))
        wind = float(np.clip(7.0 + 3.5 * storm + rng.normal(0, 2.2), 0.2, 42))
        indoor_temp = 25.0 + 0.24 * (outdoor_temp - 22.0) + rng.normal(0, 0.55)
        indoor_humidity = float(
            np.clip(54.0 + 0.20 * (outdoor_humidity - 65.0) + rng.normal(0, 2.7), 30, 82)
        )
        ammonia = max(1.0, 5.2 + 0.09 * (indoor_humidity - 55) + rng.normal(0, 1.0))
        age_days = (observed_date - date.fromisoformat(flock["placement_date"])).days
        age_effect = float(np.clip(0.96 - max(age_days - 280, 0) * 0.00012, 0.88, 0.98))
        temperature_water = max(0.8, 1 + (indoor_temp - 25.0) * 0.012)
        feed_per_bird = max(0.07, 0.112 * (1.0 + 0.025 * math.sin(age_days / 85)) + rng.normal(0, 0.003))
        water_per_bird = max(0.12, 0.235 * temperature_water + rng.normal(0, 0.008))
        eggs_per_bird = float(np.clip(age_effect + rng.normal(0, 0.025), 0.78, 0.97))
        activity = float(np.clip(0.78 - max(indoor_temp - 28, 0) * 0.012 + rng.normal(0, 0.035), 0.55, 0.98))
        active_event = by_day.get(index)
        label = {
            "record_id": f"EXP1-OBS-{flock_position + 1:02d}-{index + 1:04d}",
            "ground_truth": "normal",
            "scenario_type": "",
            "scenario_instance_id": "",
            "scenario_phase": "normal",
        }
        if active_event:
            instance, phase = active_event
            effect = _event_strength(instance, index, phase)
            (
                indoor_temp,
                indoor_humidity,
                ammonia,
                activity,
                water_per_bird,
                feed_per_bird,
                eggs_per_bird,
            ) = _apply_scenario(
                instance["scenario_type"],
                effect,
                instance["scenario_variant"],
                indoor_temp=indoor_temp,
                indoor_humidity=indoor_humidity,
                ammonia=ammonia,
                activity=activity,
                water_per_bird=water_per_bird,
                feed_per_bird=feed_per_bird,
                eggs_per_bird=eggs_per_bird,
            )
            label = {
                "record_id": f"EXP1-OBS-{flock_position + 1:02d}-{index + 1:04d}",
                "ground_truth": "abnormal",
                "scenario_type": str(instance["scenario_type"]),
                "scenario_instance_id": str(instance["scenario_instance_id"]),
                "scenario_phase": phase,
            }

        mortality = int(rng.poisson(0.28))
        live_birds = max(1, live_birds - mortality)
        sick_birds = min(live_birds, int(rng.poisson(4.5)))
        water = max(0.0, water_per_bird * live_birds)
        feed = max(0.0, feed_per_bird * live_birds)
        eggs = min(live_birds, max(0, int(round(eggs_per_bird * live_birds))))
        broken = min(eggs, int(rng.binomial(eggs, 0.006)))
        dirty = min(eggs, int(rng.binomial(eggs, 0.018)))
        indoor_temp = float(indoor_temp)
        indoor_humidity = float(indoor_humidity)
        indoor_max = indoor_temp + float(rng.uniform(1.6, 3.8))
        indoor_humidity_max = min(100.0, indoor_humidity + float(rng.uniform(6, 15)))
        recorded_at = datetime.combine(
            observed_date,
            time(9, 0),
            tzinfo=timezone.utc,
        ) + timedelta(minutes=daily_offset_minutes)
        observations.append(
            {
                "record_id": label["record_id"],
                "farm_id": farm["farm_id"],
                "flock_id": flock["flock_id"],
                "recorded_at": recorded_at.isoformat(),
                "placement_date": flock["placement_date"],
                "live_birds": live_birds,
                "mortality_count": mortality,
                "sick_bird_count": sick_birds,
                "activity_level": round(float(np.clip(activity, 0, 1)), 4),
                "indoor_temp_avg_c": round(indoor_temp, 3),
                "indoor_temp_max_c": round(indoor_max, 3),
                "indoor_humidity_avg_pct": round(indoor_humidity, 3),
                "indoor_humidity_max_pct": round(indoor_humidity_max, 3),
                "ammonia_ppm": round(float(max(0, ammonia)), 3),
                "water_litres": round(water, 3),
                "feed_kg": round(feed, 3),
                "eggs_collected": eggs,
                "average_egg_weight_g": round(float(np.clip(58 + rng.normal(0, 2.1), 50, 66)), 2),
                "broken_eggs": broken,
                "dirty_eggs": dirty,
                "outdoor_temp_c": round(float(outdoor_temp), 3),
                "outdoor_humidity_pct": round(outdoor_humidity, 3),
                "rainfall_mm": round(rainfall, 3),
                "wind_speed_kmh": round(wind, 3),
            }
        )
        labels.append(label)
    return observations, labels


def _event_strength(instance: dict[str, Any], index: int, phase: str) -> float:
    start = instance["start_index"]
    end = instance["active_end_index"]
    duration = end - start + 1
    position = (index - start) / max(1, duration - 1)
    pattern = instance["progression_pattern"]
    if pattern == "step":
        strength = 1.0
    elif pattern == "gradual_ramp":
        strength = 0.2 + 0.8 * position
    elif pattern == "oscillating":
        strength = 0.55 + 0.4 * math.sin(position * math.pi * 3)
    else:
        strength = 0.25 if position < 0.35 else 1.0
    severity_scale = {"mild": 0.75, "moderate": 1.0, "severe": 1.3}[
        instance["severity"]
    ]
    strength *= severity_scale
    if phase == "recovery":
        recovery_days = instance["recovery_end_index"] - end
        elapsed = index - end
        behavior = instance["recovery_behavior"]
        if behavior == "rapid":
            recovery_factor = max(0.0, 1.0 - 1.6 * elapsed / max(1, recovery_days))
        elif behavior == "gradual":
            recovery_factor = max(0.0, 1.0 - elapsed / max(1, recovery_days + 1))
        elif behavior == "partial":
            recovery_factor = max(0.35, 1.0 - 0.65 * elapsed / max(1, recovery_days + 1))
        else:
            recovery_factor = 1.0
        strength *= recovery_factor
    return max(0.0, strength)


def _apply_scenario(
    scenario_type: str,
    strength: float,
    scenario_variant: str,
    *,
    indoor_temp: float,
    indoor_humidity: float,
    ammonia: float,
    activity: float,
    water_per_bird: float,
    feed_per_bird: float,
    eggs_per_bird: float,
) -> tuple[float, float, float, float, float, float, float]:
    scale = strength
    if scenario_type == "A":
        if scenario_variant == "heat_activity":
            temp_delta, humidity_delta, ammonia_delta, activity_delta = 4.0, 3.0, 2.0, 0.30
        elif scenario_variant == "humidity_ammonia":
            temp_delta, humidity_delta, ammonia_delta, activity_delta = 0.8, 17.0, 7.5, 0.12
        elif scenario_variant == "gradual_stress":
            temp_delta, humidity_delta, ammonia_delta, activity_delta = 2.4, 9.0, 4.2, 0.20
        else:
            temp_delta, humidity_delta, ammonia_delta, activity_delta = 3.2, 12.0, 5.8, 0.24
        return (
            indoor_temp + temp_delta * scale,
            float(np.clip(indoor_humidity + humidity_delta * scale, 25, 96)),
            ammonia + ammonia_delta * scale,
            activity - activity_delta * scale,
            water_per_bird,
            feed_per_bird,
            eggs_per_bird,
        )
    if scenario_type == "B":
        factor = {
            "reduced_step": 0.58,
            "gradual_reduction": 0.72,
            "increased_step": 1.42,
            "oscillating": 1.62,
        }[scenario_variant]
        return indoor_temp, indoor_humidity, ammonia, activity, water_per_bird * (1 + (factor - 1) * scale), feed_per_bird, eggs_per_bird
    if scenario_type == "C":
        factor = {
            "reduced_step": 0.60,
            "gradual_reduction": 0.74,
            "increased_step": 1.32,
            "oscillating": 1.47,
        }[scenario_variant]
        return indoor_temp, indoor_humidity, ammonia, activity, water_per_bird, feed_per_bird * (1 + (factor - 1) * scale), eggs_per_bird
    if scenario_type == "D":
        decline = {
            "moderate_decline": 0.32,
            "deep_decline": 0.52,
            "persistent_decline": 0.42,
            "gradual_decline": 0.38,
        }[scenario_variant]
        return indoor_temp, indoor_humidity, ammonia, activity, water_per_bird, feed_per_bird, eggs_per_bird * (1 - decline * scale)
    if scenario_type == "E":
        if scenario_variant == "environment_plus_activity":
            return indoor_temp + 2.3 * scale, indoor_humidity + 7 * scale, ammonia + 3 * scale, activity - 0.15 * scale, water_per_bird, feed_per_bird, eggs_per_bird
        if scenario_variant == "water_plus_feed":
            return indoor_temp, indoor_humidity, ammonia, activity, water_per_bird * (1 - 0.35 * scale), feed_per_bird * (1 - 0.28 * scale), eggs_per_bird
        if scenario_variant == "egg_plus_water":
            return indoor_temp, indoor_humidity, ammonia, activity, water_per_bird, feed_per_bird, eggs_per_bird * (1 - 0.32 * scale)
        return indoor_temp + 1.8 * scale, indoor_humidity, ammonia + 2.5 * scale, activity, water_per_bird, feed_per_bird * (1 + 0.28 * scale), eggs_per_bird
    raise ValueError(f"Unsupported synthetic scenario type: {scenario_type}")


def _scenario_variant(scenario_type: str, rng: np.random.Generator) -> str:
    variants = {
        "A": (
            "heat_humidity_ammonia",
            "heat_activity",
            "humidity_ammonia",
            "gradual_stress",
        ),
        "B": ("reduced_step", "gradual_reduction", "increased_step", "oscillating"),
        "C": ("reduced_step", "gradual_reduction", "increased_step", "oscillating"),
        "D": (
            "moderate_decline",
            "deep_decline",
            "persistent_decline",
            "gradual_decline",
        ),
        "E": (
            "environment_plus_activity",
            "water_plus_feed",
            "egg_plus_water",
            "environment_plus_feed",
        ),
    }
    return str(rng.choice(variants[scenario_type]))


def _recorded_at(observed_date: date, flock_position: int) -> str:
    return (
        datetime.combine(observed_date, time(9, 0), tzinfo=timezone.utc)
        + timedelta(minutes=flock_position * 7)
    ).isoformat()


def _feature_quality_report(
    quality_by_flock: dict[str, dict[str, Any]],
    features: pd.DataFrame,
) -> dict[str, Any]:
    missing = features.loc[:, FEATURE_COLUMNS].isna().sum()
    return {
        "synthetic": True,
        "feature_contract_version": "1.0",
        "output_observation_count": len(features),
        "generated_feature_count": len(FEATURE_COLUMNS),
        "model_feature_columns": list(FEATURE_COLUMNS),
        "metadata_columns": list(METADATA_COLUMNS),
        "temporal_engineering_isolated_by_flock": True,
        "per_flock_reports": quality_by_flock,
        "missing_values_per_feature": {str(column): int(count) for column, count in missing.items()},
        "scenario_labels_in_feature_columns": False,
    }


def _build_split_manifest(
    config: dict[str, Any],
    observations: pd.DataFrame,
    labels: pd.DataFrame,
    instances: pd.DataFrame,
    bounds: dict[str, tuple[int, int]],
) -> dict[str, Any]:
    start_date = date.fromisoformat(config["start_date"])
    partitions: dict[str, Any] = {}
    for name in SPLIT_NAMES:
        first, stop = bounds[name]
        start = start_date + timedelta(days=first)
        end = start_date + timedelta(days=stop - 1)
        partition_observations = observations.loc[
            observations["recorded_at"].str[:10].between(start.isoformat(), end.isoformat())
        ]
        ids = set(partition_observations["record_id"])
        partition_labels = labels.loc[labels["record_id"].isin(ids)]
        partition_instances = instances.loc[instances["partition"] == name]
        partitions[name] = {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "observation_count": len(partition_observations),
            "normal_count": int(partition_labels["ground_truth"].eq("normal").sum()),
            "abnormal_count": int(partition_labels["ground_truth"].eq("abnormal").sum()),
            "farm_ids": sorted(partition_observations["farm_id"].unique().tolist()),
            "flock_ids": sorted(partition_observations["flock_id"].unique().tolist()),
            "scenario_instance_count": len(partition_instances),
            "scenario_distribution": {
                str(key): int(value)
                for key, value in partition_instances["scenario_type"].value_counts().sort_index().items()
            },
        }
    return {
        "strategy": (
            "Global chronological partition by date: first 60% train, next 20% validation, "
            "last 20% final holdout. Every farm/flock timeline appears in each period; "
            "no unseen-farm generalization is claimed."
        ),
        "final_holdout_isolated_from_training_and_threshold_selection": True,
        "farm_generalization_objective": "not evaluated; farms are represented in every time partition",
        "partitions": partitions,
    }


def _validate_dataset(
    config: dict[str, Any],
    observations: pd.DataFrame,
    labels: pd.DataFrame,
    instances: pd.DataFrame,
    farms: list[dict[str, Any]],
    flocks: list[dict[str, Any]],
    split_manifest: dict[str, Any],
    features: pd.DataFrame,
    group_quality: dict[str, dict[str, Any]],
) -> None:
    if tuple(observations.columns) != PRIMARY_COLUMNS:
        raise ValueError("Expanded observations do not match exact ordered primary schema")
    if tuple(labels.columns) != LABEL_COLUMNS:
        raise ValueError("Expanded labels do not match the required label schema")
    if tuple(instances.columns) != INSTANCE_COLUMNS:
        raise ValueError("Scenario instances do not match the required instance schema")
    if tuple(features.columns) != (*METADATA_COLUMNS, *FEATURE_COLUMNS):
        raise ValueError("Expanded features do not match the existing 5+72 contract")
    if (set(LABEL_COLUMNS) - {"record_id"}).intersection(features.columns):
        raise ValueError("Scenario label data leaked into model feature artifact")

    farm_ids = {farm["farm_id"] for farm in farms}
    flock_lookup = {flock["flock_id"]: flock for flock in flocks}
    if len(farm_ids) != len(farms) or len(flock_lookup) != len(flocks):
        raise ValueError("Farm and flock configuration identifiers must be unique")
    if set(observations["farm_id"]) != farm_ids:
        raise ValueError("Observation farm IDs do not match explicit farm configurations")
    if set(observations["flock_id"]) != set(flock_lookup):
        raise ValueError("Observation flock IDs do not match explicit flock configurations")
    if observations["record_id"].duplicated().any():
        raise ValueError("Expanded observation record IDs must be unique")
    if labels["record_id"].duplicated().any() or set(labels["record_id"]) != set(observations["record_id"]):
        raise ValueError("Benchmark labels must match observation IDs one-to-one")

    ids_by_flock: dict[str, set[str]] = {}
    for flock_id, group in observations.groupby("flock_id", sort=False):
        flock = flock_lookup[flock_id]
        if group["farm_id"].nunique() != 1 or group["farm_id"].iloc[0] != flock["farm_id"]:
            raise ValueError(f"Flock {flock_id} maps to inconsistent farm configuration")
        timeline = pd.to_datetime(group["recorded_at"], utc=True, errors="coerce")
        if timeline.isna().any() or not timeline.is_monotonic_increasing or timeline.duplicated().any():
            raise ValueError(f"Flock {flock_id} has invalid or non-chronological timestamps")
        if len(timeline) != config["duration_days"] or timeline.diff().dropna().ne(pd.Timedelta(days=1)).any():
            raise ValueError(f"Flock {flock_id} does not have one complete daily observation per date")
        validation = validate_csv(_serialize_csv(group.loc[:, PRIMARY_COLUMNS]))
        if not validation.is_valid:
            raise ValueError(
                f"Flock {flock_id} fails existing CSV ingestion validation: "
                f"{validation.validation_payload()}"
            )
        ids_by_flock[flock_id] = set(group["record_id"])
    if not observations["recorded_at"].is_monotonic_increasing:
        raise ValueError("Combined observations must be globally chronological")

    label_lookup = labels.set_index("record_id")
    if label_lookup["ground_truth"].isin(("normal", "abnormal")).all() is False:
        raise ValueError("Labels must use normal or abnormal ground_truth values")
    if labels.loc[labels["ground_truth"].eq("normal"), ["scenario_type", "scenario_instance_id"]].ne("").any().any():
        raise ValueError("Normal observations cannot carry scenario labels")
    abnormal = labels["ground_truth"].eq("abnormal")
    if labels.loc[abnormal, "scenario_type"].eq("").any() or labels.loc[abnormal, "scenario_instance_id"].eq("").any():
        raise ValueError("Abnormal observations require a scenario type and instance ID")
    if set(labels.loc[abnormal, "scenario_instance_id"]) != set(instances["scenario_instance_id"]):
        raise ValueError("Scenario instance table and abnormal labels are inconsistent")
    if instances["scenario_instance_id"].duplicated().any():
        raise ValueError("Scenario instance IDs must be unique")

    bounds = _partition_bounds(config)
    start_date = date.fromisoformat(config["start_date"])
    for instance in instances.to_dict("records"):
        flock_id = instance["flock_id"]
        if flock_id not in flock_lookup or instance["farm_id"] != flock_lookup[flock_id]["farm_id"]:
            raise ValueError("Scenario instance references an invalid farm/flock pair")
        partition = instance["partition"]
        if partition not in bounds:
            raise ValueError("Scenario instance references an unknown split partition")
        start_idx = _date_index(instance["start_timestamp"], start_date)
        active_end_idx = _date_index(instance["active_end_timestamp"], start_date)
        end_idx = _date_index(instance["recovery_end_timestamp"], start_date)
        lower, upper = bounds[partition]
        if not lower <= start_idx <= active_end_idx <= end_idx < upper:
            raise ValueError("Scenario instance crosses or falls outside its declared partition")
        expected_ids = {
            f"EXP1-OBS-{flock_lookup[flock_id]['flock_position'] + 1:02d}-{index + 1:04d}"
            for index in range(start_idx, end_idx + 1)
        }
        actual_ids = set(
            labels.loc[labels["scenario_instance_id"] == instance["scenario_instance_id"], "record_id"]
        )
        if actual_ids != expected_ids:
            raise ValueError("Scenario instance labels do not cover the complete event/recovery interval")
        if label_lookup.loc[list(actual_ids), "scenario_type"].ne(instance["scenario_type"]).any():
            raise ValueError("Scenario label type differs from its scenario instance")

    for flock_id in ids_by_flock:
        events = instances.loc[instances["flock_id"] == flock_id].copy()
        intervals = sorted(
            (
                _date_index(row["start_timestamp"], start_date),
                _date_index(row["recovery_end_timestamp"], start_date)
                + MAX_EVENT_RECOVERY_GAP,
            )
            for row in events.to_dict("records")
        )
        if any(current[0] <= previous[1] for previous, current in zip(intervals, intervals[1:])):
            raise ValueError(f"Scenario/recovery intervals overlap for flock {flock_id}")

    expected_instances = (
        len(SPLIT_NAMES)
        * len(config["scenario_types"])
        * int(config["scenario_instances_per_type_per_partition"])
    )
    if len(instances) != expected_instances:
        raise ValueError(f"Expected {expected_instances} independent scenario instances")
    instance_counts = instances.groupby(["partition", "scenario_type"]).size()
    for partition in SPLIT_NAMES:
        for scenario_type in config["scenario_types"]:
            if int(instance_counts.get((partition, scenario_type), 0)) != int(
                config["scenario_instances_per_type_per_partition"]
            ):
                raise ValueError(
                    f"Insufficient scenario coverage for {partition}/{scenario_type}"
                )
    if len(FEATURE_COLUMNS) != 72 or set(METADATA_COLUMNS).intersection(FEATURE_COLUMNS):
        raise ValueError("Existing 72-numerical-feature contract changed unexpectedly")
    if features.loc[:, FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce").isna().all(axis=0).any():
        raise ValueError("A model feature is entirely non-numeric or missing")
    if set(group_quality) != set(flock_lookup):
        raise ValueError("Feature engineering was not performed for every configured flock")
    _validate_split_manifest(split_manifest, observations, labels, instances)


def _validate_split_manifest(
    split_manifest: dict[str, Any],
    observations: pd.DataFrame,
    labels: pd.DataFrame,
    instances: pd.DataFrame,
) -> None:
    if split_manifest["final_holdout_isolated_from_training_and_threshold_selection"] is not True:
        raise ValueError("Final holdout isolation is not recorded")
    for partition in SPLIT_NAMES:
        details = split_manifest["partitions"][partition]
        instance_rows = instances.loc[instances["partition"] == partition]
        start, end = details["start_date"], details["end_date"]
        for instance in instance_rows.to_dict("records"):
            if not start <= instance["start_timestamp"][:10] <= instance["recovery_end_timestamp"][:10] <= end:
                raise ValueError("Scenario instance leaks across split boundaries")
        current = observations.loc[
            observations["recorded_at"].str[:10].between(start, end)
        ]
        current_labels = labels.loc[labels["record_id"].isin(current["record_id"])]
        if len(current) != details["observation_count"]:
            raise ValueError(f"Split observation count mismatch for {partition}")
        if int(current_labels["ground_truth"].eq("normal").sum()) != details["normal_count"]:
            raise ValueError(f"Split normal count mismatch for {partition}")
        if int(current_labels["ground_truth"].eq("abnormal").sum()) != details["abnormal_count"]:
            raise ValueError(f"Split abnormal count mismatch for {partition}")


def _engineer_all_flocks(
    observations: pd.DataFrame,
    farms: list[dict[str, Any]],
    flocks: list[dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    farm_by_id = {farm["farm_id"]: farm for farm in farms}
    result: dict[str, dict[str, Any]] = {}
    frames: list[pd.DataFrame] = []
    for flock in flocks:
        group = observations.loc[
            observations["flock_id"] == flock["flock_id"]
        ].reset_index(drop=True)
        frame, quality = engineer_features(
            group,
            farm_by_id[flock["farm_id"]],
            flock,
        )
        frames.append(frame)
        result[flock["flock_id"]] = quality
    all_features = pd.concat(frames, ignore_index=True).sort_values(
        ["recorded_at", "farm_id", "flock_id"],
        kind="mergesort",
        ignore_index=True,
    )
    return all_features, result


def _assert_feature_values_match(actual: pd.DataFrame, expected: pd.DataFrame) -> None:
    if tuple(actual.columns) != tuple(expected.columns) or len(actual) != len(expected):
        raise ValueError("Processed feature artifact does not match regenerated feature output")
    for column in METADATA_COLUMNS:
        if actual[column].astype(str).tolist() != expected[column].astype(str).tolist():
            raise ValueError(f"Processed feature metadata does not match observations: {column}")
    for column in FEATURE_COLUMNS:
        actual_values = pd.to_numeric(actual[column].replace("", np.nan), errors="coerce")
        expected_values = pd.to_numeric(expected[column], errors="coerce")
        if not np.allclose(
            actual_values.to_numpy(dtype=float, na_value=np.nan),
            expected_values.to_numpy(dtype=float, na_value=np.nan),
            equal_nan=True,
            rtol=1e-12,
            atol=1e-12,
        ):
            raise ValueError(
                f"Processed feature values differ from feature service output: {column}"
            )


def _write_benchmark(
    root: Path,
    config: dict[str, Any],
    farms: list[dict[str, Any]],
    flocks: list[dict[str, Any]],
    observations: pd.DataFrame,
    labels: pd.DataFrame,
    instances: pd.DataFrame,
    split_manifest: dict[str, Any],
    features: pd.DataFrame,
    feature_quality: dict[str, Any],
) -> None:
    paths = {
        "configs/generation_config.json": _json_bytes(config),
        "raw/layer_observations.csv": _serialize_csv(observations),
        "labels/scenario_labels.csv": _serialize_csv(labels),
        "labels/scenario_instances.csv": _serialize_csv(instances),
        "configs/farms.json": _json_bytes(farms),
        "configs/flocks.json": _json_bytes(flocks),
        "splits/split_manifest.json": _json_bytes(split_manifest),
        "processed/processed_features.csv": features.to_csv(
            index=False,
            na_rep="",
            lineterminator="\n",
            float_format="%.15g",
        ).encode("utf-8"),
        "processed/feature_quality_report.json": _json_bytes(feature_quality),
    }
    for relative_path, content in paths.items():
        destination = root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    quality_report = _build_quality_report(config, observations, labels, instances, split_manifest, feature_quality)
    quality_path = root / "reports" / "benchmark_quality_report.json"
    quality_path.parent.mkdir(parents=True, exist_ok=True)
    quality_path.write_bytes(_json_bytes(quality_report))
    all_paths = {**paths, "reports/benchmark_quality_report.json": quality_path.read_bytes()}
    manifest = {
        "benchmark_version": config["benchmark_version"],
        "generator_version": config["generator_version"],
        "schema_version": config["schema_version"],
        "feature_contract_version": config["feature_contract_version"],
        "random_seed": config["random_seed"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "synthetic": True,
        "synthetic_data_disclaimer": config["synthetic_data_disclaimer"],
        "observation_count": len(observations),
        "farm_count": len(farms),
        "flock_count": len(flocks),
        "normal_count": int(labels["ground_truth"].eq("normal").sum()),
        "abnormal_count": int(labels["ground_truth"].eq("abnormal").sum()),
        "scenario_instance_count": len(instances),
        "scenario_observation_counts": {
            str(key): int(value)
            for key, value in labels.loc[labels["ground_truth"] == "abnormal", "scenario_type"]
            .value_counts()
            .sort_index()
            .items()
        },
        "scenario_instance_counts": {
            str(key): int(value) for key, value in instances["scenario_type"].value_counts().sort_index().items()
        },
        "split_strategy": split_manifest["strategy"],
        "file_sha256": {
            relative: hashlib.sha256(content).hexdigest().upper()
            for relative, content in all_paths.items()
        },
        "generation_configuration": "configs/generation_config.json",
        "disclaimer": "Synthetic data supports controlled evaluation only; it does not establish real-farm generalization.",
    }
    (root / "reports" / "benchmark_manifest.json").write_bytes(_json_bytes(manifest))


def _build_quality_report(
    config: dict[str, Any],
    observations: pd.DataFrame,
    labels: pd.DataFrame,
    instances: pd.DataFrame,
    split_manifest: dict[str, Any],
    feature_quality: dict[str, Any],
) -> dict[str, Any]:
    return {
        "status": "passed",
        "synthetic": True,
        "schema_column_count": len(PRIMARY_COLUMNS),
        "schema_columns": list(PRIMARY_COLUMNS),
        "observation_count": len(observations),
        "normal_count": int(labels["ground_truth"].eq("normal").sum()),
        "abnormal_count": int(labels["ground_truth"].eq("abnormal").sum()),
        "scenario_instance_count": len(instances),
        "scenario_instance_counts": {
            str(key): int(value)
            for key, value in instances["scenario_type"].value_counts().sort_index().items()
        },
        "feature_count": len(FEATURE_COLUMNS),
        "feature_engineering": {
            "same_existing_feature_service": True,
            "isolated_per_flock": True,
            "model_input_contains_only_ordered_numeric_features": True,
            "metadata_and_scenario_labels_excluded": True,
            "missing_temporal_warmup_cells": int(
                sum(feature_quality["missing_values_per_feature"].values())
            ),
            "per_flock_warmup_is_not_carried_across_flocks": True,
        },
        "partition_summary": split_manifest["partitions"],
        "partition_strategy": split_manifest["strategy"],
        "random_seed": config["random_seed"],
        "synthetic_data_disclaimer": config["synthetic_data_disclaimer"],
    }


def _serialize_csv(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False, lineterminator="\n").encode("utf-8")


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def _date_index(timestamp: str, origin: date) -> int:
    return (date.fromisoformat(str(timestamp)[:10]) - origin).days


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()
