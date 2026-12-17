import argparse
import csv
from datetime import date, datetime, time, timedelta, timezone
import io
import json
import math
import os
from pathlib import Path
import random
import tempfile

from backend.app.services.csv_ingestion import PRIMARY_COLUMNS, validate_csv

DEFAULT_SEED = 20261217
OBSERVATION_COUNT = 215
NORMAL_COUNT = 180
SCENARIO_LENGTH = 7
OBSERVATION_START_AGE_DAYS = 120
PLACEMENT_DATE = date(2025, 1, 1)
OBSERVATION_START_DATE = PLACEMENT_DATE + timedelta(days=OBSERVATION_START_AGE_DAYS)
FARM_ID = "SYN-FARM-001"
FLOCK_ID = "SYN-LAYER-001"

SCENARIOS = (
    {
        "scenario_id": "A",
        "scenario_category": "environmental_stress",
        "window_id": "A-001",
        "start_index": 18,
    },
    {
        "scenario_id": "B",
        "scenario_category": "water_consumption_anomaly",
        "window_id": "B-001",
        "start_index": 55,
    },
    {
        "scenario_id": "C",
        "scenario_category": "feed_consumption_anomaly",
        "window_id": "C-001",
        "start_index": 92,
    },
    {
        "scenario_id": "D",
        "scenario_category": "egg_production_decline",
        "window_id": "D-001",
        "start_index": 129,
    },
    {
        "scenario_id": "E",
        "scenario_category": "combined_abnormal_pattern",
        "window_id": "E-001",
        "start_index": 166,
    },
)
SCENARIO_PROFILES = {
    scenario["start_index"] + offset: (scenario, multiplier)
    for scenario in SCENARIOS
    for offset, multiplier in enumerate((0.55, 0.75, 0.9, 1.0, 1.0, 0.82, 0.65))
}


def generate_dataset(
    seed: int = DEFAULT_SEED,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    rng = random.Random(seed)
    observations: list[dict[str, str]] = []
    labels: list[dict[str, str]] = []
    live_birds = 10_000
    previous_sick_count = 18

    for index in range(OBSERVATION_COUNT):
        observed_date = OBSERVATION_START_DATE + timedelta(days=index)
        age_days = (observed_date - PLACEMENT_DATE).days
        profile = SCENARIO_PROFILES.get(index)
        scenario, severity = profile if profile else (None, 0.0)

        seasonal_angle = 2 * math.pi * index / OBSERVATION_COUNT
        outdoor_temp = 19.5 + 5.2 * math.sin(seasonal_angle - 0.7) + rng.gauss(0, 1.4)
        outdoor_humidity = _bounded(
            63 - 13 * math.sin(seasonal_angle - 0.7) + rng.gauss(0, 6),
            35,
            91,
        )
        rainfall = max(0.0, rng.gauss(2.2 if rng.random() < 0.24 else 0.2, 1.5))
        wind_speed = max(0.0, rng.gauss(10.0, 3.2))

        indoor_temp_avg = 23.0 + 0.14 * (outdoor_temp - 19.5) + rng.gauss(0, 0.55)
        indoor_humidity_avg = _bounded(
            61 + 0.38 * (outdoor_humidity - 63) - 0.9 * (indoor_temp_avg - 23) + rng.gauss(0, 3),
            38,
            82,
        )
        ammonia = max(2.0, 6.5 + max(0.0, indoor_humidity_avg - 60) * 0.12 + rng.gauss(0, 0.8))

        water_per_bird = 0.215 + max(0.0, indoor_temp_avg - 20) * 0.003 + rng.gauss(0, 0.006)
        feed_per_bird = 0.112 + 0.0015 * math.sin(age_days / 28) + rng.gauss(0, 0.002)
        activity = _bounded(0.79 - max(0.0, indoor_temp_avg - 24) * 0.012 + rng.gauss(0, 0.025), 0.62, 0.9)
        age_production = (
            0.75
            + 0.16 * (1 - math.exp(-max(age_days - 110, 0) / 45))
            - 0.00055 * max(age_days - 210, 0)
        )
        lay_rate = _bounded(age_production + rng.gauss(0, 0.012), 0.68, 0.95)
        egg_weight = 56.0 + 0.024 * (age_days - 120) + rng.gauss(0, 0.45)
        sick_base = 17 + max(0.0, ammonia - 7) * 0.25 + rng.gauss(0, 2.2)
        mortality = max(0, round(live_birds * 0.00028 + rng.gauss(0, 1.1)))

        if scenario:
            category = scenario["scenario_category"]
            if category == "environmental_stress":
                indoor_temp_avg += 2.8 * severity
                indoor_humidity_avg = _bounded(indoor_humidity_avg + 13 * severity, 0, 100)
                ammonia += 5.0 * severity
            elif category == "water_consumption_anomaly":
                water_per_bird *= 1 + 0.27 * severity
            elif category == "feed_consumption_anomaly":
                feed_per_bird *= 1 - 0.19 * severity
            elif category == "egg_production_decline":
                lay_rate *= 1 - 0.20 * severity
            elif category == "combined_abnormal_pattern":
                indoor_temp_avg += 2.6 * severity
                indoor_humidity_avg = _bounded(indoor_humidity_avg + 12 * severity, 0, 100)
                ammonia += 4.5 * severity
                water_per_bird *= 1 + 0.20 * severity
                feed_per_bird *= 1 - 0.13 * severity
                activity -= 0.14 * severity
                lay_rate *= 1 - 0.15 * severity
                sick_base += 8 * severity

        indoor_temp_max = indoor_temp_avg + max(1.0, rng.gauss(2.8, 0.35))
        indoor_humidity_max = min(100.0, indoor_humidity_avg + max(2.0, rng.gauss(7, 1.4)))
        eggs = max(0, round(live_birds * lay_rate))
        broken_eggs = min(eggs, max(0, round(eggs * max(0.002, rng.gauss(0.009, 0.002)))))
        dirty_eggs = min(eggs, max(0, round(eggs * max(0.003, rng.gauss(0.016, 0.003)))))
        sick_count = max(0, round(0.65 * previous_sick_count + 0.35 * sick_base + rng.gauss(0, 1.2)))
        previous_sick_count = sick_count

        record = {
            "record_id": f"SYN-LAYER-{index + 1:04d}",
            "farm_id": FARM_ID,
            "flock_id": FLOCK_ID,
            "recorded_at": datetime.combine(
                observed_date,
                time(9, 0),
                tzinfo=timezone.utc,
            ).isoformat(),
            "placement_date": PLACEMENT_DATE.isoformat(),
            "live_birds": str(live_birds),
            "mortality_count": str(mortality),
            "sick_bird_count": str(sick_count),
            "activity_level": _format_float(_bounded(activity, 0.4, 0.95)),
            "indoor_temp_avg_c": _format_float(indoor_temp_avg),
            "indoor_temp_max_c": _format_float(indoor_temp_max),
            "indoor_humidity_avg_pct": _format_float(indoor_humidity_avg),
            "indoor_humidity_max_pct": _format_float(indoor_humidity_max),
            "ammonia_ppm": _format_float(ammonia),
            "water_litres": _format_float(max(0.0, live_birds * water_per_bird)),
            "feed_kg": _format_float(max(0.0, live_birds * feed_per_bird)),
            "eggs_collected": str(eggs),
            "average_egg_weight_g": _format_float(max(1.0, egg_weight)),
            "broken_eggs": str(broken_eggs),
            "dirty_eggs": str(dirty_eggs),
            "outdoor_temp_c": _format_float(outdoor_temp),
            "outdoor_humidity_pct": _format_float(outdoor_humidity),
            "rainfall_mm": _format_float(rainfall),
            "wind_speed_kmh": _format_float(wind_speed),
        }
        observations.append(record)
        labels.append(
            {
                "record_id": record["record_id"],
                "ground_truth": "abnormal" if scenario else "normal",
                "scenario_id": scenario["scenario_id"] if scenario else "",
                "scenario_category": scenario["scenario_category"] if scenario else "normal",
                "scenario_window_id": scenario["window_id"] if scenario else "",
            }
        )
        live_birds = max(1, live_birds - mortality)

    return observations, labels


def generate_artifacts(output_root: Path, seed: int = DEFAULT_SEED) -> dict[str, Path]:
    output_root = output_root.resolve()
    observations, labels = generate_dataset(seed)
    observation_csv = _serialize_csv(PRIMARY_COLUMNS, observations)
    validation = validate_csv(observation_csv)
    if not validation.is_valid:
        raise ValueError(f"Generated observations failed validation: {validation.validation_payload()}")

    label_columns = (
        "record_id",
        "ground_truth",
        "scenario_id",
        "scenario_category",
        "scenario_window_id",
    )
    quality_columns = ("case_id", "field_name", "example_value", "expected_issue")
    quality_cases = _quality_cases()

    outputs = {
        output_root / "raw" / "layer_observations.csv": observation_csv,
        output_root / "labels" / "scenario_labels.csv": _serialize_csv(label_columns, labels),
        output_root / "processed" / "data_quality_cases.csv": _serialize_csv(
            quality_columns,
            quality_cases,
        ),
        output_root / "configs" / "farm_config.json": _serialize_json(
            {
                "synthetic": True,
                "farm_id": FARM_ID,
                "display_name": "Synthetic Demonstration Farm",
                "timezone": "UTC",
                "notes": "Fictional dataset configuration; not a real farm or measurement source.",
            }
        ),
        output_root / "configs" / "flock_config.json": _serialize_json(
            {
                "synthetic": True,
                "farm_id": FARM_ID,
                "flock_id": FLOCK_ID,
                "flock_type": "layer",
                "placement_date": PLACEMENT_DATE.isoformat(),
                "notes": "Fictional layer-flock configuration. No opening or closing population is defined here.",
            }
        ),
    }

    scenario_counts = {
        scenario["scenario_id"]: sum(
            label["scenario_id"] == scenario["scenario_id"] for label in labels
        )
        for scenario in SCENARIOS
    }
    manifest = {
        "synthetic": True,
        "generator": "backend.scripts.generate_dataset",
        "seed": seed,
        "observation_count": len(observations),
        "normal_observations": sum(label["ground_truth"] == "normal" for label in labels),
        "abnormal_observations": sum(label["ground_truth"] == "abnormal" for label in labels),
        "scenario_counts": scenario_counts,
        "farm_id": FARM_ID,
        "flock_id": FLOCK_ID,
        "placement_date": PLACEMENT_DATE.isoformat(),
        "observation_start": observations[0]["recorded_at"],
        "observation_end": observations[-1]["recorded_at"],
        "primary_schema": list(PRIMARY_COLUMNS),
        "weather_dataset": {
            "status": "not_separate",
            "reason": "Outdoor weather fields are already included in the primary observation schema.",
        },
        "artifacts": {
            "raw/layer_observations.csv": "generated",
            "labels/scenario_labels.csv": "generated",
            "processed/data_quality_cases.csv": "generated validation examples",
            "configs/farm_config.json": "generated synthetic configuration",
            "configs/flock_config.json": "generated synthetic configuration",
            "processed/processed_features.csv": "pending Phase 03",
            "evaluation/model_evaluation.json": "pending Phase 04; no model has been evaluated",
            "reference_guidance/": "pending source selection for the later evidence investigator",
        },
        "limitations": [
            "All observations are synthetic and are not real farm measurements.",
            "Scenario labels describe generator-assigned ground truth, not a diagnosis or causal claim.",
            "No mortality-rate formula or opening-bird denominator is defined.",
            "Synthetic correlations are design choices for pipeline testing, not veterinary guidance.",
        ],
    }
    outputs[output_root / "dataset_manifest.json"] = _serialize_json(manifest)
    _write_new_outputs_atomically(outputs)
    return {path.relative_to(output_root): path for path in outputs}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the BrooderWatch synthetic Phase 02 dataset")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "data",
    )
    args = parser.parse_args()
    generated = generate_artifacts(args.output_root, args.seed)
    for relative_path in generated:
        print(f"Created {relative_path.as_posix()}")
    print(f"Seed: {args.seed}")
    print(f"Observations: {OBSERVATION_COUNT}; normal: {NORMAL_COUNT}; abnormal: {OBSERVATION_COUNT - NORMAL_COUNT}")


def _bounded(value: float, lower: float, upper: float) -> float:
    return min(upper, max(lower, value))


def _format_float(value: float) -> str:
    return f"{value:.2f}"


def _serialize_csv(
    columns: tuple[str, ...],
    rows: list[dict[str, str]],
) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _serialize_json(value: dict[str, object]) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _quality_cases() -> list[dict[str, str]]:
    return [
        {
            "case_id": "DQ-001",
            "field_name": "record_id",
            "example_value": "",
            "expected_issue": "required",
        },
        {
            "case_id": "DQ-002",
            "field_name": "recorded_at",
            "example_value": "not-a-timestamp",
            "expected_issue": "invalid_timestamp",
        },
        {
            "case_id": "DQ-003",
            "field_name": "placement_date",
            "example_value": "2025-02-30",
            "expected_issue": "invalid_date",
        },
        {
            "case_id": "DQ-004",
            "field_name": "live_birds",
            "example_value": "-1",
            "expected_issue": "negative_value",
        },
        {
            "case_id": "DQ-005",
            "field_name": "mortality_count",
            "example_value": "1.5",
            "expected_issue": "invalid_integer",
        },
        {
            "case_id": "DQ-006",
            "field_name": "opening_birds",
            "example_value": "10000",
            "expected_issue": "unsupported_column_not_in_primary_schema",
        },
        {
            "case_id": "DQ-007",
            "field_name": "outdoor_humidity_pct",
            "example_value": "101",
            "expected_issue": "physical_bound",
        },
        {
            "case_id": "DQ-008",
            "field_name": "record_id",
            "example_value": "SYN-LAYER-0001 repeated",
            "expected_issue": "duplicate_record_id",
        },
        {
            "case_id": "DQ-009",
            "field_name": "indoor_temp_max_c",
            "example_value": "18.0 while average is 20.0",
            "expected_issue": "contradictory_measurement",
        },
    ]


def _write_new_outputs_atomically(outputs: dict[Path, bytes]) -> None:
    existing = [path for path in outputs if path.exists()]
    if existing:
        names = ", ".join(path.as_posix() for path in existing)
        raise FileExistsError(f"Refusing to overwrite existing dataset artifacts: {names}")

    temporary_paths: list[Path] = []
    published_paths: list[Path] = []
    try:
        for destination, content in outputs.items():
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary_path = Path(temporary.name)
            temporary_paths.append(temporary_path)

        for (destination, _), temporary_path in zip(outputs.items(), temporary_paths):
            os.link(temporary_path, destination)
            published_paths.append(destination)
    except Exception:
        for destination in published_paths:
            destination.unlink(missing_ok=True)
        raise
    finally:
        for temporary_path in temporary_paths:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
