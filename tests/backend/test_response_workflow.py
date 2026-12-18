import json
import uuid
from datetime import datetime, timezone

import pytest

from backend.app.services.investigation import (
    EvidenceItem,
    GeneratedCheck,
    GeneratedHypothesis,
    InvestigationResponse,
    assess_risk,
)
from backend.app.services.response_workflow import (
    AuditRecord,
    IncidentRecord,
    InvestigationRecord,
    InvestigationRequestMetadata,
    ResponseWorkflowConflict,
    ResponseWorkflowError,
    ResponseWorkflowStore,
    WorkflowFailure,
)
from backend.app.services.storage import LocalFileStorage


def response(investigation_id: str) -> InvestigationResponse:
    evidence_id = "recent:record-1:indoor_temp_avg_c"
    return InvestigationResponse(
        investigation_id=investigation_id,
        farm_id="FARM-001",
        flock_id="FLOCK-001",
        investigated_at=datetime.now(timezone.utc),
        status="completed",
        evidence_provenance="user_supplied_observations",
        summary="The recorded temperature differs from prior observations.",
        summary_evidence_ids=[evidence_id],
        observed_abnormal_conditions=[],
        evidence=[EvidenceItem(
            evidence_id=evidence_id,
            record_id="record-1",
            recorded_at=datetime.now(timezone.utc),
            measurement="indoor_temp_avg_c",
            value=30.0,
            unit="degC",
            source="recent",
        )],
        historical_comparisons=[],
        hypotheses=[GeneratedHypothesis(
            category="environmental",
            statement="The recorded environment may differ from the historical pattern.",
            evidence_ids=[evidence_id],
        )],
        recommended_checks=[GeneratedCheck(
            instruction="Compare this record with the source log.",
            evidence_ids=[evidence_id],
        )],
        data_quality_warnings=[],
        unknowns=["No farm-specific threshold is configured."],
        limitations=["This is not a diagnosis."],
        risk_assessment=assess_risk(),
        model_provider="test",
        model_name="test-model",
    )


def pending_record() -> InvestigationRecord:
    now = datetime.now(timezone.utc)
    return InvestigationRecord(
        investigation_id=str(uuid.uuid4()),
        prediction_run_id=str(uuid.uuid4()),
        ingestion_id=str(uuid.uuid4()),
        farm_id="FARM-001",
        flock_id="FLOCK-001",
        requested_by_user_id="user-1",
        request_metadata=InvestigationRequestMetadata(
            target_record_ids=["record-1"],
            investigation_record_ids=["record-1"],
            anomaly_record_ids=["record-1"],
            history_source_ids=[],
        ),
        status="pending",
        created_at=now,
    )


def test_investigation_lifecycle_persists_evidence_notifications_and_audit(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    store = ResponseWorkflowStore(storage)
    record = pending_record()

    store.begin_investigation(record)
    running = store.mark_investigation_running(record.investigation_id)
    finished = store.finish_investigation(
        record.investigation_id,
        response(record.investigation_id),
        ["user-1", "user-2"],
    )

    assert running.status == "running"
    assert finished.status == "completed"
    assert finished.response is not None
    assert finished.response.evidence[0].record_id == "record-1"
    assert len(store.list_investigations("FARM-001", "FLOCK-001")) == 1
    assert len(store.list_notifications("user-1", {"FARM-001"})) == 1
    assert store.list_notifications("user-3", {"FARM-001"}) == []
    assert [item.action for item in store.list_audit_events("FARM-001")][:2] == [
        "investigation.completed",
        "investigation.created",
    ]
    persisted = json.loads((tmp_path / "processed" / "response_workflow.json").read_text())
    assert persisted["investigations"][0]["request_metadata"]["target_record_ids"] == ["record-1"]


def test_incident_lifecycle_notifications_and_read_audit(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    store = ResponseWorkflowStore(storage)
    now = datetime.now(timezone.utc)
    incident = IncidentRecord(
        incident_id=str(uuid.uuid4()),
        farm_id="FARM-001",
        flock_id="FLOCK-001",
        prediction_run_id=str(uuid.uuid4()),
        investigation_id=str(uuid.uuid4()),
        finding_index=0,
        title="Review environment records",
        description="Check the source records against the reported observation.",
        evidence_ids=["recent:record-1:indoor_temp_avg_c"],
        created_at=now,
        updated_at=now,
        created_by_user_id="operator-1",
    )
    store.create_incident(incident, ["operator-1", "viewer-1"])

    acknowledged = store.update_incident_status(incident.incident_id, "acknowledged", "operator-1")
    resolved = store.update_incident_status(incident.incident_id, "resolved", "operator-1")
    assert acknowledged is not None and acknowledged.status == "acknowledged"
    assert resolved is not None and resolved.status == "resolved"
    with pytest.raises(ResponseWorkflowConflict):
        store.update_incident_status(incident.incident_id, "open", "operator-1")

    notifications = store.list_notifications("viewer-1", {"FARM-001"})
    assert len(notifications) == 1
    marked = store.mark_notification_read(notifications[0].notification_id, "viewer-1", {"FARM-001"})
    assert marked is not None and marked.read_at is not None
    assert store.mark_notification_read(notifications[0].notification_id, "other", {"FARM-001"}) is None
    actions = {item.action for item in store.list_audit_events("FARM-001")}
    assert {"incident.created", "incident.status_changed", "notification.read"}.issubset(actions)


def test_incomplete_investigations_recover_as_failed(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    store = ResponseWorkflowStore(storage)
    record = pending_record()
    store.begin_investigation(record)
    store.mark_investigation_running(record.investigation_id)

    assert store.recover_incomplete_investigations() == 1
    failed = store.get_investigation(record.investigation_id)
    assert failed is not None
    assert failed.status == "failed"
    assert failed.failure == WorkflowFailure(
        code="interrupted",
        message="Processing stopped before the investigation completed.",
    )


def test_audit_once_is_idempotent(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    store = ResponseWorkflowStore(storage)
    event = AuditRecord(
        event_id="prediction-run:run-1:created",
        farm_id="FARM-001",
        actor_user_id="operator-1",
        action="prediction_run.created",
        resource_type="prediction_run",
        resource_id="run-1",
        occurred_at=datetime.now(timezone.utc),
    )
    store.record_audit_once(event)
    store.record_audit_once(event)
    assert len(store.list_audit_events("FARM-001")) == 1


def test_corrupt_workflow_json_fails_closed(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    storage.atomic_write_bytes("processed", "response_workflow.json", b"{broken")

    with pytest.raises(ResponseWorkflowError):
        ResponseWorkflowStore(storage).list_incidents("FARM-001")


def test_missing_workflow_file_is_an_empty_store(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    store = ResponseWorkflowStore(storage)

    assert store.list_investigations("FARM-001") == []
    assert store.list_incidents("FARM-001") == []
    assert store.list_notifications("user-1", {"FARM-001"}) == []
    assert not (tmp_path / "processed" / "response_workflow.json").exists()


def test_mismatched_investigation_response_is_not_persisted(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    store = ResponseWorkflowStore(storage)
    record = pending_record()
    store.begin_investigation(record)
    store.mark_investigation_running(record.investigation_id)

    mismatched = response(record.investigation_id).model_copy(
        update={"farm_id": "FARM-002"}
    )
    with pytest.raises(ResponseWorkflowError):
        store.finish_investigation(record.investigation_id, mismatched, [])
    persisted = store.get_investigation(record.investigation_id)
    assert persisted is not None and persisted.status == "running"
