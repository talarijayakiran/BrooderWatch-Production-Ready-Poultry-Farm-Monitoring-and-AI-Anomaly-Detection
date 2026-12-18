"""File-backed orchestration for ingestion-scoped anomaly prediction runs."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import math
import threading
from typing import Literal
import uuid

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .anomaly_detection import MODEL_VERSION, ModelBundle, predict_anomalies, validate_feature_frame
from .csv_ingestion import PRIMARY_COLUMNS
from .farm_configuration import ConfigurationError, FarmConfigurationStore
from .feature_engineering import FEATURE_CONTRACT_VERSION, engineer_features
from .observations import (
    ObservationReadError,
    ObservationReader,
    ObservationRecord,
)
from .storage import LocalFileStorage

logger = logging.getLogger(__name__)


class PredictionRunError(Exception):
    status_code = 500
    detail = "Prediction run could not be processed"


class PredictionRunNotFound(PredictionRunError):
    status_code = 404
    detail = "Prediction run was not found"


class PredictionRunConflict(PredictionRunError):
    status_code = 409
    detail = "Idempotency key was already used for a different ingestion"


class PredictionRunUnavailable(PredictionRunError):
    status_code = 503
    detail = "Prediction run data is unavailable"


class PredictionResultsUnavailable(PredictionRunError):
    status_code = 409
    detail = "Prediction results are available only for completed runs"


class PredictionModelUnavailable(Exception):
    """The existing configured model bundle is unavailable."""


class UnsupportedFlockPrediction(Exception):
    """The current trained model does not support this flock type."""


class StoredPredictionRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    run_id: str
    ingestion_id: str
    farm_id: str
    flock_id: str
    target_source_id: str
    history_source_ids: list[str]
    status: Literal["pending", "running", "completed", "failed"]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    model_version: str
    feature_contract_version: str
    target_record_count: int = Field(ge=1)
    history_observation_count: int | None = Field(default=None, ge=0)
    prediction_count: int | None = Field(default=None, ge=0)
    farm_configuration: dict[str, object] | None
    flock_configuration: dict[str, object] | None
    failure: dict[str, str] | None
    requested_by_user_id: str
    idempotency_key: str

    @field_validator("created_at", "started_at", "completed_at")
    @classmethod
    def validate_timestamp_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Prediction run timestamps must include a UTC offset")
        return value

    @model_validator(mode="after")
    def validate_lifecycle_fields(self) -> "StoredPredictionRun":
        if self.status == "pending" and (self.started_at is not None or self.completed_at is not None):
            raise ValueError("Pending run timestamps are inconsistent")
        if self.status == "running" and (self.started_at is None or self.completed_at is not None):
            raise ValueError("Running run timestamps are inconsistent")
        if self.status == "completed" and (
            self.started_at is None
            or self.completed_at is None
            or self.prediction_count != self.target_record_count
            or self.history_observation_count is None
            or self.farm_configuration is None
            or self.flock_configuration is None
            or self.failure is not None
        ):
            raise ValueError("Completed run fields are inconsistent")
        if self.status == "failed" and (self.completed_at is None or self.failure is None):
            raise ValueError("Failed run fields are inconsistent")
        return self

class StoredPrediction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    record_id: str
    farm_id: str
    flock_id: str
    recorded_at: str
    is_anomaly: bool
    anomaly_label: Literal["normal", "anomaly"]
    anomaly_score: float = Field(allow_inf_nan=False)
    model_version: str

    @field_validator("recorded_at")
    @classmethod
    def validate_recorded_at(cls, value: str) -> str:
        try:
            timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Prediction timestamp must be ISO-8601") from exc
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("Prediction timestamp must include a UTC offset")
        return value

    @field_validator("anomaly_score")
    @classmethod
    def validate_finite_score(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Prediction score must be finite")
        return value

    @model_validator(mode="after")
    def validate_label_consistency(self) -> "StoredPrediction":
        if self.is_anomaly != (self.anomaly_label == "anomaly"):
            raise ValueError("Prediction label does not match its anomaly flag")
        return self


class StoredPredictionArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: str
    prediction_count: int = Field(ge=0)
    predictions: list[StoredPrediction]


class PredictionRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int
    run_id: str
    ingestion_id: str
    farm_id: str
    flock_id: str
    target_source_id: str
    history_source_ids: list[str]
    status: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    model_version: str
    feature_contract_version: str
    target_record_count: int
    history_observation_count: int | None
    prediction_count: int | None
    farm_configuration: dict[str, object] | None
    flock_configuration: dict[str, object] | None
    failure: dict[str, str] | None


class PredictionRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingestion_id: str = Field(min_length=36, max_length=36)

    @field_validator("ingestion_id")
    @classmethod
    def validate_ingestion_id(cls, value: str) -> str:
        try:
            canonical_id = str(uuid.UUID(value))
        except ValueError as exc:
            raise ValueError("ingestion_id must be a canonical UUID") from exc
        if canonical_id != value:
            raise ValueError("ingestion_id must be a canonical UUID")
        return value


class PredictionRunResultsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    prediction_count: int
    predictions: list[StoredPrediction]


@dataclass(frozen=True)
class PredictionRunStart:
    run: PredictionRunResponse
    created: bool


class PredictionRunService:
    def __init__(
        self,
        storage: LocalFileStorage,
        observation_reader: ObservationReader,
        configuration_store: FarmConfigurationStore,
        model_bundle_provider: Callable[[], ModelBundle],
    ) -> None:
        self.storage = storage
        self.observation_reader = observation_reader
        self.configuration_store = configuration_store
        self.model_bundle_provider = model_bundle_provider
        self._lock = threading.RLock()
        self._runs_relative = "prediction_runs"

    def start_run(
        self,
        *,
        ingestion_id: str,
        target_records: list[ObservationRecord],
        requested_by_user_id: str,
        idempotency_key: str,
    ) -> PredictionRunStart:
        if not target_records:
            raise ValueError("Accepted ingestion contains no observations")
        if not idempotency_key or len(idempotency_key) > 128 or idempotency_key.strip() != idempotency_key:
            raise ValueError("Idempotency key must be non-empty and at most 128 characters")

        source_ids = {record.source_id for record in target_records}
        identities = {(record.farm_id, record.flock_id) for record in target_records}
        expected_source = f"ingestion:{ingestion_id}"
        if source_ids != {expected_source} or len(identities) != 1:
            raise ValueError("Target ingestion identity is invalid")
        farm_id, flock_id = next(iter(identities))

        with self._lock:
            existing = self._find_idempotent_run(requested_by_user_id, idempotency_key)
            if existing is not None:
                if existing.ingestion_id != ingestion_id:
                    raise PredictionRunConflict()
                return PredictionRunStart(run=_public_run(existing), created=False)

            run_id = str(uuid.uuid4())
            now = _utc_now()
            record = StoredPredictionRun(
                schema_version=1,
                run_id=run_id,
                ingestion_id=ingestion_id,
                farm_id=farm_id,
                flock_id=flock_id,
                target_source_id=expected_source,
                history_source_ids=[],
                status="pending",
                created_at=now,
                started_at=None,
                completed_at=None,
                model_version=MODEL_VERSION,
                feature_contract_version=FEATURE_CONTRACT_VERSION,
                target_record_count=len(target_records),
                history_observation_count=None,
                prediction_count=None,
                farm_configuration=None,
                flock_configuration=None,
                failure=None,
                requested_by_user_id=requested_by_user_id,
                idempotency_key=idempotency_key,
            )
            self._write_run(record)
            record = record.model_copy(update={"status": "running", "started_at": _utc_now()})
            self._write_run(record)
            try:
                record = self._process_run(record, target_records)
            except Exception as exc:
                logger.warning("Prediction run failed (%s)", type(exc).__name__)
                record = record.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": _utc_now(),
                        "failure": _safe_failure(exc),
                    }
                )
                self._write_run(record)
            return PredictionRunStart(run=_public_run(record), created=True)

    def _process_run(
        self,
        record: StoredPredictionRun,
        target_records: list[ObservationRecord],
    ) -> StoredPredictionRun:
        farm_config, flock_config = self.configuration_store.load(
            record.farm_id,
            record.flock_id,
        )
        if flock_config.flock_type != "layer":
            raise UnsupportedFlockPrediction()
        history = self.observation_reader.read_ingestion_history(target_records)
        history = _exclude_exact_target_duplicates(history, target_records)
        combined = [*history, *target_records]
        combined.sort(key=_observation_order_key)

        observations = pd.DataFrame(
            [
                {
                    column: _observation_value(observation, column)
                    for column in PRIMARY_COLUMNS
                }
                for observation in combined
            ],
            columns=PRIMARY_COLUMNS,
        )
        features, report = engineer_features(
            observations,
            farm_config.model_dump(mode="json"),
            flock_config.model_dump(mode="json"),
        )
        validated_features = validate_feature_frame(features)
        bundle = self.model_bundle_provider()
        if bundle.metadata.get("model_version") != MODEL_VERSION:
            raise ValueError("Configured model version does not match the run contract")
        if report.get("feature_contract_version") != FEATURE_CONTRACT_VERSION:
            raise ValueError("Feature contract version does not match the run contract")
        predictions = predict_anomalies(bundle, validated_features)

        target_ids = [observation.record_id for observation in target_records]
        target_id_set = set(target_ids)
        predicted_ids = [str(prediction["record_id"]) for prediction in predictions]
        if len(predicted_ids) != len(set(predicted_ids)) or set(predicted_ids) != {
            observation.record_id for observation in combined
        }:
            raise ValueError("Model output did not match the complete feature input")
        target_predictions = [
            prediction
            for prediction in predictions
            if str(prediction["record_id"]) in target_id_set
        ]
        if (
            [str(prediction["record_id"]) for prediction in target_predictions] != target_ids
            or len(target_predictions) != len(target_records)
        ):
            raise ValueError("Target prediction identities do not match the ingestion")

        stored_predictions = [StoredPrediction.model_validate(item) for item in target_predictions]
        history_source_ids = sorted({observation.source_id for observation in history})
        updated = record.model_copy(
            update={
                "history_source_ids": history_source_ids,
                "history_observation_count": len(history),
                "model_version": str(bundle.metadata["model_version"]),
                "feature_contract_version": str(report["feature_contract_version"]),
                "farm_configuration": farm_config.model_dump(mode="json"),
                "flock_configuration": flock_config.model_dump(mode="json"),
            }
        )
        payload = {
            "run_id": record.run_id,
            "prediction_count": len(stored_predictions),
            "predictions": [item.model_dump(mode="json") for item in stored_predictions],
        }
        self.storage.atomic_write_bytes(
            "processed",
            self._run_path(record.run_id, "predictions.json"),
            _json_bytes(payload),
        )
        completed = updated.model_copy(
            update={
                "status": "completed",
                "completed_at": _utc_now(),
                "prediction_count": len(stored_predictions),
                "failure": None,
            }
        )
        self._write_run(completed)
        return completed

    def recover_incomplete_runs(self) -> int:
        """Mark interrupted pending/running runs failed without touching completed runs."""
        recovered = 0
        root = self.storage.resolve_path("processed", self._runs_relative)
        if not root.exists():
            return recovered
        with self._lock:
            for metadata_path in sorted(root.glob("*/metadata.json")):
                try:
                    run_id = metadata_path.parent.name
                    record = self._read_run(run_id)
                    if record.status not in {"pending", "running"}:
                        continue
                    failed = record.model_copy(
                        update={
                            "status": "failed",
                            "completed_at": _utc_now(),
                            "failure": {
                                "code": "interrupted",
                                "message": "Processing stopped before the run completed; start a new run to retry.",
                            },
                        }
                    )
                    self._write_run(failed)
                    recovered += 1
                except (PredictionRunError, OSError):
                    logger.warning("An incomplete prediction run could not be recovered")
        return recovered

    def get_run(self, run_id: str) -> PredictionRunResponse:
        record = self._load_and_verify(run_id)
        return _public_run(record)

    def list_runs_for_flock(
        self,
        farm_id: str,
        flock_id: str,
    ) -> list[PredictionRunResponse]:
        root = self.storage.resolve_path("processed", self._runs_relative)
        if not root.exists():
            return []
        records: list[StoredPredictionRun] = []
        for metadata_path in sorted(root.glob("*/metadata.json")):
            record = self._load_and_verify(metadata_path.parent.name)
            if record.farm_id == farm_id and record.flock_id == flock_id:
                records.append(record)
        records.sort(key=lambda item: (item.created_at, item.run_id), reverse=True)
        return [_public_run(record) for record in records]

    def get_latest_run_for_ingestion(self, ingestion_id: str) -> PredictionRunResponse:
        canonical_ingestion_id = _canonical_uuid(ingestion_id)
        root = self.storage.resolve_path("processed", self._runs_relative)
        if not root.exists():
            raise PredictionRunNotFound()
        records: list[StoredPredictionRun] = []
        for metadata_path in sorted(root.glob("*/metadata.json")):
            record = self._read_run(metadata_path.parent.name)
            if record.ingestion_id == canonical_ingestion_id:
                records.append(record)
        if not records:
            raise PredictionRunNotFound()
        latest = max(records, key=lambda item: (item.created_at, item.run_id))
        return _public_run(self._load_and_verify(latest.run_id))

    def get_predictions(self, run_id: str) -> PredictionRunResultsResponse:
        record = self._load_and_verify(run_id)
        if record.status != "completed":
            raise PredictionResultsUnavailable()
        try:
            artifact = StoredPredictionArtifact.model_validate(json.loads(
                self.storage.read_bytes("processed", self._run_path(run_id, "predictions.json"))
            ))
            if artifact.run_id != run_id:
                raise ValueError
            predictions = artifact.predictions
        except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError, ValidationError):
            raise PredictionRunUnavailable() from None

        try:
            target_records = self.observation_reader.read_ingestion_batch(record.ingestion_id)
        except ObservationReadError:
            raise PredictionRunUnavailable() from None
        expected_ids = [item.record_id for item in target_records]
        actual_ids = [item.record_id for item in predictions]
        if (
            len(expected_ids) != record.target_record_count
            or len(actual_ids) != record.prediction_count
            or actual_ids != expected_ids
            or artifact.prediction_count != len(predictions)
            or any(
                item.farm_id != record.farm_id
                or item.flock_id != record.flock_id
                or item.model_version != record.model_version
                or _timestamp_utc(item.recorded_at)
                != target.recorded_at.astimezone(timezone.utc)
                for item, target in zip(predictions, target_records)
            )
        ):
            raise PredictionRunUnavailable()
        return PredictionRunResultsResponse(
            run_id=run_id,
            prediction_count=len(predictions),
            predictions=predictions,
        )

    def _load_and_verify(self, run_id: str) -> StoredPredictionRun:
        canonical_id = _canonical_uuid(run_id)
        record = self._read_run(canonical_id)
        if record.run_id != canonical_id:
            raise PredictionRunUnavailable()
        try:
            target = self.observation_reader.read_ingestion_batch(record.ingestion_id)
        except ObservationReadError:
            raise PredictionRunUnavailable() from None
        if (
            not target
            or len(target) != record.target_record_count
            or {item.farm_id for item in target} != {record.farm_id}
            or {item.flock_id for item in target} != {record.flock_id}
            or {item.source_id for item in target} != {record.target_source_id}
        ):
            raise PredictionRunUnavailable()
        return record

    def _find_idempotent_run(
        self,
        requested_by_user_id: str,
        idempotency_key: str,
    ) -> StoredPredictionRun | None:
        root = self.storage.resolve_path("processed", self._runs_relative)
        if not root.exists():
            return None
        for metadata_path in sorted(root.glob("*/metadata.json")):
            run_id = metadata_path.parent.name
            record = self._read_run(run_id)
            if (
                record.requested_by_user_id == requested_by_user_id
                and record.idempotency_key == idempotency_key
            ):
                return record
        return None

    def _read_run(self, run_id: str) -> StoredPredictionRun:
        canonical_id = _canonical_uuid(run_id)
        try:
            value = json.loads(
                self.storage.read_bytes("processed", self._run_path(canonical_id, "metadata.json"))
            )
            record = StoredPredictionRun.model_validate(value)
            if (
                record.run_id != canonical_id
                or str(uuid.UUID(record.ingestion_id)) != record.ingestion_id
                or record.target_source_id != f"ingestion:{record.ingestion_id}"
            ):
                raise ValueError
        except FileNotFoundError:
            raise PredictionRunNotFound() from None
        except (OSError, UnicodeError, json.JSONDecodeError, ValidationError, TypeError, ValueError):
            raise PredictionRunUnavailable() from None
        return record

    def _write_run(self, record: StoredPredictionRun) -> None:
        self.storage.atomic_write_bytes(
            "processed",
            self._run_path(record.run_id, "metadata.json"),
            _json_bytes(record.model_dump(mode="json")),
        )

    def _run_path(self, run_id: str, filename: str) -> str:
        canonical_id = _canonical_uuid(run_id)
        return f"{self._runs_relative}/{canonical_id}/{filename}"


def _canonical_uuid(value: str) -> str:
    try:
        canonical = str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise PredictionRunNotFound() from None
    if canonical != value:
        raise PredictionRunNotFound()
    return canonical


def _observation_value(observation: ObservationRecord, column: str) -> object:
    value = getattr(observation, column)
    if column == "recorded_at":
        return value.astimezone(timezone.utc).isoformat()
    if column == "placement_date":
        return value.isoformat()
    return value


def _observation_order_key(
    observation: ObservationRecord,
) -> tuple[datetime, str, str]:
    return (
        observation.recorded_at.astimezone(timezone.utc),
        observation.source_id,
        observation.record_id,
    )


def _exclude_exact_target_duplicates(
    history: list[ObservationRecord],
    target_records: list[ObservationRecord],
) -> list[ObservationRecord]:
    """Keep target records authoritative while rejecting conflicting ID reuse."""
    target_by_id = {record.record_id: record for record in target_records}
    filtered_history: list[ObservationRecord] = []
    source_metadata = {"source_id", "provenance", "synthetic"}
    for record in history:
        target = target_by_id.get(record.record_id)
        if target is None:
            filtered_history.append(record)
            continue
        history_content = record.model_dump(exclude=source_metadata)
        target_content = target.model_dump(exclude=source_metadata)
        if history_content != target_content:
            raise ValueError(
                "Source history contains conflicting observation content for a target record_id"
            )
    return filtered_history


def _public_run(record: StoredPredictionRun) -> PredictionRunResponse:
    data = record.model_dump(mode="json")
    data.pop("requested_by_user_id", None)
    data.pop("idempotency_key", None)
    return PredictionRunResponse.model_validate(data)


def _safe_failure(exc: Exception) -> dict[str, str]:
    if isinstance(exc, UnsupportedFlockPrediction):
        return {
            "code": "unsupported_flock_type",
            "message": "The current anomaly prediction model supports layer flocks only.",
        }
    if isinstance(exc, ConfigurationError):
        return {
            "code": "configuration_invalid",
            "message": "Verified farm or flock configuration is missing or invalid.",
        }
    if isinstance(exc, PredictionModelUnavailable):
        return {"code": "model_unavailable", "message": "The configured anomaly model is unavailable."}
    if isinstance(exc, ObservationReadError):
        return {"code": "history_unavailable", "message": "Validated observation history is unavailable."}
    if isinstance(exc, ValueError):
        message = str(exc)
        if "feature" in message.lower() or "source" in message.lower() or "timestamp" in message.lower():
            return {"code": "invalid_feature_input", "message": "Observation history does not satisfy the feature contract."}
        return {"code": "invalid_prediction_input", "message": "The ingestion could not be processed by the prediction pipeline."}
    return {"code": "processing_failed", "message": "Prediction processing failed; start a new run to retry."}


def _timestamp_utc(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Prediction timestamp must include a UTC offset")
    return timestamp.astimezone(timezone.utc)


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)
