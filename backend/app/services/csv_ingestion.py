import csv
from dataclasses import dataclass
from datetime import date, datetime
import io
import json
import math
import re
import uuid

from .storage import LocalFileStorage

PRIMARY_COLUMNS = (
    "record_id",
    "farm_id",
    "flock_id",
    "recorded_at",
    "placement_date",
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

INTEGER_COLUMNS = frozenset(
    {
        "live_birds",
        "mortality_count",
        "sick_bird_count",
        "eggs_collected",
        "broken_eggs",
        "dirty_eggs",
    }
)
IDENTIFIER_COLUMNS = ("record_id", "farm_id", "flock_id")
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class CSVValidationResult:
    total_rows: int
    valid_rows: list[dict[str, str]]
    row_reasons: list[dict[str, int | str | None]]
    file_errors: list[str]
    warnings: list[str]
    farm_ids: tuple[str, ...] = ()

    @property
    def is_valid(self) -> bool:
        return not self.file_errors and not self.row_reasons

    def validation_payload(self) -> dict[str, object]:
        if self.is_valid:
            accepted_rows = self.total_rows
            rejected_rows = 0
            rejected_reasons: list[dict[str, int | str | None]] = []
        else:
            accepted_rows = 0
            rejected_rows = self.total_rows
            rejected_reasons = list(self.row_reasons)
            if self.file_errors:
                rejected_reasons.extend(
                    {
                        "row": row_number,
                        "field": None,
                        "code": "file_structure",
                        "message": "Row not accepted because the file structure is invalid",
                    }
                    for row_number in range(2, self.total_rows + 2)
                )
            elif self.valid_rows:
                invalid_rows = {reason["row"] for reason in self.row_reasons}
                rejected_reasons.extend(
                    {
                        "row": row_number,
                        "field": None,
                        "code": "batch_rejected",
                        "message": "Row passed field checks but was not accepted because another row failed",
                    }
                    for row_number in range(2, self.total_rows + 2)
                    if row_number not in invalid_rows
                )

        return {
            "total_rows": self.total_rows,
            "accepted_rows": accepted_rows,
            "rejected_rows": rejected_rows,
            "warning_count": len(self.warnings),
            "warnings": self.warnings,
            "policy_notes": [
                "All primary-schema fields are required and non-null because field-level nullability is not approved.",
                "Uploads are all-or-nothing; any file or row validation error rejects every observation in the batch.",
            ],
            "file_errors": self.file_errors,
            "rejected_row_reasons": rejected_reasons,
        }


def validate_csv(content: bytes) -> CSVValidationResult:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return _file_error_result("CSV must be UTF-8 encoded")

    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        rows = list(reader)
    except csv.Error:
        return _file_error_result("CSV structure is malformed")

    if not rows:
        return _file_error_result("CSV is empty or has no header")

    headers = rows[0]
    data_rows = rows[1:]
    total_rows = len(data_rows)
    discovered_farm_ids = _extract_farm_ids_from_csv_rows(headers, data_rows)
    file_errors: list[str] = []

    if len(headers) != len(set(headers)):
        file_errors.append("CSV contains duplicate column headers")
    missing_columns = [column for column in PRIMARY_COLUMNS if column not in headers]
    unexpected_columns = [column for column in headers if column not in PRIMARY_COLUMNS]
    if missing_columns:
        file_errors.append(f"CSV is missing required columns: {', '.join(missing_columns)}")
    if unexpected_columns:
        file_errors.append(f"CSV contains unsupported columns: {', '.join(unexpected_columns)}")
    if not missing_columns and not unexpected_columns and tuple(headers) != PRIMARY_COLUMNS:
        file_errors.append("CSV headers must match the required column order")
    if file_errors:
        return CSVValidationResult(
            total_rows=total_rows,
            valid_rows=[],
            row_reasons=[],
            file_errors=file_errors,
            warnings=[],
            farm_ids=discovered_farm_ids,
        )

    header_indexes = {name: index for index, name in enumerate(headers)}
    records: list[tuple[int, dict[str, str]]] = []
    reasons: list[dict[str, int | str | None]] = []
    for row_number, values in enumerate(data_rows, start=2):
        if len(values) != len(headers):
            reasons.append(
                _reason(
                    row_number,
                    None,
                    "column_count",
                    f"Expected {len(headers)} values but found {len(values)}",
                )
            )
            continue
        record = {column: values[header_indexes[column]] for column in PRIMARY_COLUMNS}
        records.append((row_number, record))

    _validate_identifiers(records, reasons)
    _validate_consistent_identity(records, reasons)
    _validate_record_values(records, reasons)
    _mark_duplicate_record_ids(records, reasons)

    invalid_rows = {reason["row"] for reason in reasons}
    valid_records = [
        record for row_number, record in records if row_number not in invalid_rows
    ]
    return CSVValidationResult(
        total_rows=total_rows,
        valid_rows=valid_records,
        row_reasons=reasons,
        file_errors=[],
        warnings=[],
        farm_ids=discovered_farm_ids,
    )


def persist_ingestion(
    storage: LocalFileStorage,
    original_filename: str,
    content: bytes,
    result: CSVValidationResult,
    *,
    uploaded_by_user_id: str | None = None,
) -> dict[str, object]:
    ingestion_id = str(uuid.uuid4())
    base = f"ingestions/{ingestion_id}"
    raw_name = f"{base}/original.csv"
    validated_name = f"{base}/validated.csv"
    metadata_name = f"{base}/metadata.json"
    validation_name = f"{base}/validation.json"
    validation = result.validation_payload()
    status = "accepted" if result.is_valid else "rejected"

    metadata: dict[str, object] = {
        "ingestion_id": ingestion_id,
        "status": status,
        "original_filename": _safe_display_filename(original_filename),
        "raw_filename": "original.csv",
        "validated_filename": "validated.csv",
        "validation_filename": "validation.json",
        "total_rows": validation["total_rows"],
        "accepted_rows": validation["accepted_rows"],
        "rejected_rows": validation["rejected_rows"],
        "warning_count": validation["warning_count"],
    }
    if result.farm_ids:
        metadata["farm_ids"] = list(result.farm_ids)
    if uploaded_by_user_id is not None:
        metadata["uploaded_by_user_id"] = uploaded_by_user_id
    artifacts = (
        ("uploads", raw_name, content),
        (
            "processed",
            validated_name,
            _serialize_rows(result.valid_rows if result.is_valid else []),
        ),
        (
            "processed",
            validation_name,
            json.dumps(validation, indent=2, ensure_ascii=False).encode("utf-8"),
        ),
        (
            "processed",
            metadata_name,
            json.dumps(metadata, indent=2, ensure_ascii=False).encode("utf-8"),
        ),
    )
    written: list[tuple[str, str]] = []
    try:
        for area, relative_path, artifact_content in artifacts:
            storage.write_bytes(area, relative_path, artifact_content)
            written.append((area, relative_path))
    except Exception as write_error:
        cleanup_errors: list[Exception] = []
        for area, relative_path in reversed(written):
            try:
                storage.delete_file(area, relative_path)
            except Exception as cleanup_error:
                cleanup_errors.append(cleanup_error)
        if cleanup_errors:
            raise ExceptionGroup(
                "Ingestion persistence failed and artifact cleanup was incomplete",
                [write_error, *cleanup_errors],
            )
        raise
    return {"metadata": metadata, "validation": validation}


def load_ingestion(storage: LocalFileStorage, ingestion_id: str) -> dict[str, object]:
    try:
        canonical_id = str(uuid.UUID(ingestion_id))
    except ValueError as exc:
        raise FileNotFoundError("Ingestion was not found") from exc
    base = f"ingestions/{canonical_id}"
    metadata = json.loads(storage.read_bytes("processed", f"{base}/metadata.json"))
    validation = json.loads(storage.read_bytes("processed", f"{base}/validation.json"))
    return {"metadata": metadata, "validation": validation}


def extract_ingestion_farm_ids(
    storage: LocalFileStorage,
    ingestion_id: str,
    metadata: dict[str, object],
) -> tuple[str, ...]:
    raw_farm_ids = metadata.get("farm_ids")
    if isinstance(raw_farm_ids, list) and all(
        isinstance(item, str) and item.strip() for item in raw_farm_ids
    ):
        return tuple(sorted(set(raw_farm_ids)))

    canonical_id = str(uuid.UUID(ingestion_id))
    for area, filename in (
        ("processed", f"ingestions/{canonical_id}/validated.csv"),
        ("uploads", f"ingestions/{canonical_id}/original.csv"),
    ):
        try:
            content = storage.read_bytes(area, filename)
            text = content.decode("utf-8-sig")
            rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
        except (FileNotFoundError, UnicodeDecodeError, csv.Error):
            continue
        if rows:
            farm_ids = _extract_farm_ids_from_csv_rows(rows[0], rows[1:])
            if farm_ids:
                return farm_ids
    return ()


def _extract_farm_ids_from_csv_rows(
    headers: list[str],
    data_rows: list[list[str]],
) -> tuple[str, ...]:
    farm_indexes = [
        index for index, column in enumerate(headers) if column == "farm_id"
    ]
    if not farm_indexes:
        return ()
    farm_ids: set[str] = set()
    for row in data_rows:
        for index in farm_indexes:
            if index < len(row):
                value = row[index].strip()
                if value:
                    farm_ids.add(value)
    return tuple(sorted(farm_ids))


def _file_error_result(message: str) -> CSVValidationResult:
    return CSVValidationResult(
        total_rows=0,
        valid_rows=[],
        row_reasons=[],
        file_errors=[message],
        warnings=[],
    )


def _reason(
    row: int,
    field: str | None,
    code: str,
    message: str,
) -> dict[str, int | str | None]:
    return {"row": row, "field": field, "code": code, "message": message}


def _validate_identifiers(
    records: list[tuple[int, dict[str, str]]],
    reasons: list[dict[str, int | str | None]],
) -> None:
    for row_number, record in records:
        for field in IDENTIFIER_COLUMNS:
            value = record[field]
            if not value:
                reasons.append(_reason(row_number, field, "required", "Value is required"))
            elif not IDENTIFIER_PATTERN.fullmatch(value):
                reasons.append(
                    _reason(
                        row_number,
                        field,
                        "invalid_identifier",
                        "Identifier must use 1-128 ASCII letters, digits, dot, underscore, colon, or hyphen",
                    )
                )


def _validate_consistent_identity(
    records: list[tuple[int, dict[str, str]]],
    reasons: list[dict[str, int | str | None]],
) -> None:
    for field in ("farm_id", "flock_id"):
        expected = next(
            (record[field] for _, record in records if record[field]),
            None,
        )
        if expected is None:
            continue
        for row_number, record in records:
            if record[field] and record[field] != expected:
                reasons.append(
                    _reason(
                        row_number,
                        field,
                        "inconsistent_identity",
                        f"All rows in one upload must use the same {field}",
                    )
                )


def _validate_record_values(
    records: list[tuple[int, dict[str, str]]],
    reasons: list[dict[str, int | str | None]],
) -> None:
    for row_number, record in records:
        parsed: dict[str, float] = {}
        for field in PRIMARY_COLUMNS:
            if field in IDENTIFIER_COLUMNS:
                continue
            value = record[field]
            if not value.strip():
                reasons.append(_reason(row_number, field, "required", "Value is required"))
                continue

            if field == "recorded_at":
                try:
                    timestamp = datetime.fromisoformat(value)
                except ValueError:
                    reasons.append(
                        _reason(row_number, field, "invalid_timestamp", "Expected an ISO-8601 timestamp")
                    )
                    continue
                if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                    reasons.append(
                        _reason(row_number, field, "timezone_required", "Timestamp must include a UTC offset")
                    )
                parsed[field] = float(timestamp.date().toordinal())
                continue

            if field == "placement_date":
                if not DATE_PATTERN.fullmatch(value):
                    reasons.append(
                        _reason(row_number, field, "invalid_date", "Expected a YYYY-MM-DD date")
                    )
                    continue
                try:
                    placement = date.fromisoformat(value)
                except ValueError:
                    reasons.append(
                        _reason(row_number, field, "invalid_date", "Date is not valid")
                    )
                    continue
                parsed[field] = float(placement.toordinal())
                continue

            if field in INTEGER_COLUMNS:
                if not re.fullmatch(r"[+-]?\d+", value.strip()):
                    reasons.append(
                        _reason(row_number, field, "invalid_integer", "Expected a whole-number count")
                    )
                    continue
                numeric = int(value)
                if numeric < 0:
                    reasons.append(
                        _reason(row_number, field, "negative_value", "Counts and quantities must be non-negative")
                    )
                    continue
                parsed[field] = float(numeric)
                continue

            try:
                numeric = float(value)
            except ValueError:
                reasons.append(
                    _reason(row_number, field, "invalid_number", "Expected a numeric value")
                )
                continue
            if not math.isfinite(numeric):
                reasons.append(
                    _reason(row_number, field, "non_finite", "Value must be finite")
                )
                continue
            if field == "activity_level" and not 0 <= numeric <= 1:
                reasons.append(
                    _reason(
                        row_number,
                        field,
                        "physical_bound",
                        "Activity level must be between 0 and 1 inclusive",
                    )
                )
                continue
            if field.endswith("_temp_c"):
                if numeric < -273.15:
                    reasons.append(
                        _reason(row_number, field, "physical_bound", "Temperature cannot be below absolute zero")
                    )
                    continue
            elif numeric < 0:
                reasons.append(
                    _reason(row_number, field, "negative_value", "Measurements must be non-negative")
                )
                continue
            if field in {"indoor_humidity_avg_pct", "indoor_humidity_max_pct", "outdoor_humidity_pct"}:
                if numeric > 100:
                    reasons.append(
                        _reason(row_number, field, "physical_bound", "Relative humidity must be at most 100 percent")
                    )
                    continue
            parsed[field] = numeric

        if "recorded_at" in parsed and "placement_date" in parsed:
            timestamp = datetime.fromisoformat(record["recorded_at"])
            if timestamp.date().toordinal() < parsed["placement_date"]:
                reasons.append(
                    _reason(
                        row_number,
                        "recorded_at",
                        "before_placement",
                        "Observation timestamp cannot precede placement date",
                    )
                )

        _validate_relationship(
            row_number,
            "indoor_temp_avg_c",
            "indoor_temp_max_c",
            "Indoor maximum temperature cannot be below its average",
            parsed,
            reasons,
        )
        _validate_relationship(
            row_number,
            "indoor_humidity_avg_pct",
            "indoor_humidity_max_pct",
            "Indoor maximum humidity cannot be below its average",
            parsed,
            reasons,
        )
        for subset in ("broken_eggs", "dirty_eggs"):
            if (
                subset in parsed
                and "eggs_collected" in parsed
                and parsed[subset] > parsed["eggs_collected"]
            ):
                reasons.append(
                    _reason(
                        row_number,
                        subset,
                        "contradictory_count",
                        f"{subset} cannot exceed eggs_collected",
                    )
                )
        for count_field in ("sick_bird_count", "mortality_count"):
            if (
                count_field in parsed
                and "live_birds" in parsed
                and parsed[count_field] > parsed["live_birds"]
            ):
                reasons.append(
                    _reason(
                        row_number,
                        count_field,
                        "count_exceeds_live_birds",
                        f"{count_field} cannot exceed live_birds for the observation",
                    )
                )
        if "average_egg_weight_g" in parsed and parsed["average_egg_weight_g"] <= 0:
            reasons.append(
                _reason(
                    row_number,
                    "average_egg_weight_g",
                    "physical_bound",
                    "Average egg weight must be greater than zero",
                )
            )


def has_valid_observation_values(record: dict[str, str]) -> bool:
    reasons: list[dict[str, int | str | None]] = []
    _validate_record_values([(2, record)], reasons)
    return not reasons


def _validate_relationship(
    row_number: int,
    left: str,
    right: str,
    message: str,
    parsed: dict[str, float],
    reasons: list[dict[str, int | str | None]],
) -> None:
    if left in parsed and right in parsed and parsed[right] < parsed[left]:
        reasons.append(_reason(row_number, right, "contradictory_measurement", message))


def _mark_duplicate_record_ids(
    records: list[tuple[int, dict[str, str]]],
    reasons: list[dict[str, int | str | None]],
) -> None:
    rows_by_id: dict[str, list[int]] = {}
    for row_number, record in records:
        record_id = record["record_id"]
        if record_id:
            rows_by_id.setdefault(record_id, []).append(row_number)
    for record_id, row_numbers in rows_by_id.items():
        if len(row_numbers) > 1:
            for row_number in row_numbers:
                reasons.append(
                    _reason(
                        row_number,
                        "record_id",
                        "duplicate_record_id",
                        "record_id must be unique within the uploaded file",
                    )
                )


def _serialize_rows(records: list[dict[str, str]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=PRIMARY_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue().encode("utf-8")


def _safe_display_filename(filename: str) -> str:
    return filename.replace("\\", "/").rsplit("/", 1)[-1][:255]
