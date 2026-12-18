import csv
import io
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
import pandas as pd

from backend.app.services.csv_ingestion import INTEGER_COLUMNS, PRIMARY_COLUMNS, validate_csv
from backend.app.services.storage import LocalFileStorage

BASE_NUMERIC_COLUMNS = (
    "live_birds",
    "mortality_count",
    "sick_bird_count",
    "activity_level",
    "indoor_temp_avg_c",
    "indoor_temp_max_c",
    "indoor_humidity_avg_pct",
    "indoor_humidity_max_pct",
    "ammonia_ppm",
    "water_litres",
    "feed_kg",
    "eggs_collected",
    "average_egg_weight_g",
    "broken_eggs",
    "dirty_eggs",
    "outdoor_temp_c",
    "outdoor_humidity_pct",
    "rainfall_mm",
    "wind_speed_kmh",
)

TEMPORAL_SIGNALS = (
    "live_birds",
    "sick_bird_count",
    "activity_level",
    "water_litres",
    "feed_kg",
    "eggs_collected",
    "indoor_temp_avg_c",
    "indoor_humidity_avg_pct",
    "ammonia_ppm",
)

UNITS = {
    "live_birds": "birds",
    "mortality_count": "birds",
    "sick_bird_count": "birds",
    "activity_level": "fraction (0-1)",
    "indoor_temp_avg_c": "degC",
    "indoor_temp_max_c": "degC",
    "indoor_humidity_avg_pct": "%",
    "indoor_humidity_max_pct": "%",
    "ammonia_ppm": "ppm",
    "water_litres": "L",
    "feed_kg": "kg",
    "eggs_collected": "eggs",
    "average_egg_weight_g": "g",
    "broken_eggs": "eggs",
    "dirty_eggs": "eggs",
    "outdoor_temp_c": "degC",
    "outdoor_humidity_pct": "%",
    "rainfall_mm": "mm",
    "wind_speed_kmh": "km/h",
}


def _build_feature_contract() -> dict[str, dict[str, object]]:
    contract: dict[str, dict[str, object]] = {}

    def add(
        name: str,
        sources: tuple[str, ...],
        formula: str,
        units: str,
        temporal_window: str | None,
        missing: str,
        leakage: str,
    ) -> None:
        contract[name] = {
            "source_fields": list(sources),
            "formula": formula,
            "units": units,
            "temporal_window": temporal_window,
            "missing_value_behavior": missing,
            "leakage_considerations": leakage,
        }

    for column in BASE_NUMERIC_COLUMNS:
        add(
            column,
            (column,),
            f"Same-observation value of {column}",
            UNITS[column],
            None,
            "Source values are required and validated; no imputation.",
            "Uses the current observation only.",
        )

    add(
        "flock_age_days",
        ("recorded_at", "placement_date"),
        "Date(recorded_at in configured farm timezone) - placement_date",
        "days",
        None,
        "Missing when either source date is invalid; invalid source dates reject the input.",
        "Uses the current observation date and configured placement date only.",
    )
    for name, source, units in (
        ("water_litres_per_live_bird", "water_litres", "L/bird"),
        ("feed_kg_per_live_bird", "feed_kg", "kg/bird"),
        ("eggs_per_live_bird", "eggs_collected", "eggs/bird"),
    ):
        add(
            name,
            (source, "live_birds"),
            f"{source} / live_birds",
            units,
            None,
            "Missing when live_birds is zero.",
            "Uses same-observation values only; not a mortality rate.",
        )
    for name, source in (
        ("broken_egg_ratio", "broken_eggs"),
        ("dirty_egg_ratio", "dirty_eggs"),
    ):
        add(
            name,
            (source, "eggs_collected"),
            f"{source} / eggs_collected",
            "fraction",
            None,
            "Missing when eggs_collected is zero.",
            "Uses same-observation values only.",
        )
    for name, maximum, average, units in (
        (
            "indoor_temperature_range_c",
            "indoor_temp_max_c",
            "indoor_temp_avg_c",
            "degC",
        ),
        (
            "indoor_humidity_range_pct",
            "indoor_humidity_max_pct",
            "indoor_humidity_avg_pct",
            "%",
        ),
    ):
        add(
            name,
            (maximum, average),
            f"{maximum} - {average}",
            units,
            None,
            "Source values are required and validated; no imputation.",
            "Uses same-observation values only.",
        )

    for signal in TEMPORAL_SIGNALS:
        unit = UNITS[signal]
        add(
            f"{signal}_lag_1",
            (signal,),
            f"{signal} at observation t-1",
            unit,
            "1 previous observation",
            "Missing for the first observation.",
            "Uses past observations only.",
        )
        add(
            f"{signal}_change_1",
            (signal,),
            f"{signal}(t) - {signal}(t-1)",
            unit,
            "1 previous observation",
            "Missing for the first observation.",
            "Uses current and past observations; never future observations.",
        )
        for window in (3, 7):
            add(
                f"{signal}_rolling_mean_{window}",
                (signal,),
                f"Mean of {signal} over observations t-{window} through t-1",
                unit,
                f"{window} previous observations",
                f"Missing until {window} previous observations are available.",
                "The current and future observations are excluded.",
            )
        add(
            f"{signal}_rolling_std_7",
            (signal,),
            f"Sample standard deviation (ddof=1) of {signal} over observations t-7 through t-1",
            unit,
            "7 previous observations",
            "Missing until 7 previous observations are available.",
            "The current and future observations are excluded.",
        )
    return contract


FEATURE_CONTRACT = _build_feature_contract()
FEATURE_COLUMNS = tuple(FEATURE_CONTRACT)
METADATA_COLUMNS = (
    "record_id",
    "farm_id",
    "flock_id",
    "recorded_at",
    "placement_date",
)
OUTPUT_COLUMNS = (*METADATA_COLUMNS, *FEATURE_COLUMNS)
FEATURE_CONTRACT_VERSION = "1.0"


def engineer_features(
    observations: pd.DataFrame,
    farm_config: dict[str, Any],
    flock_config: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Validate observations and create a leakage-resistant feature matrix."""
    parsed_timestamps, observation_dates, numeric = _validate_source(
        observations,
        farm_config,
        flock_config,
    )
    features = observations.loc[:, METADATA_COLUMNS].astype(str).copy()
    for column in BASE_NUMERIC_COLUMNS:
        features[column] = numeric[column].to_numpy()

    placement_date = date.fromisoformat(str(flock_config["placement_date"]))
    features["flock_age_days"] = [
        (observed_date - placement_date).days for observed_date in observation_dates
    ]

    live_birds = numeric["live_birds"].where(numeric["live_birds"] != 0)
    eggs_collected = numeric["eggs_collected"].where(numeric["eggs_collected"] != 0)
    features["water_litres_per_live_bird"] = numeric["water_litres"].div(live_birds)
    features["feed_kg_per_live_bird"] = numeric["feed_kg"].div(live_birds)
    features["eggs_per_live_bird"] = numeric["eggs_collected"].div(live_birds)
    features["broken_egg_ratio"] = numeric["broken_eggs"].div(eggs_collected)
    features["dirty_egg_ratio"] = numeric["dirty_eggs"].div(eggs_collected)
    features["indoor_temperature_range_c"] = (
        numeric["indoor_temp_max_c"] - numeric["indoor_temp_avg_c"]
    )
    features["indoor_humidity_range_pct"] = (
        numeric["indoor_humidity_max_pct"] - numeric["indoor_humidity_avg_pct"]
    )

    for signal in TEMPORAL_SIGNALS:
        current = numeric[signal]
        historical = current.shift(1)
        features[f"{signal}_lag_1"] = historical
        features[f"{signal}_change_1"] = current - historical
        shifted = current.shift(1)
        features[f"{signal}_rolling_mean_3"] = shifted.rolling(
            window=3,
            min_periods=3,
        ).mean()
        features[f"{signal}_rolling_mean_7"] = shifted.rolling(
            window=7,
            min_periods=7,
        ).mean()
        features[f"{signal}_rolling_std_7"] = shifted.rolling(
            window=7,
            min_periods=7,
        ).std(ddof=1)

    features = features.loc[:, OUTPUT_COLUMNS]
    missing_values = {
        column: int(count)
        for column, count in features.loc[:, FEATURE_COLUMNS].isna().sum().items()
    }
    zero_live_birds = numeric["live_birds"].eq(0)
    zero_eggs = numeric["eggs_collected"].eq(0)
    report: dict[str, object] = {
        "feature_contract_version": FEATURE_CONTRACT_VERSION,
        "input_observation_count": len(observations),
        "output_observation_count": len(features),
        "generated_feature_count": len(FEATURE_COLUMNS),
        "model_feature_columns": list(FEATURE_COLUMNS),
        "missing_values_per_feature": missing_values,
        "warm_up_rows": {
            "lag_1": min(1, len(features)),
            "change_1": min(1, len(features)),
            "rolling_mean_3": min(3, len(features)),
            "rolling_mean_7": min(7, len(features)),
            "rolling_std_7": min(7, len(features)),
        },
        "invalid_source_records": {"count": 0, "record_ids": []},
        "zero_denominator_conditions": {
            "live_birds": {
                "affected_observation_count": int(zero_live_birds.sum()),
                "record_ids": observations.loc[zero_live_birds, "record_id"].astype(str).tolist(),
                "features": [
                    "water_litres_per_live_bird",
                    "feed_kg_per_live_bird",
                    "eggs_per_live_bird",
                ],
            },
            "eggs_collected": {
                "affected_observation_count": int(zero_eggs.sum()),
                "record_ids": observations.loc[zero_eggs, "record_id"].astype(str).tolist(),
                "features": ["broken_egg_ratio", "dirty_egg_ratio"],
            },
        },
        "chronological_validation": {
            "timestamps_parseable": True,
            "strictly_increasing": True,
            "duplicate_timestamp_count": 0,
            "sort_applied": False,
            "ordering_basis": "UTC instants in source row order",
        },
        "timestamp_timezone": str(farm_config["timezone"]),
        "source_record_ids_preserved": True,
    }
    if len(parsed_timestamps) != len(observations):
        raise RuntimeError("Validated timestamp count does not match the source row count")
    return features, report


def write_feature_artifacts(
    data_root: Path,
    features: pd.DataFrame,
    report: dict[str, object],
) -> dict[str, Path]:
    storage = LocalFileStorage(data_root)
    storage.ensure_directories()
    feature_path = storage.resolve_path("processed", "processed_features.csv")
    report_path = storage.resolve_path("processed", "feature_quality_report.json")
    feature_content = features.to_csv(
        index=False,
        na_rep="",
        lineterminator="\n",
        float_format="%.15g",
    ).encode("utf-8")
    report_content = (
        json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)
        + "\n"
    ).encode("utf-8")
    _atomic_replace(feature_path, feature_content)
    _atomic_replace(report_path, report_content)
    return {"features": feature_path, "quality_report": report_path}


def _validate_source(
    observations: pd.DataFrame,
    farm_config: dict[str, Any],
    flock_config: dict[str, Any],
) -> tuple[list[datetime], list[date], dict[str, pd.Series]]:
    if tuple(observations.columns) != PRIMARY_COLUMNS:
        missing = [column for column in PRIMARY_COLUMNS if column not in observations.columns]
        unexpected = [str(column) for column in observations.columns if column not in PRIMARY_COLUMNS]
        raise ValueError(
            "Source columns must match the exact ordered primary schema; "
            f"missing={missing}, unexpected={unexpected}"
        )
    if observations.empty:
        raise ValueError("Source observations contain no data rows")

    validation = validate_csv(_serialize_source(observations))
    if not validation.is_valid:
        details = [
            *validation.file_errors,
            *(
                f"row {reason['row']} {reason['field']}: {reason['message']}"
                for reason in validation.row_reasons
            ),
        ]
        raise ValueError("Source observations failed validation: " + "; ".join(details))

    record_ids = observations["record_id"].astype(str)
    farm_ids = observations["farm_id"].astype(str)
    flock_ids = observations["flock_id"].astype(str)
    if farm_ids.nunique() != 1 or farm_ids.iloc[0] != str(farm_config.get("farm_id", "")):
        raise ValueError("Source farm identity must be consistent and match farm_config.json")
    if (
        flock_ids.nunique() != 1
        or flock_ids.iloc[0] != str(flock_config.get("flock_id", ""))
        or str(flock_config.get("farm_id", "")) != farm_ids.iloc[0]
    ):
        raise ValueError("Source flock identity must be consistent and match flock_config.json")

    placement_values = observations["placement_date"].astype(str)
    configured_placement = str(flock_config.get("placement_date", ""))
    if placement_values.nunique() != 1 or placement_values.iloc[0] != configured_placement:
        raise ValueError("Source placement_date must be consistent and match flock_config.json")

    timezone_name = farm_config.get("timezone")
    if not isinstance(timezone_name, str) or not timezone_name:
        raise ValueError("farm_config.json must provide a timezone for flock-age calculation")
    try:
        farm_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown farm timezone: {timezone_name}") from exc

    timestamps = [
        datetime.fromisoformat(str(value))
        for value in observations["recorded_at"].tolist()
    ]
    timestamp_instants = [timestamp.astimezone(timezone.utc) for timestamp in timestamps]
    if len(timestamp_instants) != len(set(timestamp_instants)):
        raise ValueError("Source observations contain duplicate timestamps")
    if any(
        current <= previous
        for previous, current in zip(timestamp_instants, timestamp_instants[1:])
    ):
        raise ValueError(
            "Source timestamps are not strictly increasing; input order was not changed"
        )

    configured_placement_date = date.fromisoformat(configured_placement)
    observation_dates = [
        timestamp.astimezone(farm_timezone).date() for timestamp in timestamps
    ]
    if any(observed_date < configured_placement_date for observed_date in observation_dates):
        raise ValueError("An observation date precedes the configured placement_date")

    numeric: dict[str, pd.Series] = {}
    for column in BASE_NUMERIC_COLUMNS:
        values = pd.to_numeric(observations[column], errors="coerce")
        if values.isna().any() or not np.isfinite(values.to_numpy(dtype=float)).all():
            raise ValueError(f"Source field {column} contains missing or non-finite values")
        if column in INTEGER_COLUMNS:
            numeric[column] = values.astype("int64")
        else:
            numeric[column] = values.astype("float64")
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Source record_id values must be unique")
    return timestamps, observation_dates, numeric


def _serialize_source(observations: pd.DataFrame) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=PRIMARY_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in observations.loc[:, PRIMARY_COLUMNS].itertuples(index=False, name=None):
        writer.writerow(
            {
                column: "" if pd.isna(value) else str(value)
                for column, value in zip(PRIMARY_COLUMNS, row)
            }
        )
    return output.getvalue().encode("utf-8")


def _atomic_replace(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as temporary_file:
            temporary_file.write(content)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
