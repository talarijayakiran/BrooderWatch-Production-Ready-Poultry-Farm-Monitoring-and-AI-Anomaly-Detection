from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import threading
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .investigation import InvestigationResponse
from .storage import LocalFileStorage

logger = logging.getLogger(__name__)
WORKFLOW_STATE_PATH = "response_workflow.json"


class ResponseWorkflowError(Exception):
    status_code = 503
    detail = "Response workflow records are unavailable"


class ResponseWorkflowConflict(ResponseWorkflowError):
    status_code = 409
    detail = "The requested workflow transition is not valid"


class WorkflowFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=240)


class InvestigationRequestMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_record_ids: list[str]
    investigation_record_ids: list[str]
    anomaly_record_ids: list[str]
    history_source_ids: list[str]


class InvestigationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    investigation_id: str
    prediction_run_id: str
    ingestion_id: str
    farm_id: str
    flock_id: str
    requested_by_user_id: str
    request_metadata: InvestigationRequestMetadata
    status: Literal[
        "pending",
        "running",
        "completed",
        "insufficient_evidence",
        "failed",
    ]
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    response: InvestigationResponse | None = None
    failure: WorkflowFailure | None = None

    @field_validator("investigation_id", "prediction_run_id", "ingestion_id")
    @classmethod
    def require_canonical_uuid(cls, value: str) -> str:
        try:
            canonical = str(uuid.UUID(value))
        except (ValueError, AttributeError) as exc:
            raise ValueError("identifier must be a canonical UUID") from exc
        if value != canonical:
            raise ValueError("identifier must be a canonical UUID")
        return value


class IncidentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    incident_id: str
    farm_id: str
    flock_id: str
    prediction_run_id: str
    investigation_id: str
    finding_index: int = Field(ge=0)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1200)
    evidence_ids: list[str] = Field(min_length=1, max_length=40)
    severity: Literal["unclassified"] = "unclassified"
    status: Literal["open", "acknowledged", "resolved"] = "open"
    created_at: datetime
    updated_at: datetime
    created_by_user_id: str
    assigned_user_id: str | None = None

    @field_validator("incident_id", "prediction_run_id", "investigation_id")
    @classmethod
    def require_canonical_uuid(cls, value: str) -> str:
        try:
            canonical = str(uuid.UUID(value))
        except (ValueError, AttributeError) as exc:
            raise ValueError("identifier must be a canonical UUID") from exc
        if value != canonical:
            raise ValueError("identifier must be a canonical UUID")
        return value


class NotificationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    notification_id: str
    user_id: str
    farm_id: str
    kind: Literal["investigation_outcome", "incident_created"]
    title: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=240)
    resource_type: Literal["investigation", "incident"]
    resource_id: str
    created_at: datetime
    read_at: datetime | None = None


class AuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    event_id: str
    farm_id: str
    actor_user_id: str
    action: str = Field(min_length=1, max_length=80)
    resource_type: str = Field(min_length=1, max_length=40)
    resource_id: str
    occurred_at: datetime
    details: dict[str, str] = Field(default_factory=dict, max_length=12)


class ResponseWorkflowState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    investigations: list[InvestigationRecord] = Field(default_factory=list)
    incidents: list[IncidentRecord] = Field(default_factory=list)
    notifications: list[NotificationRecord] = Field(default_factory=list)
    audit_events: list[AuditRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_records_and_response_identity(self) -> ResponseWorkflowState:
        identity_fields = (
            (self.investigations, "investigation_id"),
            (self.incidents, "incident_id"),
            (self.notifications, "notification_id"),
            (self.audit_events, "event_id"),
        )
        for records, field_name in identity_fields:
            values = [getattr(record, field_name) for record in records]
            if len(values) != len(set(values)):
                raise ValueError("workflow record identifiers must be unique")
        for record in self.investigations:
            if record.response is not None and (
                record.response.investigation_id != record.investigation_id
                or record.response.farm_id != record.farm_id
                or record.response.flock_id != record.flock_id
            ):
                raise ValueError("investigation response identity is inconsistent")
        return self


class CreateIncidentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    investigation_id: str = Field(min_length=36, max_length=36)
    finding_index: int = Field(ge=0)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1200)

    @field_validator("investigation_id")
    @classmethod
    def valid_investigation_id(cls, value: str) -> str:
        try:
            canonical = str(uuid.UUID(value))
        except ValueError as exc:
            raise ValueError("investigation_id must be a canonical UUID") from exc
        if value != canonical:
            raise ValueError("investigation_id must be a canonical UUID")
        return value


class UpdateIncidentStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "acknowledged", "resolved"]


class ResponseWorkflowStore:
    """Single-process atomic JSON persistence for response workflow records."""

    def __init__(self, storage: LocalFileStorage) -> None:
        self.storage = storage
        self._lock = threading.RLock()

    def _read_unlocked(self) -> ResponseWorkflowState:
        try:
            raw = self.storage.read_bytes("processed", WORKFLOW_STATE_PATH)
        except FileNotFoundError:
            return ResponseWorkflowState()
        try:
            value = json.loads(raw)
            return ResponseWorkflowState.model_validate(value)
        except (UnicodeError, json.JSONDecodeError, TypeError, ValueError, ValidationError):
            logger.warning("Response workflow state is invalid")
            raise ResponseWorkflowError() from None

    def _write_unlocked(self, state: ResponseWorkflowState) -> None:
        try:
            content = json.dumps(
                state.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            ).encode("utf-8")
            self.storage.atomic_write_bytes("processed", WORKFLOW_STATE_PATH, content)
        except (OSError, TypeError, ValueError):
            logger.warning("Response workflow state could not be persisted")
            raise ResponseWorkflowError() from None

    @staticmethod
    def _audit(
        *,
        farm_id: str,
        actor_user_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        details: dict[str, str] | None = None,
        event_id: str | None = None,
    ) -> AuditRecord:
        return AuditRecord(
            event_id=event_id or str(uuid.uuid4()),
            farm_id=farm_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            occurred_at=datetime.now(timezone.utc),
            details=details or {},
        )

    @staticmethod
    def _notify(
        *,
        state: ResponseWorkflowState,
        recipient_user_ids: list[str],
        farm_id: str,
        kind: Literal["investigation_outcome", "incident_created"],
        title: str,
        message: str,
        resource_type: Literal["investigation", "incident"],
        resource_id: str,
    ) -> None:
        now = datetime.now(timezone.utc)
        for user_id in sorted(set(recipient_user_ids)):
            state.notifications.append(
                NotificationRecord(
                    notification_id=str(uuid.uuid4()),
                    user_id=user_id,
                    farm_id=farm_id,
                    kind=kind,
                    title=title,
                    message=message,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    created_at=now,
                )
            )

    def begin_investigation(self, record: InvestigationRecord) -> InvestigationRecord:
        with self._lock:
            state = self._read_unlocked()
            if any(item.investigation_id == record.investigation_id for item in state.investigations):
                raise ResponseWorkflowConflict()
            state.investigations.append(record)
            state.audit_events.append(
                self._audit(
                    farm_id=record.farm_id,
                    actor_user_id=record.requested_by_user_id,
                    action="investigation.created",
                    resource_type="investigation",
                    resource_id=record.investigation_id,
                    details={"prediction_run_id": record.prediction_run_id},
                )
            )
            self._write_unlocked(state)
            return record

    def mark_investigation_running(self, investigation_id: str) -> InvestigationRecord:
        with self._lock:
            state = self._read_unlocked()
            index = next(
                (i for i, item in enumerate(state.investigations) if item.investigation_id == investigation_id),
                None,
            )
            if index is None:
                raise ResponseWorkflowError()
            current = state.investigations[index]
            if current.status != "pending":
                raise ResponseWorkflowConflict()
            updated = current.model_copy(
                update={"status": "running", "started_at": datetime.now(timezone.utc)}
            )
            state.investigations[index] = updated
            self._write_unlocked(state)
            return updated

    def finish_investigation(
        self,
        investigation_id: str,
        response: InvestigationResponse,
        recipient_user_ids: list[str],
    ) -> InvestigationRecord:
        with self._lock:
            state = self._read_unlocked()
            index = next(
                (i for i, item in enumerate(state.investigations) if item.investigation_id == investigation_id),
                None,
            )
            if index is None:
                raise ResponseWorkflowError()
            current = state.investigations[index]
            if current.status != "running":
                raise ResponseWorkflowConflict()
            if (
                response.investigation_id != current.investigation_id
                or response.farm_id != current.farm_id
                or response.flock_id != current.flock_id
            ):
                raise ResponseWorkflowError()
            updated = current.model_copy(
                update={
                    "status": response.status,
                    "completed_at": datetime.now(timezone.utc),
                    "response": response,
                    "failure": None,
                }
            )
            state.investigations[index] = updated
            state.audit_events.append(
                self._audit(
                    farm_id=current.farm_id,
                    actor_user_id=current.requested_by_user_id,
                    action=f"investigation.{response.status}",
                    resource_type="investigation",
                    resource_id=investigation_id,
                    details={"prediction_run_id": current.prediction_run_id},
                )
            )
            self._notify(
                state=state,
                recipient_user_ids=recipient_user_ids,
                farm_id=current.farm_id,
                kind="investigation_outcome",
                title="Investigation outcome available",
                message=f"An investigation for flock {current.flock_id} is {response.status.replace('_', ' ')}.",
                resource_type="investigation",
                resource_id=investigation_id,
            )
            self._write_unlocked(state)
            return updated

    def fail_investigation(
        self,
        investigation_id: str,
        failure: WorkflowFailure,
        recipient_user_ids: list[str],
    ) -> InvestigationRecord:
        with self._lock:
            state = self._read_unlocked()
            index = next(
                (i for i, item in enumerate(state.investigations) if item.investigation_id == investigation_id),
                None,
            )
            if index is None:
                raise ResponseWorkflowError()
            current = state.investigations[index]
            if current.status not in {"pending", "running"}:
                raise ResponseWorkflowConflict()
            updated = current.model_copy(
                update={
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc),
                    "response": None,
                    "failure": failure,
                }
            )
            state.investigations[index] = updated
            state.audit_events.append(
                self._audit(
                    farm_id=current.farm_id,
                    actor_user_id=current.requested_by_user_id,
                    action="investigation.failed",
                    resource_type="investigation",
                    resource_id=investigation_id,
                    details={"failure_code": failure.code},
                )
            )
            self._notify(
                state=state,
                recipient_user_ids=recipient_user_ids,
                farm_id=current.farm_id,
                kind="investigation_outcome",
                title="Investigation could not be completed",
                message=f"An investigation for flock {current.flock_id} failed. {failure.message}",
                resource_type="investigation",
                resource_id=investigation_id,
            )
            self._write_unlocked(state)
            return updated

    def recover_incomplete_investigations(self) -> int:
        with self._lock:
            state = self._read_unlocked()
            recovered = 0
            for index, current in enumerate(state.investigations):
                if current.status not in {"pending", "running"}:
                    continue
                updated = current.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc),
                        "failure": WorkflowFailure(
                            code="interrupted",
                            message="Processing stopped before the investigation completed.",
                        ),
                    }
                )
                state.investigations[index] = updated
                state.audit_events.append(
                    self._audit(
                        farm_id=current.farm_id,
                        actor_user_id=current.requested_by_user_id,
                        action="investigation.interrupted",
                        resource_type="investigation",
                        resource_id=current.investigation_id,
                        details={"prediction_run_id": current.prediction_run_id},
                    )
                )
                recovered += 1
            if recovered:
                self._write_unlocked(state)
            return recovered

    def get_investigation(self, investigation_id: str) -> InvestigationRecord | None:
        with self._lock:
            state = self._read_unlocked()
            return next(
                (item for item in state.investigations if item.investigation_id == investigation_id),
                None,
            )

    def list_investigations(
        self,
        farm_id: str,
        flock_id: str | None = None,
        *,
        limit: int = 100,
    ) -> list[InvestigationRecord]:
        with self._lock:
            state = self._read_unlocked()
            rows = [
                item for item in state.investigations
                if item.farm_id == farm_id and (flock_id is None or item.flock_id == flock_id)
            ]
            return sorted(rows, key=lambda item: (item.created_at, item.investigation_id), reverse=True)[:limit]

    def create_incident(
        self,
        incident: IncidentRecord,
        recipient_user_ids: list[str],
    ) -> IncidentRecord:
        with self._lock:
            state = self._read_unlocked()
            if any(item.incident_id == incident.incident_id for item in state.incidents):
                raise ResponseWorkflowConflict()
            state.incidents.append(incident)
            state.audit_events.append(
                self._audit(
                    farm_id=incident.farm_id,
                    actor_user_id=incident.created_by_user_id,
                    action="incident.created",
                    resource_type="incident",
                    resource_id=incident.incident_id,
                    details={"investigation_id": incident.investigation_id},
                )
            )
            self._notify(
                state=state,
                recipient_user_ids=recipient_user_ids,
                farm_id=incident.farm_id,
                kind="incident_created",
                title="Incident opened",
                message=f"An incident was opened for flock {incident.flock_id}.",
                resource_type="incident",
                resource_id=incident.incident_id,
            )
            self._write_unlocked(state)
            return incident

    def get_incident(self, incident_id: str) -> IncidentRecord | None:
        with self._lock:
            state = self._read_unlocked()
            return next((item for item in state.incidents if item.incident_id == incident_id), None)

    def list_incidents(self, farm_id: str, *, limit: int = 100) -> list[IncidentRecord]:
        with self._lock:
            state = self._read_unlocked()
            rows = [item for item in state.incidents if item.farm_id == farm_id]
            return sorted(rows, key=lambda item: (item.updated_at, item.incident_id), reverse=True)[:limit]

    def update_incident_status(
        self,
        incident_id: str,
        status: Literal["open", "acknowledged", "resolved"],
        actor_user_id: str,
    ) -> IncidentRecord | None:
        with self._lock:
            state = self._read_unlocked()
            index = next((i for i, item in enumerate(state.incidents) if item.incident_id == incident_id), None)
            if index is None:
                return None
            current = state.incidents[index]
            if status == current.status:
                return current
            allowed = {
                "open": {"acknowledged", "resolved"},
                "acknowledged": {"resolved"},
                "resolved": set(),
            }
            if status not in allowed[current.status]:
                raise ResponseWorkflowConflict()
            updated = current.model_copy(
                update={"status": status, "updated_at": datetime.now(timezone.utc)}
            )
            state.incidents[index] = updated
            state.audit_events.append(
                self._audit(
                    farm_id=current.farm_id,
                    actor_user_id=actor_user_id,
                    action="incident.status_changed",
                    resource_type="incident",
                    resource_id=incident_id,
                    details={"from": current.status, "to": status},
                )
            )
            self._write_unlocked(state)
            return updated

    def list_notifications(
        self,
        user_id: str,
        authorized_farm_ids: set[str],
        *,
        limit: int = 100,
    ) -> list[NotificationRecord]:
        with self._lock:
            state = self._read_unlocked()
            rows = [
                item for item in state.notifications
                if item.user_id == user_id and item.farm_id in authorized_farm_ids
            ]
            return sorted(rows, key=lambda item: (item.created_at, item.notification_id), reverse=True)[:limit]

    def mark_notification_read(
        self,
        notification_id: str,
        user_id: str,
        authorized_farm_ids: set[str],
    ) -> NotificationRecord | None:
        with self._lock:
            state = self._read_unlocked()
            index = next(
                (
                    i for i, item in enumerate(state.notifications)
                    if item.notification_id == notification_id
                    and item.user_id == user_id
                    and item.farm_id in authorized_farm_ids
                ),
                None,
            )
            if index is None:
                return None
            current = state.notifications[index]
            if current.read_at is not None:
                return current
            updated = current.model_copy(update={"read_at": datetime.now(timezone.utc)})
            state.notifications[index] = updated
            state.audit_events.append(
                self._audit(
                    farm_id=current.farm_id,
                    actor_user_id=user_id,
                    action="notification.read",
                    resource_type="notification",
                    resource_id=notification_id,
                )
            )
            self._write_unlocked(state)
            return updated

    def record_audit_once(self, event: AuditRecord) -> None:
        with self._lock:
            state = self._read_unlocked()
            if any(item.event_id == event.event_id for item in state.audit_events):
                return
            state.audit_events.append(event)
            self._write_unlocked(state)

    def list_audit_events(self, farm_id: str, *, limit: int = 100) -> list[AuditRecord]:
        with self._lock:
            state = self._read_unlocked()
            rows = [item for item in state.audit_events if item.farm_id == farm_id]
            return sorted(rows, key=lambda item: (item.occurred_at, item.event_id), reverse=True)[:limit]
