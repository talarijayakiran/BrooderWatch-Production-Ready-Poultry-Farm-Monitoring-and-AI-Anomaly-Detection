import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import heapq
import json
import logging
import math
from pathlib import Path
import re
import uuid

from pydantic import BaseModel, ConfigDict

from .csv_ingestion import (
    INTEGER_COLUMNS,
    PRIMARY_COLUMNS,
    has_valid_observation_values,
)
from .storage import LocalFileStorage

logger = logging.getLogger(__name__)

IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
SOURCE_ID_PATTERN = re.compile(r"^(?:synthetic-base|ingestion:[0-9a-f-]{36})$")
MAX_PAGE_OFFSET = 10_000


class ObservationReadError(Exception):
    status_code = 500
    detail = "Observation data could not be retrieved"


class ObservationSourceUnavailable(ObservationReadError):
    status_code = 503
    detail = "Farm observation data is unavailable"


class UnknownFarm(ObservationReadError):
    status_code = 404
    detail = "Farm was not found"


class UnknownFlock(ObservationReadError):
    status_code = 404
    detail = "Flock was not found"


class FarmFlockMismatch(ObservationReadError):
    status_code = 422
    detail = "The flock does not belong to the selected farm"


class ObservationQueryError(ObservationReadError):
    status_code = 422
    detail = "Observation query is invalid"


class ObservationSourceNotFound(ObservationReadError):
    status_code = 404
    detail = "Observation source was not found"


class ObservationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str
    farm_id: str
    flock_id: str
    recorded_at: datetime
    placement_date: date
    live_birds: int
    mortality_count: int
    sick_bird_count: int
    activity_level: float
    indoor_temp_avg_c: float
    indoor_temp_max_c: float
    indoor_humidity_avg_pct: float
    indoor_humidity_max_pct: float
    ammonia_ppm: float
    water_litres: float
    feed_kg: float
    eggs_collected: int
    average_egg_weight_g: float
    broken_eggs: int
    dirty_eggs: int
    outdoor_temp_c: float
    outdoor_humidity_pct: float
    rainfall_mm: float
    wind_speed_kmh: float
    source_id: str
    provenance: str
    synthetic: bool | None


class ObservationSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    label: str
    provenance: str
    synthetic: bool | None
    observation_count: int
    first_recorded_at: datetime | None
    last_recorded_at: datetime | None


class FarmSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str
    display_name: str
    source_count: int
    observation_count: int


class FarmListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farms: list[FarmSummary]


class FlockSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str
    flock_id: str
    flock_type: str | None
    placement_date: date | None
    source_count: int
    observation_count: int
    sources: list[ObservationSource]


class FlockListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str
    flocks: list[FlockSummary]


class ObservationPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str
    flock_id: str
    source_id: str | None
    start_date: date | None
    end_date: date | None
    sort: str
    limit: int
    offset: int
    total_count: int
    observations: list[ObservationRecord]


@dataclass
class _Source:
    source_id: str
    label: str
    provenance: str
    synthetic: bool | None
    path: Path
    farm_id: str | None = None
    farm_name: str | None = None
    flock_id: str | None = None
    flock_type: str | None = None
    placement_date: date | None = None
    observation_count: int = 0
    first_recorded_at: datetime | None = None
    last_recorded_at: datetime | None = None

    def summary(self) -> ObservationSource:
        return ObservationSource(
            source_id=self.source_id,
            label=self.label,
            provenance=self.provenance,
            synthetic=self.synthetic,
            observation_count=self.observation_count,
            first_recorded_at=self.first_recorded_at,
            last_recorded_at=self.last_recorded_at,
        )


@dataclass
class _Flock:
    flock_id: str
    farm_id: str
    flock_type: str | None = None
    placement_date: date | None = None
    source_ids: set[str] = field(default_factory=set)
    observation_count: int = 0
    placement_date_conflict: bool = False


@dataclass
class _Farm:
    farm_id: str
    display_name: str
    source_ids: set[str] = field(default_factory=set)
    observation_count: int = 0
    flocks: dict[str, _Flock] = field(default_factory=dict)


class ObservationReader:
    def __init__(self, storage_root: Path) -> None:
        self.root = storage_root.expanduser().resolve()
        self.storage = LocalFileStorage(self.root)

    def list_farms(self) -> FarmListResponse:
        farms, _ = self._catalog()
        return FarmListResponse(
            farms=[
                FarmSummary(
                    farm_id=farm.farm_id,
                    display_name=farm.display_name,
                    source_count=len(farm.source_ids),
                    observation_count=farm.observation_count,
                )
                for farm in sorted(farms.values(), key=lambda item: item.farm_id)
            ]
        )

    def list_flocks(self, farm_id: str) -> FlockListResponse:
        _validate_identifier(farm_id)
        farms, sources = self._catalog()
        farm = farms.get(farm_id)
        if farm is None:
            raise UnknownFarm()
        return FlockListResponse(
            farm_id=farm_id,
            flocks=[
                FlockSummary(
                    farm_id=farm_id,
                    flock_id=flock.flock_id,
                    flock_type=flock.flock_type,
                    placement_date=flock.placement_date,
                    source_count=len(flock.source_ids),
                    observation_count=flock.observation_count,
                    sources=[
                        sources[source_id].summary()
                        for source_id in sorted(flock.source_ids)
                    ],
                )
                for flock in sorted(farm.flocks.values(), key=lambda item: item.flock_id)
            ],
        )

    def list_observations(
        self,
        farm_id: str,
        flock_id: str,
        *,
        source_id: str | None,
        start_date: date | None,
        end_date: date | None,
        limit: int,
        offset: int,
        sort: str,
    ) -> ObservationPage:
        _validate_identifier(farm_id)
        _validate_identifier(flock_id)
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ObservationQueryError()
        if not 1 <= limit <= 200 or not 0 <= offset <= MAX_PAGE_OFFSET:
            raise ObservationQueryError()
        if sort not in {"asc", "desc"}:
            raise ObservationQueryError()
        if source_id is not None and not SOURCE_ID_PATTERN.fullmatch(source_id):
            raise ObservationQueryError()

        farms, sources = self._catalog()
        farm = farms.get(farm_id)
        if farm is None:
            raise UnknownFarm()
        flock = farm.flocks.get(flock_id)
        if flock is None:
            if any(flock_id in other.flocks for other in farms.values()):
                raise FarmFlockMismatch()
            raise UnknownFlock()

        if source_id is not None:
            source = sources.get(source_id)
            if source is None:
                raise ObservationSourceNotFound()
            if source_id not in flock.source_ids:
                raise FarmFlockMismatch()
            selected_sources = [source]
        else:
            selected_sources = [sources[key] for key in sorted(flock.source_ids)]

        def matches(record: ObservationRecord) -> bool:
            recorded_date = record.recorded_at.date()
            return (
                (start_date is None or recorded_date >= start_date)
                and (end_date is None or recorded_date <= end_date)
            )

        total_count = 0
        for source in selected_sources:
            total_count += sum(1 for record in self._records(source) if matches(record))

        page_end = offset + limit
        matching_records = (
            record
            for source in selected_sources
            for record in self._records(source)
            if matches(record)
        )
        key = _record_sort_key
        if sort == "asc":
            page = heapq.nsmallest(page_end, matching_records, key=key)
        else:
            page = heapq.nlargest(page_end, matching_records, key=key)

        return ObservationPage(
            farm_id=farm_id,
            flock_id=flock_id,
            source_id=source_id,
            start_date=start_date,
            end_date=end_date,
            sort=sort,
            limit=limit,
            offset=offset,
            total_count=total_count,
            observations=page[offset:page_end],
        )

    def read_ingestion_batch(self, ingestion_id: str) -> list[ObservationRecord]:
        """Return every validated observation from one accepted ingestion."""
        try:
            canonical_id = str(uuid.UUID(ingestion_id))
        except (ValueError, AttributeError, TypeError):
            raise ObservationSourceNotFound() from None
        if canonical_id != ingestion_id:
            raise ObservationSourceNotFound()

        source_id = f"ingestion:{canonical_id}"
        source = self._discover_sources(canonical_id).get(source_id)
        if source is None:
            raise ObservationSourceNotFound()

        records = self._read_ingestion_records(source)
        return sorted(records, key=_record_sort_key)

    def read_ingestion_history(
        self,
        target_records: list[ObservationRecord],
    ) -> list[ObservationRecord]:
        """Return accepted, same-flock ingestion records useful before the target."""
        if not target_records:
            raise ObservationSourceUnavailable()
        target_source_ids = {record.source_id for record in target_records}
        identities = {(record.farm_id, record.flock_id) for record in target_records}
        record_ids = [record.record_id for record in target_records]
        if (
            len(target_source_ids) != 1
            or not next(iter(target_source_ids)).startswith("ingestion:")
            or len(identities) != 1
            or len(record_ids) != len(set(record_ids))
        ):
            raise ObservationSourceUnavailable()

        farm_id, flock_id = next(iter(identities))
        target_cutoff = max(
            record.recorded_at.astimezone(timezone.utc) for record in target_records
        )
        target_source_id = next(iter(target_source_ids))
        sources = self._discover_sources(include_synthetic_base=False)
        history: list[ObservationRecord] = []
        for source in sources.values():
            if source.source_id == target_source_id:
                continue
            for record in self._read_ingestion_records(source):
                if (
                    record.farm_id == farm_id
                    and record.flock_id == flock_id
                    and record.recorded_at.astimezone(timezone.utc) <= target_cutoff
                ):
                    history.append(record)
        return sorted(history, key=_record_sort_key)

    def _read_ingestion_records(self, source: _Source) -> list[ObservationRecord]:
        records = list(self._records(source))
        identities = {(record.farm_id, record.flock_id) for record in records}
        record_ids = [record.record_id for record in records]
        if len(identities) > 1 or len(record_ids) != len(set(record_ids)):
            raise ObservationSourceUnavailable()
        return records

    def _catalog(self) -> tuple[dict[str, _Farm], dict[str, _Source]]:
        sources = self._discover_sources()
        farms: dict[str, _Farm] = {}
        for source in sources.values():
            if source.farm_id is not None and source.flock_id is not None:
                farm = farms.setdefault(
                    source.farm_id,
                    _Farm(
                        farm_id=source.farm_id,
                        display_name=source.farm_name or source.farm_id,
                    ),
                )
                if source.farm_name:
                    farm.display_name = source.farm_name
                farm.source_ids.add(source.source_id)
                flock = farm.flocks.setdefault(
                    source.flock_id,
                    _Flock(
                        flock_id=source.flock_id,
                        farm_id=source.farm_id,
                        flock_type=source.flock_type,
                        placement_date=source.placement_date,
                    ),
                )
                flock.source_ids.add(source.source_id)

        try:
            for source in sources.values():
                for record in self._records(source):
                    if source.farm_id is not None and (
                        record.farm_id != source.farm_id
                        or record.flock_id != source.flock_id
                        or record.placement_date != source.placement_date
                    ):
                        raise ObservationSourceUnavailable()
                    farm = farms.setdefault(
                        record.farm_id,
                        _Farm(farm_id=record.farm_id, display_name=record.farm_id),
                    )
                    flock = farm.flocks.setdefault(
                        record.flock_id,
                        _Flock(
                            flock_id=record.flock_id,
                            farm_id=record.farm_id,
                            flock_type=source.flock_type,
                            placement_date=source.placement_date,
                        ),
                    )
                    farm.source_ids.add(source.source_id)
                    flock.source_ids.add(source.source_id)
                    if source.placement_date is None and not flock.placement_date_conflict:
                        if flock.placement_date is None:
                            flock.placement_date = record.placement_date
                        elif flock.placement_date != record.placement_date:
                            flock.placement_date = None
                            flock.placement_date_conflict = True
                    farm.observation_count += 1
                    flock.observation_count += 1
                    source.observation_count += 1
                    recorded_at = record.recorded_at
                    if (
                        source.first_recorded_at is None
                        or recorded_at < source.first_recorded_at
                    ):
                        source.first_recorded_at = recorded_at
                    if (
                        source.last_recorded_at is None
                        or recorded_at > source.last_recorded_at
                    ):
                        source.last_recorded_at = recorded_at
        except ObservationReadError:
            raise
        except (OSError, UnicodeError, csv.Error, ValueError, TypeError):
            logger.warning("Observation source could not be read")
            raise ObservationSourceUnavailable() from None
        return farms, sources

    def _discover_sources(
        self,
        ingestion_id: str | None = None,
        *,
        include_synthetic_base: bool = True,
    ) -> dict[str, _Source]:
        sources: dict[str, _Source] = {}
        base_path = self.root / "raw" / "layer_observations.csv"
        if ingestion_id is None and include_synthetic_base and base_path.exists():
            sources["synthetic-base"] = self._load_base_source(base_path)

        ingestion_root = self.root / "processed" / "ingestions"
        if ingestion_root.exists():
            metadata_paths = (
                [ingestion_root / ingestion_id / "metadata.json"]
                if ingestion_id is not None
                else sorted(ingestion_root.glob("*/metadata.json"))
            )
            for metadata_path in metadata_paths:
                if not metadata_path.exists():
                    if ingestion_id is not None and metadata_path.parent.exists():
                        raise ObservationSourceUnavailable()
                    continue
                folder_id = metadata_path.parent.name
                try:
                    canonical_id = str(uuid.UUID(folder_id))
                    if canonical_id != folder_id:
                        raise ValueError
                    relative_metadata = Path("ingestions") / folder_id / "metadata.json"
                    metadata = json.loads(
                        self.storage.read_bytes("processed", relative_metadata)
                    )
                    if not isinstance(metadata, dict):
                        raise ValueError
                    if metadata.get("ingestion_id") != folder_id:
                        raise ValueError
                    status = metadata.get("status")
                    if status == "rejected":
                        continue
                    if status != "accepted":
                        raise ValueError
                    validated_path = self.storage.resolve_path(
                        "processed",
                        Path("ingestions") / folder_id / "validated.csv",
                    )
                except (ValueError, OSError, UnicodeError, json.JSONDecodeError):
                    logger.warning("Accepted observation source metadata is invalid")
                    raise ObservationSourceUnavailable() from None
                sources[f"ingestion:{folder_id}"] = _Source(
                    source_id=f"ingestion:{folder_id}",
                    label=f"CSV import {folder_id[:8]} (source not verified)",
                    provenance="csv_import_unverified",
                    synthetic=None,
                    path=validated_path,
                )

        if not sources and ingestion_id is None:
            raise ObservationSourceUnavailable()
        return sources

    def _load_base_source(self, path: Path) -> _Source:
        try:
            resolved_path = path.resolve()
            resolved_path.relative_to(self.root)
            manifest = _read_json(self.root / "dataset_manifest.json")
            farm_config = _read_json(self.root / "configs" / "farm_config.json")
            flock_config = _read_json(self.root / "configs" / "flock_config.json")
            if (
                manifest.get("synthetic") is not True
                or farm_config.get("synthetic") is not True
                or flock_config.get("synthetic") is not True
                or manifest.get("farm_id") != farm_config.get("farm_id")
                or manifest.get("flock_id") != flock_config.get("flock_id")
                or farm_config.get("farm_id") != flock_config.get("farm_id")
            ):
                raise ValueError
            placement_date = date.fromisoformat(str(flock_config["placement_date"]))
            farm_name = farm_config.get("display_name")
            if not isinstance(farm_name, str) or not farm_name.strip():
                farm_name = str(farm_config["farm_id"])
            flock_type = flock_config.get("flock_type")
            if flock_type not in {"layer", "broiler"}:
                flock_type = None
        except (KeyError, OSError, UnicodeError, ValueError, TypeError):
            logger.warning("Configured synthetic observation source is invalid")
            raise ObservationSourceUnavailable() from None
        return _Source(
            source_id="synthetic-base",
            label="Synthetic demonstration dataset",
            provenance="synthetic_dataset",
            synthetic=True,
            path=resolved_path,
            farm_id=str(farm_config["farm_id"]),
            farm_name=farm_name,
            flock_id=str(flock_config["flock_id"]),
            flock_type=flock_type,
            placement_date=placement_date,
        )

    def _records(self, source: _Source):
        try:
            with source.path.open("r", encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file, strict=True)
                if reader.fieldnames != list(PRIMARY_COLUMNS):
                    raise ValueError
                for row in reader:
                    if None in row or any(value is None for value in row.values()):
                        raise ValueError
                    yield _parse_record(row, source)
        except ObservationReadError:
            raise
        except (OSError, UnicodeError, csv.Error, ValueError, TypeError):
            logger.warning("Observation source contains invalid records")
            raise ObservationSourceUnavailable() from None


def _read_json(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError
    return value


def _validate_identifier(value: str) -> None:
    if not IDENTIFIER_PATTERN.fullmatch(value):
        raise ObservationQueryError()


def _parse_record(row: dict[str, str], source: _Source) -> ObservationRecord:
    if not has_valid_observation_values(row):
        raise ValueError
    recorded_at = datetime.fromisoformat(row["recorded_at"].replace("Z", "+00:00"))
    if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
        raise ValueError
    values: dict[str, object] = {}
    for column in PRIMARY_COLUMNS:
        raw_value = row[column]
        if column in {"record_id", "farm_id", "flock_id"}:
            if not IDENTIFIER_PATTERN.fullmatch(raw_value):
                raise ValueError
            values[column] = raw_value
        elif column == "recorded_at":
            values[column] = recorded_at
        elif column == "placement_date":
            values[column] = date.fromisoformat(raw_value)
        elif column in INTEGER_COLUMNS:
            if not re.fullmatch(r"[+-]?\d+", raw_value.strip()):
                raise ValueError
            value = int(raw_value)
            if value < 0:
                raise ValueError
            values[column] = value
        else:
            value = float(raw_value)
            if not math.isfinite(value):
                raise ValueError
            values[column] = value

    values.update(
        source_id=source.source_id,
        provenance=source.provenance,
        synthetic=source.synthetic,
    )
    return ObservationRecord.model_validate(values)


def _record_sort_key(record: ObservationRecord) -> tuple[datetime, str, str]:
    return (
        record.recorded_at.astimezone(timezone.utc),
        record.source_id,
        record.record_id,
    )
