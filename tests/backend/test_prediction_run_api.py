import json

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.csv_ingestion import persist_ingestion, validate_csv
from backend.app.services.storage import LocalFileStorage
from tests.backend._auth_helpers import TEST_JWT_SECRET, authenticated_client
from tests.backend.test_prediction_runs import bundle_for, make_rows, write_config
from tests.backend.test_observations import make_csv


def make_app(storage_root):
    settings = Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=storage_root.parent / "missing-model.joblib",
        jwt_secret_key=TEST_JWT_SECRET,
        _env_file=None,
    )
    return create_app(settings)


def persist_target(storage_root):
    storage = LocalFileStorage(storage_root)
    storage.ensure_directories()
    rows = make_rows(8, record_prefix="TARGET")
    content = make_csv(rows)
    result = validate_csv(content)
    assert result.is_valid
    return persist_ingestion(storage, "target.csv", content, result)["metadata"]["ingestion_id"]


def test_prediction_run_api_creates_idempotently_and_returns_target_predictions(
    tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    app = make_app(storage_root)
    monkeypatch.setattr("backend.app.main.load_model_bundle", lambda _: bundle_for())
    ingestion_id = persist_target(storage_root)
    write_config(storage_root)

    with authenticated_client(app) as client:
        no_run = client.get(
            f"/api/v1/prediction-runs/by-ingestion/{ingestion_id}"
        )
        created = client.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "key-one"},
            json={"ingestion_id": ingestion_id},
        )
        duplicate = client.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "key-one"},
            json={"ingestion_id": ingestion_id},
        )
        run_id = created.json()["run_id"]
        latest = client.get(
            f"/api/v1/prediction-runs/by-ingestion/{ingestion_id}"
        )
        metadata = client.get(f"/api/v1/prediction-runs/{run_id}")
        predictions = client.get(f"/api/v1/prediction-runs/{run_id}/predictions")

    assert no_run.status_code == 404
    assert created.status_code == 201
    assert created.json()["status"] == "completed"
    assert duplicate.status_code == 200
    assert duplicate.json()["run_id"] == run_id
    assert latest.status_code == 200
    assert latest.json()["run_id"] == run_id
    assert metadata.status_code == 200
    assert predictions.status_code == 200
    assert predictions.json()["prediction_count"] == 8
    assert {item["record_id"] for item in predictions.json()["predictions"]} == {
        f"TARGET-{index:04d}" for index in range(8)
    }


def test_prediction_run_api_enforces_roles_and_conceals_cross_farm_ids(
    tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    app = make_app(storage_root)
    monkeypatch.setattr("backend.app.main.load_model_bundle", lambda _: bundle_for())
    ingestion_id = persist_target(storage_root)
    write_config(storage_root)

    with authenticated_client(app, username="api-operator") as operator:
        created = operator.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "operator-key"},
            json={"ingestion_id": ingestion_id},
        )
    run_id = created.json()["run_id"]
    with authenticated_client(
        app,
        username="api-farm-admin",
        role="farm_admin",
    ) as farm_admin:
        admin_created = farm_admin.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "admin-key"},
            json={"ingestion_id": ingestion_id},
        )

    with authenticated_client(
        app,
        username="api-viewer",
        role="farm_viewer",
    ) as viewer:
        forbidden = viewer.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "viewer-key"},
            json={"ingestion_id": ingestion_id},
        )
    with authenticated_client(
        app,
        username="other-farm-user",
        farm_ids=("FARM-002",),
    ) as other_farm:
        concealed = other_farm.get(f"/api/v1/prediction-runs/{run_id}")
        concealed_predictions = other_farm.get(
            f"/api/v1/prediction-runs/{run_id}/predictions"
        )
        unknown = other_farm.get(
            "/api/v1/prediction-runs/00000000-0000-0000-0000-000000000000"
        )
        unauthorized_create = other_farm.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "other-key"},
            json={"ingestion_id": ingestion_id},
        )

    assert forbidden.status_code == 403
    assert admin_created.status_code == 201
    assert concealed.status_code == 404
    assert concealed_predictions.status_code == 404
    assert unknown.status_code == 404
    assert unauthorized_create.status_code == 403


def test_prediction_run_api_withholds_failed_results_and_fails_closed_on_corruption(
    tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    app = make_app(storage_root)
    monkeypatch.setattr("backend.app.main.load_model_bundle", lambda _: bundle_for())
    ingestion_id = persist_target(storage_root)

    with authenticated_client(app, username="failed-run-user") as client:
        failed = client.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "missing-config"},
            json={"ingestion_id": ingestion_id},
        )
        partial = client.get(
            f"/api/v1/prediction-runs/{failed.json()['run_id']}/predictions"
        )
        assert failed.json()["status"] == "failed"
        assert partial.status_code == 409

        write_config(storage_root)
        completed = client.post(
            "/api/v1/prediction-runs",
            headers={"Idempotency-Key": "valid-config"},
            json={"ingestion_id": ingestion_id},
        )
        run_id = completed.json()["run_id"]
        artifact_path = (
            storage_root
            / "processed"
            / "prediction_runs"
            / run_id
            / "predictions.json"
        )
        artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
        artifact["predictions"][0]["anomaly_score"] = float("nan")
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
        corrupt_results = client.get(f"/api/v1/prediction-runs/{run_id}/predictions")
        assert corrupt_results.status_code == 503

    metadata_path = (
        storage_root
        / "processed"
        / "prediction_runs"
        / run_id
        / "metadata.json"
    )
    value = json.loads(metadata_path.read_text(encoding="utf-8"))
    value["farm_id"] = "FARM-002"
    metadata_path.write_text(json.dumps(value), encoding="utf-8")
    with authenticated_client(
        app,
        username="corruption-reader",
        farm_ids=("FARM-002",),
    ) as reader:
        corrupted = reader.get(f"/api/v1/prediction-runs/{run_id}")

    assert corrupted.status_code == 503
