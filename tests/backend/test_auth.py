from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import jwt
import pytest

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services import investigation
from backend.app.services.auth import (
    DuplicateUserError,
    UserStore,
    UserStoreError,
    create_access_token,
)
from backend.app.services.storage import LocalFileStorage
from backend.scripts.bootstrap_admin import main as bootstrap_admin_main
from tests.backend._auth_helpers import TEST_JWT_SECRET
from tests.backend.test_observations import make_csv, make_row, write_base_source

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FEATURES = PROJECT_ROOT / "data" / "processed" / "processed_features.csv"
SOURCE_LABELS = PROJECT_ROOT / "data" / "labels" / "scenario_labels.csv"


def make_auth_app(
    storage_root: Path,
    *,
    jwt_secret: str | None = TEST_JWT_SECRET,
    model_artifact_path: Path | None = None,
    access_minutes: int = 30,
):
    settings = Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=model_artifact_path or (storage_root.parent / "missing-model.joblib"),
        jwt_secret_key=jwt_secret,
        jwt_access_token_expire_minutes=access_minutes,
        _env_file=None,
    )
    return create_app(settings)


def login_token(client: TestClient, username: str, password: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def investigation_payload(farm_id: str = "FARM-001") -> dict[str, object]:
    return {
        "farm": {"farm_id": farm_id, "timezone": "UTC"},
        "flock": {"flock_id": "FLOCK-001", "flock_type": "layer", "placement_date": "2024-12-01"},
        "recent_observations": [
            {
                "record_id": "REC-2",
                "recorded_at": "2025-01-02T00:00:00Z",
                "measurements": {"indoor_temp_avg_c": 31.0, "water_litres": 12.0},
            }
        ],
        "historical_observations": [],
        "anomaly": {"is_anomaly": True, "anomaly_score": 0.42, "model_version": "0.1.0"},
    }


def test_login_success_normalizes_identifier_and_omits_password_hash(tmp_path, caplog):
    app = make_auth_app(tmp_path / "storage")
    app.state.storage.ensure_directories()
    password = "CorrectHorseBatteryStaple99!"
    app.state.user_store.create_user(
        username="Admin@Farm.Example",
        password=password,
        role="farm_admin",
        authorized_farm_ids=["FARM-001"],
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "  admin@farm.example ", "password": password},
        )
        me = client.get("/api/v1/auth/me", headers=bearer(response.json()["access_token"]))

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 1800
    assert body["user"]["username"] == "admin@farm.example"
    assert body["user"]["role"] == "farm_admin"
    assert body["user"]["authorized_farm_ids"] == ["FARM-001"]
    assert "password_hash" not in body["user"]
    assert password not in response.text
    assert "$argon2" not in response.text
    assert me.status_code == 200
    assert me.json()["username"] == "admin@farm.example"
    assert password not in caplog.text
    assert "$argon2" not in caplog.text
    assert TEST_JWT_SECRET not in caplog.text
    assert body["access_token"] not in caplog.text


def test_login_rejects_wrong_password_unknown_user_and_inactive_user_uniformly(tmp_path):
    app = make_auth_app(tmp_path / "storage")
    app.state.storage.ensure_directories()
    app.state.user_store.create_user(
        username="active-user",
        password="ValidPassword1234",
        role="farm_viewer",
        authorized_farm_ids=["FARM-001"],
        is_active=True,
    )
    app.state.user_store.create_user(
        username="inactive-user",
        password="ValidPassword1234",
        role="farm_viewer",
        authorized_farm_ids=["FARM-001"],
        is_active=False,
    )

    with TestClient(app) as client:
        wrong_pw = client.post(
            "/api/v1/auth/login",
            json={"username": "active-user", "password": "WrongPassword1234"},
        )
        unknown = client.post(
            "/api/v1/auth/login",
            json={"username": "nonexistent-user", "password": "WrongPassword1234"},
        )
        inactive = client.post(
            "/api/v1/auth/login",
            json={"username": "inactive-user", "password": "ValidPassword1234"},
        )

    for resp in (wrong_pw, unknown, inactive):
        assert resp.status_code == 401
        assert resp.json() == {"detail": "Invalid username or password"}


def test_logout_acknowledges_request_without_revoking_access_token(tmp_path):
    app = make_auth_app(tmp_path / "storage")
    app.state.storage.ensure_directories()
    app.state.user_store.create_user(
        username="logout-user",
        password="LogoutPassword1234",
        role="farm_viewer",
        authorized_farm_ids=["FARM-001"],
    )

    with TestClient(app) as client:
        token = login_token(client, "logout-user", "LogoutPassword1234")
        headers = bearer(token)
        logout = client.post("/api/v1/auth/logout", headers=headers)
        me_after_logout = client.get("/api/v1/auth/me", headers=headers)

    assert logout.status_code == 200
    assert logout.json() == {"status": "logged_out"}
    assert me_after_logout.status_code == 200
    assert me_after_logout.json()["username"] == "logout-user"


def test_missing_invalid_expired_and_malformed_tokens_are_rejected(tmp_path):
    app = make_auth_app(tmp_path / "storage")
    app.state.storage.ensure_directories()
    user = app.state.user_store.create_user(
        username="viewer1",
        password="ViewerPassword1234",
        role="farm_viewer",
        authorized_farm_ids=["FARM-001"],
    )

    expired_payload = {
        "sub": user.user_id,
        "username": user.username,
        "role": user.role,
        "tv": user.token_version,
        "iss": app.state.settings.jwt_issuer,
        "aud": app.state.settings.jwt_audience,
        "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
        "nbf": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
        "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        "jti": "expired-jti",
    }
    expired_token = jwt.encode(expired_payload, TEST_JWT_SECRET, algorithm="HS256")
    wrong_sig_token = jwt.encode(
        {
            **expired_payload,
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=20)).timestamp()),
        },
        "another-signing-secret-key-at-least-32-bytes",
        algorithm="HS256",
    )
    missing_claims_token = jwt.encode({"sub": user.user_id}, TEST_JWT_SECRET, algorithm="HS256")

    protected_gets = [
        "/api/v1/auth/me",
        "/api/v1/users",
        "/api/v1/farms",
        "/api/v1/farms/FARM-001/flocks",
        "/api/v1/farms/FARM-001/observations?flock_id=FLOCK-001",
        "/api/v1/ingestions/00000000-0000-0000-0000-000000000000",
        "/api/v1/model/status",
        "/api/v1/model/metadata",
        "/api/v1/model/predictions",
    ]
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/v1/health").status_code == 200

        for path in protected_gets:
            assert client.get(path).status_code == 401
        assert client.post("/api/v1/auth/logout").status_code == 401
        assert (
            client.post(
                "/api/v1/ingestions",
                files={"file": ("obs.csv", make_csv([make_row()]), "text/csv")},
            ).status_code
            == 401
        )
        assert client.post("/api/v1/investigations", json=investigation_payload()).status_code == 401

        for bad_token in (
            "not-a-jwt",
            expired_token,
            wrong_sig_token,
            missing_claims_token,
        ):
            resp = client.get("/api/v1/auth/me", headers=bearer(bad_token))
            assert resp.status_code == 401


@pytest.mark.parametrize("bad_secret", [None, "", "   ", "too-short-secret", "changeme", "a" * 40])
def test_missing_or_weak_jwt_signing_configuration_fails_closed(tmp_path, bad_secret):
    app = make_auth_app(tmp_path / "storage", jwt_secret=bad_secret)
    app.state.storage.ensure_directories()
    app.state.user_store.create_user(
        username="admin1",
        password="AdminPassword1234",
        role="farm_admin",
        authorized_farm_ids=["FARM-001"],
    )

    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "admin1", "password": "AdminPassword1234"},
        )
        protected = client.get("/api/v1/auth/me", headers=bearer("some.jwt.token"))

    assert health.status_code == 200
    assert "jwt" not in health.text.lower()
    assert login.status_code == 503
    assert login.json() == {"detail": "Authentication service is not configured"}
    assert protected.status_code == 503


def test_role_based_access_control_for_admin_operator_and_viewer(monkeypatch, tmp_path):
    storage_root = tmp_path / "storage"
    write_base_source(storage_root, [make_row(farm_id="SYN-FARM-001", flock_id="SYN-LAYER-001", record_id="SYN-LAYER-0001")])
    app = make_auth_app(storage_root)
    app.state.user_store.create_user(
        username="admin1",
        password="AdminPassword1234",
        role="farm_admin",
        authorized_farm_ids=["SYN-FARM-001", "FARM-001"],
    )
    app.state.user_store.create_user(
        username="operator1",
        password="OperatorPassword1234",
        role="farm_operator",
        authorized_farm_ids=["SYN-FARM-001", "FARM-001"],
    )
    app.state.user_store.create_user(
        username="viewer1",
        password="ViewerPassword1234",
        role="farm_viewer",
        authorized_farm_ids=["SYN-FARM-001", "FARM-001"],
    )
    monkeypatch.setattr(
        investigation,
        "_gemini_provider",
        lambda *args: json.dumps(
            {
                "summary": "Review flagged readings.",
                "summary_evidence_ids": ["recent:REC-2:indoor_temp_avg_c"],
                "hypotheses": [],
                "recommended_checks": [
                    {
                        "instruction": "Check shed thermometer manually.",
                        "evidence_ids": ["recent:REC-2:indoor_temp_avg_c"],
                    }
                ],
            }
        ),
    )
    from pydantic import SecretStr

    app.state.settings.gemini_api_key = SecretStr("test-gemini-key")

    with TestClient(app) as client:
        admin_hdr = bearer(login_token(client, "admin1", "AdminPassword1234"))
        op_hdr = bearer(login_token(client, "operator1", "OperatorPassword1234"))
        view_hdr = bearer(login_token(client, "viewer1", "ViewerPassword1234"))

        # Viewer: read-only allowed, writes/actions/user-mgmt denied
        assert client.get("/api/v1/farms", headers=view_hdr).status_code == 200
        assert client.get("/api/v1/farms/SYN-FARM-001/flocks", headers=view_hdr).status_code == 200
        assert (
            client.get(
                "/api/v1/farms/SYN-FARM-001/observations",
                params={"flock_id": "SYN-LAYER-001"},
                headers=view_hdr,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/ingestions",
                files={"file": ("obs.csv", make_csv([make_row()]), "text/csv")},
                headers=view_hdr,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/investigations",
                json=investigation_payload("FARM-001"),
                headers=view_hdr,
            ).status_code
            == 403
        )
        assert client.get("/api/v1/users", headers=view_hdr).status_code == 403

        # Operator: CSV upload & investigations allowed, user management denied
        uploaded = client.post(
            "/api/v1/ingestions",
            files={"file": ("obs.csv", make_csv([make_row()]), "text/csv")},
            headers=op_hdr,
        )
        assert uploaded.status_code == 201
        ingestion_id = uploaded.json()["metadata"]["ingestion_id"]
        assert client.get(f"/api/v1/ingestions/{ingestion_id}", headers=view_hdr).status_code == 200
        assert (
            client.post(
                "/api/v1/investigations",
                json=investigation_payload("FARM-001"),
                headers=op_hdr,
            ).status_code
            == 200
        )
        assert client.get("/api/v1/users", headers=op_hdr).status_code == 403
        assert (
            client.post(
                "/api/v1/users",
                json={
                    "username": "new-viewer",
                    "password": "ViewerPassword1234",
                    "role": "farm_viewer",
                    "authorized_farm_ids": ["FARM-001"],
                },
                headers=op_hdr,
            ).status_code
            == 403
        )

        # Admin: user management allowed within scope
        assert client.get("/api/v1/users", headers=admin_hdr).status_code == 200


def test_cross_farm_access_and_manipulated_farm_ids_are_denied(tmp_path):
    storage_root = tmp_path / "storage"
    model_path = tmp_path / "models" / "isolation_forest.joblib"
    if SOURCE_FEATURES.is_file() and SOURCE_LABELS.is_file():
        # Prepare a lightweight processed features file + existing trained model if available
        processed = storage_root / "processed"
        processed.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE_FEATURES, processed / "processed_features.csv")
        source_model = PROJECT_ROOT / "models" / "isolation_forest.joblib"
        if source_model.is_file():
            model_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_model, model_path)

    app = make_auth_app(storage_root, model_artifact_path=model_path)
    app.state.storage.ensure_directories()
    app.state.user_store.create_user(
        username="op-farm1",
        password="OperatorPassword1234",
        role="farm_operator",
        authorized_farm_ids=["FARM-001"],
    )
    app.state.user_store.create_user(
        username="op-farm2",
        password="OperatorPassword1234",
        role="farm_operator",
        authorized_farm_ids=["FARM-002"],
    )

    with TestClient(app) as client:
        hdr1 = bearer(login_token(client, "op-farm1", "OperatorPassword1234"))
        hdr2 = bearer(login_token(client, "op-farm2", "OperatorPassword1234"))

        up1 = client.post(
            "/api/v1/ingestions",
            files={"file": ("f1.csv", make_csv([make_row(farm_id="FARM-001", flock_id="FLOCK-001")]), "text/csv")},
            headers=hdr1,
        )
        up2 = client.post(
            "/api/v1/ingestions",
            files={"file": ("f2.csv", make_csv([make_row(record_id="OBS-2", farm_id="FARM-002", flock_id="FLOCK-002")]), "text/csv")},
            headers=hdr2,
        )
        assert up1.status_code == 201
        assert up2.status_code == 201
        ing2_id = up2.json()["metadata"]["ingestion_id"]

        # Farm list filtered strictly to authorized farms
        farms1 = client.get("/api/v1/farms", headers=hdr1)
        assert farms1.status_code == 200
        assert [farm["farm_id"] for farm in farms1.json()["farms"]] == ["FARM-001"]

        # Cross-farm URL manipulation -> 403
        assert client.get("/api/v1/farms/FARM-002/flocks", headers=hdr1).status_code == 403
        assert (
            client.get(
                "/api/v1/farms/FARM-002/observations",
                params={"flock_id": "FLOCK-002"},
                headers=hdr1,
            ).status_code
            == 403
        )

        # Cross-farm CSV upload -> 403 before persistence
        before_count = len(list((storage_root / "uploads" / "ingestions").iterdir()))
        cross_upload = client.post(
            "/api/v1/ingestions",
            files={"file": ("evil.csv", make_csv([make_row(farm_id="FARM-002")]), "text/csv")},
            headers=hdr1,
        )
        after_count = len(list((storage_root / "uploads" / "ingestions").iterdir()))
        assert cross_upload.status_code == 403
        assert after_count == before_count

        # Cross-farm ingestion lookup -> 404 (no existence leak)
        assert client.get(f"/api/v1/ingestions/{ing2_id}", headers=hdr1).status_code == 404

        # Cross-farm investigation -> 403
        assert (
            client.post(
                "/api/v1/investigations",
                json=investigation_payload("FARM-002"),
                headers=hdr1,
            ).status_code
            == 403
        )

        # Model predictions filtered to authorized farms only (SYN-FARM-001 excluded for FARM-001 user)
        if model_path.is_file():
            preds = client.get("/api/v1/model/predictions", headers=hdr1)
            assert preds.status_code == 200
            assert preds.json()["prediction_count"] == 0
            assert preds.json()["predictions"] == []


def test_privilege_escalation_and_immediate_deactivation_revocation(tmp_path):
    app = make_auth_app(tmp_path / "storage")
    app.state.storage.ensure_directories()
    admin1 = app.state.user_store.create_user(
        username="admin-farm1",
        password="AdminPassword1234",
        role="farm_admin",
        authorized_farm_ids=["FARM-001"],
    )
    app.state.user_store.create_user(
        username="op-farm2",
        password="OperatorPassword1234",
        role="farm_operator",
        authorized_farm_ids=["FARM-002"],
    )

    with TestClient(app) as client:
        admin_hdr = bearer(login_token(client, "admin-farm1", "AdminPassword1234"))

        # Cannot create user for unauthorized farm
        assert (
            client.post(
                "/api/v1/users",
                json={
                    "username": "escalated",
                    "password": "ValidPassword1234",
                    "role": "farm_admin",
                    "authorized_farm_ids": ["FARM-001", "FARM-002"],
                },
                headers=admin_hdr,
            ).status_code
            == 403
        )
        # Cannot use wildcard / global farm ID
        assert (
            client.post(
                "/api/v1/users",
                json={
                    "username": "global-admin",
                    "password": "ValidPassword1234",
                    "role": "farm_admin",
                    "authorized_farm_ids": ["*"],
                },
                headers=admin_hdr,
            ).status_code
            == 422
        )
        # Cannot demote or deactivate self
        assert (
            client.patch(
                f"/api/v1/users/{admin1.user_id}",
                json={"is_active": False},
                headers=admin_hdr,
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"/api/v1/users/{admin1.user_id}",
                json={"role": "farm_viewer"},
                headers=admin_hdr,
            ).status_code
            == 422
        )

        # Create an operator in FARM-001, log in, then deactivate them
        created_op = client.post(
            "/api/v1/users",
            json={
                "username": "op-farm1",
                "password": "OperatorPassword1234",
                "role": "farm_operator",
                "authorized_farm_ids": ["FARM-001"],
            },
            headers=admin_hdr,
        )
        assert created_op.status_code == 201
        op_id = created_op.json()["user_id"]
        op_token = login_token(client, "op-farm1", "OperatorPassword1234")
        assert client.get("/api/v1/auth/me", headers=bearer(op_token)).status_code == 200
        token_version_before = app.state.user_store.get_by_id(op_id).token_version

        # Cannot list or modify FARM-002 operator
        users_resp = client.get("/api/v1/users", headers=admin_hdr)
        assert {u["username"] for u in users_resp.json()["users"]} == {"admin-farm1", "op-farm1"}
        farm2_user = app.state.user_store.get_by_username("op-farm2")
        assert (
            client.patch(
                f"/api/v1/users/{farm2_user.user_id}",
                json={"is_active": False},
                headers=admin_hdr,
            ).status_code
            == 404
        )

        # Deactivating op-farm1 invalidates their existing JWT immediately
        deactivated = client.patch(
            f"/api/v1/users/{op_id}",
            json={"is_active": False},
            headers=admin_hdr,
        )
        assert deactivated.status_code == 200
        assert (
            app.state.user_store.get_by_id(op_id).token_version
            == token_version_before + 1
        )
        assert client.get("/api/v1/auth/me", headers=bearer(op_token)).status_code == 401


def test_user_storage_security_duplicates_corruption_and_concurrency(tmp_path):
    storage = LocalFileStorage(tmp_path / "storage")
    storage.ensure_directories()
    store = UserStore(storage)

    raw_password = "MySuperSecretPassword123!"
    created = store.create_user(
        username="Alice@Farm.Example",
        password=raw_password,
        role="farm_operator",
        authorized_farm_ids=["FARM-001"],
    )
    users_file = tmp_path / "storage" / "auth" / "users.json"
    raw_text = users_file.read_text(encoding="utf-8")
    assert raw_password not in raw_text
    assert "$argon2" in raw_text
    assert created.username == "alice@farm.example"

    with pytest.raises(DuplicateUserError):
        store.create_user(
            username="  ALICE@farm.example ",
            password="AnotherPassword123!",
            role="farm_viewer",
            authorized_farm_ids=["FARM-001"],
        )

    # Path traversal on auth storage area is blocked
    with pytest.raises(ValueError):
        storage.resolve_path("auth", "../outside.json")

    # Corrupted user store fails closed
    users_file.write_text("{corrupt json", encoding="utf-8")
    with pytest.raises(UserStoreError):
        store.list_users()

    # Plaintext password hash injected into users.json fails closed
    users_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "users": [
                    {
                        "user_id": created.user_id,
                        "username": "alice@farm.example",
                        "password_hash": "plaintext-not-argon2",
                        "role": "farm_operator",
                        "authorized_farm_ids": ["FARM-001"],
                        "is_active": True,
                        "token_version": 1,
                        "created_at": created.created_at.isoformat(),
                        "updated_at": created.updated_at.isoformat(),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(UserStoreError):
        store.get_by_username("alice@farm.example")

    # Concurrent threads creating distinct users + duplicate contention remain consistent
    concurrent_storage = LocalFileStorage(tmp_path / "concurrent")
    concurrent_storage.ensure_directories()
    concurrent_store = UserStore(concurrent_storage)

    def worker(index: int) -> str:
        user = concurrent_store.create_user(
            username=f"worker-{index}",
            password="WorkerPassword1234",
            role="farm_viewer",
            authorized_farm_ids=["FARM-001"],
        )
        return user.user_id

    with ThreadPoolExecutor(max_workers=6) as pool:
        created_ids = list(pool.map(worker, range(12)))

    assert len(set(created_ids)) == 12
    assert len(concurrent_store.list_users()) == 12

    # Atomic overwrite preserves valid JSON
    settings = Settings(
        environment="test",
        storage_root=tmp_path / "concurrent",
        model_artifact_path=tmp_path / "missing.joblib",
        jwt_secret_key=TEST_JWT_SECRET,
        _env_file=None,
    )
    token, _ = create_access_token(concurrent_store.list_users()[0], settings)
    assert token


def test_bootstrap_admin_cli_creates_first_admin_and_refuses_second(monkeypatch, tmp_path):
    storage_root = tmp_path / "bootstrap-storage"
    monkeypatch.setenv("BROODERWATCH_BOOTSTRAP_PASSWORD", "BootstrapAdminPass123!")

    first_exit = bootstrap_admin_main(
        [
            "--storage-root",
            str(storage_root),
            "--username",
            "OwnerAdmin",
            "--farm-id",
            "SYN-FARM-001",
            "--password-env",
            "BROODERWATCH_BOOTSTRAP_PASSWORD",
        ]
    )
    second_exit = bootstrap_admin_main(
        [
            "--storage-root",
            str(storage_root),
            "--username",
            "SecondAdmin",
            "--farm-id",
            "SYN-FARM-001",
            "--password-env",
            "BROODERWATCH_BOOTSTRAP_PASSWORD",
        ]
    )

    assert first_exit == 0
    assert second_exit == 1
    users_text = (storage_root / "auth" / "users.json").read_text(encoding="utf-8")
    assert "BootstrapAdminPass123!" not in users_text
    assert "owneradmin" in users_text
