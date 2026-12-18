import os
import platform
from pathlib import Path

import pytest

from backend.app.services.auth import UserStore, UserStoreError
from backend.app.services.storage import LocalFileStorage


def test_storage_service_creates_upload_and_processed_directories(tmp_path):
    storage_root = tmp_path / "storage"

    storage = LocalFileStorage(storage_root)
    storage.ensure_directories()

    assert (storage_root / "uploads").is_dir()
    assert (storage_root / "processed").is_dir()


@pytest.mark.parametrize(
    ("area", "relative_path", "expected_parent"),
    [
        ("uploads", "batch/input.csv", "uploads"),
        ("processed", "reports/output.json", "processed"),
    ],
)
def test_resolve_path_stays_within_requested_storage_area(
    tmp_path,
    area,
    relative_path,
    expected_parent,
):
    storage = LocalFileStorage(tmp_path / "storage")

    resolved = storage.resolve_path(area, relative_path)

    assert resolved == (tmp_path / "storage" / expected_parent / relative_path).resolve()
    assert resolved.is_relative_to((tmp_path / "storage" / expected_parent).resolve())


@pytest.mark.parametrize(
    ("area", "relative_path"),
    [
        ("uploads", "..\\outside.txt"),
        ("processed", "../outside.txt"),
        ("uploads", ""),
        ("processed", "C:\\outside.txt"),
    ],
)
def test_resolve_path_rejects_traversal_and_invalid_paths(
    tmp_path,
    area,
    relative_path,
):
    storage = LocalFileStorage(tmp_path / "storage")

    with pytest.raises(ValueError):
        storage.resolve_path(area, relative_path)


def test_resolve_path_rejects_symlink_escape(tmp_path):
    storage = LocalFileStorage(tmp_path / "storage")
    storage.ensure_directories()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = storage.uploads_root / "external"

    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("This Windows environment does not permit creating directory symlinks")

    with pytest.raises(ValueError, match="outside its permitted area"):
        storage.resolve_path("uploads", Path("external") / "secret.txt")


def test_missing_file_is_reported_as_not_existing(tmp_path):
    storage = LocalFileStorage(tmp_path / "storage")

    assert storage.exists("uploads", "missing.csv") is False


def test_auth_directory_permission_failure_is_surfaced(tmp_path, monkeypatch):
    storage = LocalFileStorage(tmp_path / "storage")
    monkeypatch.setattr(platform, "system", lambda: "Linux")

    def fail_auth_directory_chmod(path, mode):
        del mode
        if Path(path) == storage.auth_root:
            raise PermissionError("permission denied")

    monkeypatch.setattr(os, "chmod", fail_auth_directory_chmod)

    with pytest.raises(PermissionError):
        storage.ensure_directories()


def test_auth_file_permission_failure_prevents_persisting_plain_write(tmp_path, monkeypatch):
    storage = LocalFileStorage(tmp_path / "storage")
    storage.ensure_directories()
    monkeypatch.setattr(platform, "system", lambda: "Linux")

    def fail_auth_file_chmod(path, mode):
        del mode
        if Path(path).name == "users.json":
            raise PermissionError("permission denied")

    monkeypatch.setattr(os, "chmod", fail_auth_file_chmod)

    with pytest.raises(PermissionError):
        storage.write_bytes("auth", "users.json", b"sensitive")

    assert not (storage.auth_root / "users.json").exists()


def test_atomic_auth_permission_failure_is_mapped_to_user_store_failure(
    tmp_path,
    monkeypatch,
):
    storage = LocalFileStorage(tmp_path / "storage")
    storage.ensure_directories()
    store = UserStore(storage)
    monkeypatch.setattr(platform, "system", lambda: "Linux")

    def fail_temporary_file_chmod(path, mode):
        del mode
        if str(path).endswith(".tmp"):
            raise PermissionError("permission denied")

    monkeypatch.setattr(os, "chmod", fail_temporary_file_chmod)

    with pytest.raises(UserStoreError):
        store.create_user(
            username="secure-user",
            password="SecurePassword1234",
            role="farm_viewer",
            authorized_farm_ids=["FARM-001"],
        )

    assert not (storage.auth_root / "users.json").exists()
    assert list(storage.auth_root.glob("*.tmp")) == []
