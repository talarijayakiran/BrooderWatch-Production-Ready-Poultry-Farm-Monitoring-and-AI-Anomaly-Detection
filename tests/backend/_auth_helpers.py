from fastapi.testclient import TestClient

from backend.app.services.auth import create_access_token

TEST_JWT_SECRET = "test-jwt-signing-secret-key-at-least-32-bytes-long"
TEST_USER_PASSWORD = "test-operator-passphrase-123"
DEFAULT_TEST_FARMS = ("SYN-FARM-001", "FARM-001", "FARM-002", "farm-1", "MISSING")


def auth_headers_for_app(
    app,
    *,
    username: str = "test-operator",
    role: str = "farm_operator",
    farm_ids: tuple[str, ...] = DEFAULT_TEST_FARMS,
) -> dict[str, str]:
    app.state.storage.ensure_directories()
    user_store = app.state.user_store
    user = user_store.get_by_username(username)
    if user is None:
        user = user_store.create_user(
            username=username,
            password=TEST_USER_PASSWORD,
            role=role,
            authorized_farm_ids=list(farm_ids),
        )
    token, _ = create_access_token(user, app.state.settings)
    return {"Authorization": f"Bearer {token}"}


def authenticated_client(
    app,
    *,
    username: str = "test-operator",
    role: str = "farm_operator",
    farm_ids: tuple[str, ...] = DEFAULT_TEST_FARMS,
) -> TestClient:
    headers = auth_headers_for_app(
        app,
        username=username,
        role=role,
        farm_ids=farm_ids,
    )
    return TestClient(app, headers=headers)
