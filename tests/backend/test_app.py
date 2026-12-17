from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


def make_test_app(storage_root):
    settings = Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=storage_root.parent / "missing-model.joblib",
        _env_file=None,
    )
    return create_app(settings)


def test_root_endpoint_returns_application_metadata(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "name": "BrooderWatch",
        "version": "0.1.0",
        "status": "ok",
    }


def test_health_endpoint_returns_application_status_and_version(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "BrooderWatch",
        "version": "0.1.0",
    }


def test_application_metadata_is_configurable(tmp_path):
    settings = Settings(
        app_name="Test BrooderWatch",
        app_version="2.4.0",
        api_prefix="/test-api",
        environment="test",
        storage_root=tmp_path / "storage",
        model_artifact_path=tmp_path / "missing-model.joblib",
        _env_file=None,
    )
    app = create_app(settings)

    with TestClient(app) as client:
        response = client.get("/test-api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "Test BrooderWatch",
        "version": "2.4.0",
    }
    assert app.title == "Test BrooderWatch"
    assert app.version == "2.4.0"


def test_unexpected_error_returns_safe_response(tmp_path):
    app = make_test_app(tmp_path / "storage")

    async def fail():
        raise RuntimeError("sensitive internal detail")

    app.add_api_route("/_test/error", fail)

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/_test/error")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "sensitive internal detail" not in response.text
