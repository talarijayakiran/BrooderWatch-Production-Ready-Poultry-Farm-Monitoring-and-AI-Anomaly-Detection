from pathlib import Path

import pytest

from backend.app.core.config import Settings
from backend.app.services.auth import (
    AuthenticationFailedError,
    InvalidTokenError,
    InvalidUserInputError,
    UserNotFoundError,
    UserStore,
    UserStoreError,
    authenticate_user,
    create_access_token,
    verify_bearer_token,
)
from backend.app.services.storage import LocalFileStorage
from backend.scripts import reset_farm_admin_password

USERNAME = "owner@example.com"
PASSWORD = "InitialTestPassword123!"
NEW_PASSWORD = "ReplacementTestPassword456!"
JWT_SECRET = "test-recovery-jwt-secret-0123456789-ABCDEF"


def make_store(root: Path) -> UserStore:
    storage = LocalFileStorage(root)
    storage.ensure_directories()
    return UserStore(storage)


def make_settings(root: Path) -> Settings:
    return Settings(
        environment="test",
        storage_root=root,
        model_artifact_path=root / "missing-model.joblib",
        jwt_secret_key=JWT_SECRET,
        _env_file=None,
    )


def create_owner(store: UserStore):
    return store.create_user(
        username=USERNAME,
        password=PASSWORD,
        role="farm_admin",
        authorized_farm_ids=["SYN-FARM-001", "FARM-SECONDARY"],
        is_active=True,
    )


def test_password_recovery_preserves_account_and_invalidates_existing_tokens(tmp_path):
    store = make_store(tmp_path / "storage")
    original = create_owner(store)
    settings = make_settings(tmp_path / "storage")
    old_token, _ = create_access_token(original, settings)

    updated = store.reset_farm_admin_password(
        USERNAME,
        NEW_PASSWORD,
        required_farm_id="SYN-FARM-001",
    )
    reloaded = UserStore(LocalFileStorage(tmp_path / "storage")).get_by_username(USERNAME)

    assert reloaded is not None
    assert updated.user_id == original.user_id == reloaded.user_id
    assert updated.username == original.username == reloaded.username
    assert updated.role == original.role == reloaded.role == "farm_admin"
    assert updated.authorized_farm_ids == original.authorized_farm_ids == reloaded.authorized_farm_ids
    assert updated.is_active == original.is_active == reloaded.is_active is True
    assert updated.created_at == original.created_at == reloaded.created_at
    assert updated.updated_at != original.updated_at
    assert updated.token_version == original.token_version + 1
    assert reloaded.token_version == updated.token_version
    assert authenticate_user(store, USERNAME, NEW_PASSWORD).user_id == original.user_id
    with pytest.raises(AuthenticationFailedError):
        authenticate_user(store, USERNAME, PASSWORD)
    with pytest.raises(InvalidTokenError):
        verify_bearer_token(old_token, store, settings)


def test_password_recovery_rejects_missing_user_without_creating_account(tmp_path):
    store = make_store(tmp_path / "storage")
    other = store.create_user(
        username="other@example.com",
        password=PASSWORD,
        role="farm_admin",
        authorized_farm_ids=["SYN-FARM-001"],
    )

    with pytest.raises(UserNotFoundError):
        store.reset_farm_admin_password(
            USERNAME,
            NEW_PASSWORD,
            required_farm_id="SYN-FARM-001",
        )

    users = store.list_users()
    assert len(users) == 1
    assert users[0].user_id == other.user_id
    assert not authenticate_password_silently(store, "other@example.com", NEW_PASSWORD)


@pytest.mark.parametrize(
    ("role", "farms"),
    [
        ("farm_operator", ["SYN-FARM-001"]),
        ("farm_admin", ["FARM-OTHER"]),
    ],
)
def test_password_recovery_rejects_wrong_role_or_farm_without_changes(tmp_path, role, farms):
    store = make_store(tmp_path / "storage")
    original = store.create_user(
        username=USERNAME,
        password=PASSWORD,
        role=role,
        authorized_farm_ids=farms,
    )

    with pytest.raises(InvalidUserInputError):
        store.reset_farm_admin_password(
            USERNAME,
            NEW_PASSWORD,
            required_farm_id="SYN-FARM-001",
        )

    current = store.get_by_username(USERNAME)
    assert current is not None
    assert current.password_hash == original.password_hash
    assert current.token_version == original.token_version


def test_password_recovery_atomic_write_failure_preserves_store(tmp_path, monkeypatch):
    store = make_store(tmp_path / "storage")
    original = create_owner(store)
    before = store.storage.read_bytes("auth", "users.json")

    def fail_atomic_write(*_args, **_kwargs):
        raise OSError("simulated storage failure")

    monkeypatch.setattr(store.storage, "atomic_write_bytes", fail_atomic_write)
    with pytest.raises(UserStoreError):
        store.reset_farm_admin_password(
            USERNAME,
            NEW_PASSWORD,
            required_farm_id="SYN-FARM-001",
        )

    assert store.storage.read_bytes("auth", "users.json") == before
    current = UserStore(LocalFileStorage(tmp_path / "storage")).get_by_username(USERNAME)
    assert current is not None
    assert current.user_id == original.user_id
    assert current.token_version == original.token_version
    assert authenticate_user(store, USERNAME, PASSWORD).user_id == original.user_id


def test_recovery_cli_uses_hidden_confirmation_and_existing_store(tmp_path, monkeypatch, caplog):
    store = make_store(tmp_path / "storage")
    create_owner(store)
    prompts = iter([NEW_PASSWORD, NEW_PASSWORD])
    monkeypatch.setattr(reset_farm_admin_password.getpass, "getpass", lambda _prompt: next(prompts))

    exit_code = reset_farm_admin_password.main(["--storage-root", str(tmp_path / "storage")])

    assert exit_code == 0
    assert authenticate_user(store, USERNAME, NEW_PASSWORD).role == "farm_admin"
    assert NEW_PASSWORD not in caplog.text
    assert "$argon2" not in caplog.text


def test_recovery_cli_password_mismatch_does_not_write_user_store(tmp_path, monkeypatch):
    store = make_store(tmp_path / "storage")
    create_owner(store)
    before = store.storage.read_bytes("auth", "users.json")
    prompts = iter([NEW_PASSWORD, "DifferentTestPassword789!"])
    monkeypatch.setattr(reset_farm_admin_password.getpass, "getpass", lambda _prompt: next(prompts))

    exit_code = reset_farm_admin_password.main(["--storage-root", str(tmp_path / "storage")])

    assert exit_code == 1
    assert store.storage.read_bytes("auth", "users.json") == before
    assert authenticate_user(store, USERNAME, PASSWORD).role == "farm_admin"


def test_recovery_cli_fails_on_invalid_store_without_rewriting_it(tmp_path, monkeypatch):
    storage = LocalFileStorage(tmp_path / "storage")
    storage.ensure_directories()
    invalid_store = b'{"schema_version": 99, "users": []}\n'
    storage.write_bytes("auth", "users.json", invalid_store)
    prompts = iter([NEW_PASSWORD, NEW_PASSWORD])
    monkeypatch.setattr(reset_farm_admin_password.getpass, "getpass", lambda _prompt: next(prompts))

    exit_code = reset_farm_admin_password.main(["--storage-root", str(tmp_path / "storage")])

    assert exit_code == 1
    assert storage.read_bytes("auth", "users.json") == invalid_store


def authenticate_password_silently(store: UserStore, username: str, password: str) -> bool:
    try:
        authenticate_user(store, username, password)
        return True
    except AuthenticationFailedError:
        return False
