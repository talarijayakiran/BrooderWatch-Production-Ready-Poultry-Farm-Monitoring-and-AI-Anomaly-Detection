from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.investigation import (
    EvidenceItem,
    GeneratedCheck,
    GeneratedHypothesis,
    InvestigationFailure,
    InvestigationResponse,
    assess_risk,
)
from backend.app.services.storage import LocalFileStorage
from tests.backend._auth_helpers import (
    TEST_JWT_SECRET,
    auth_headers_for_app,
)
from tests.backend.test_prediction_run_api import persist_target
from tests.backend.test_prediction_runs import bundle_for, write_config


def make_app(storage_root):
    return create_app(Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=storage_root.parent / "missing-model.joblib",
        jwt_secret_key=TEST_JWT_SECRET,
        gemini_api_key=None,
        _env_file=None,
    ))


def successful_response(request, **kwargs):
    del kwargs
    record = request.recent_observations[0]
    evidence_id = f"recent:{record.record_id}:indoor_temp_avg_c"
    return InvestigationResponse(
        investigation_id=str(uuid.uuid4()),
        farm_id=request.farm.farm_id,
        flock_id=request.flock.flock_id,
        investigated_at=datetime.now(timezone.utc),
        status="completed",
        evidence_provenance="user_supplied_observations",
        summary="The selected records are available for farm-side review.",
        summary_evidence_ids=[evidence_id],
        observed_abnormal_conditions=[],
        evidence=[EvidenceItem(
            evidence_id=evidence_id,
            record_id=record.record_id,
            recorded_at=record.recorded_at,
            measurement="indoor_temp_avg_c",
            value=record.measurements["indoor_temp_avg_c"],
            unit="degC",
            source="recent",
        )],
        historical_comparisons=[],
        hypotheses=[GeneratedHypothesis(
            category="environmental",
            statement="Recorded conditions differ from the selected comparison records.",
            evidence_ids=[evidence_id],
        )],
        recommended_checks=[GeneratedCheck(
            instruction="Compare the observation with the source log.",
            evidence_ids=[evidence_id],
        )],
        data_quality_warnings=[],
        unknowns=["No farm-specific threshold is configured."],
        limitations=["This is not a diagnosis."],
        risk_assessment=assess_risk(),
        model_provider="test",
        model_name="test-model",
    )


def test_response_workflow_api_persists_investigation_incident_notifications_and_audit(
    tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    app = make_app(storage_root)
    monkeypatch.setattr("backend.app.main.load_model_bundle", lambda _: bundle_for())
    monkeypatch.setattr("backend.app.main.investigate", successful_response)
    ingestion_id = persist_target(storage_root)
    write_config(storage_root)
    admin_headers = auth_headers_for_app(
        app,
        username="workflow-admin",
        role="farm_admin",
        farm_ids=("FARM-001",),
    )
    viewer_headers = auth_headers_for_app(
        app,
        username="workflow-viewer",
        role="farm_viewer",
        farm_ids=("FARM-001",),
    )
    other_farm_headers = auth_headers_for_app(
        app,
        username="workflow-other-farm",
        role="farm_admin",
        farm_ids=("FARM-002",),
    )

    with TestClient(app, headers=admin_headers) as admin:
        run_response = admin.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "response-workflow-run"},
            json={"ingestion_id": ingestion_id},
        )
        run_id = run_response.json()["run_id"]
        investigation_response = admin.post(
            f"/api/v1/prediction-runs/{run_id}/investigations"
        )
        investigation = investigation_response.json()
        investigation_id = investigation["investigation_id"]
        incident_response = admin.post(
            "/api/v1/incidents",
            json={
                "investigation_id": investigation_id,
                "finding_index": 0,
                "title": "Review source records",
                "description": "Compare the finding against the recorded farm observations.",
            },
        )
        incident_id = incident_response.json()["incident_id"]
        acknowledged = admin.patch(
            f"/api/v1/incidents/{incident_id}",
            json={"status": "acknowledged"},
        )
        resolved = admin.patch(
            f"/api/v1/incidents/{incident_id}",
            json={"status": "resolved"},
        )
        investigations = admin.get("/api/v1/investigations?farm_id=FARM-001&flock_id=FLOCK-001")
        audit = admin.get("/api/v1/farms/FARM-001/audit")
        notifications = admin.get("/api/v1/notifications")
        notification_id = notifications.json()[0]["notification_id"]
        read = admin.patch(f"/api/v1/notifications/{notification_id}/read")

    assert run_response.status_code == 201
    assert investigation_response.status_code == 201
    assert investigation["status"] == "completed"
    assert investigation["response"]["investigation_id"] == investigation_id
    assert investigation["request_metadata"]["target_record_ids"] == [
        f"TARGET-{index:04d}" for index in range(8)
    ]
    assert incident_response.status_code == 201
    assert incident_response.json()["evidence_ids"]
    assert acknowledged.json()["status"] == "acknowledged"
    assert resolved.json()["status"] == "resolved"
    assert investigations.status_code == 200 and len(investigations.json()) == 1
    assert {event["action"] for event in audit.json()} >= {
        "prediction_run.created",
        "investigation.created",
        "investigation.completed",
        "incident.created",
        "incident.status_changed",
    }
    assert notifications.status_code == 200 and len(notifications.json()) == 2
    assert read.status_code == 200 and read.json()["read_at"] is not None

    with TestClient(app, headers=viewer_headers) as viewer:
        viewer_notifications = viewer.get("/api/v1/notifications")
        viewer_create = viewer.post(f"/api/v1/prediction-runs/{run_id}/investigations")
    assert viewer_notifications.status_code == 200
    assert len(viewer_notifications.json()) == 2
    assert viewer_create.status_code == 403

    with TestClient(app, headers=other_farm_headers) as other_farm:
        concealed_investigation = other_farm.get(f"/api/v1/investigations/{investigation_id}")
        concealed_incident = other_farm.get(f"/api/v1/incidents/{incident_id}")
    assert concealed_investigation.status_code == 404
    assert concealed_incident.status_code == 404


def test_investigation_provider_failure_is_persisted_and_results_are_safe(
    tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    app = make_app(storage_root)
    monkeypatch.setattr("backend.app.main.load_model_bundle", lambda _: bundle_for())

    def fail_investigation(*args, **kwargs):
        del args, kwargs
        raise InvestigationFailure(503, "provider_unavailable", "Gemini investigation is unavailable")

    monkeypatch.setattr("backend.app.main.investigate", fail_investigation)
    ingestion_id = persist_target(storage_root)
    write_config(storage_root)
    headers = auth_headers_for_app(
        app,
        username="workflow-failure-operator",
        farm_ids=("FARM-001",),
    )

    with TestClient(app, headers=headers) as client:
        run = client.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "failure-run"},
            json={"ingestion_id": ingestion_id},
        ).json()
        failed = client.post(f"/api/v1/prediction-runs/{run['run_id']}/investigations")
        investigation_id = failed.json()["investigation_id"]
        retrieved = client.get(f"/api/v1/investigations/{investigation_id}")

    assert failed.status_code == 201
    assert failed.json()["status"] == "failed"
    assert failed.json()["failure"]["code"] == "provider_unavailable"
    assert failed.json()["response"] is None
    assert retrieved.status_code == 200
    assert retrieved.json()["status"] == "failed"


def test_viewer_cannot_create_prediction_runs_and_investigations(tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    app = make_app(storage_root)
    monkeypatch.setattr("backend.app.main.load_model_bundle", lambda _: bundle_for())
    ingestion_id = persist_target(storage_root)
    write_config(storage_root)
    headers = auth_headers_for_app(
        app,
        username="workflow-readonly-viewer",
        role="farm_viewer",
        farm_ids=("FARM-001",),
    )
    with TestClient(app, headers=headers) as viewer:
        create_run = viewer.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "viewer-run"},
            json={"ingestion_id": ingestion_id},
        )
        create_incident = viewer.post(
            "/api/v1/incidents",
            json={
                "investigation_id": str(uuid.uuid4()),
                "finding_index": 0,
                "title": "Not allowed",
                "description": "Viewer should not create an incident.",
            },
        )
    assert create_run.status_code == 403
    assert create_incident.status_code == 403
