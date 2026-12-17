from pathlib import Path
from typing import Literal

StorageArea = Literal["uploads", "processed"]


class LocalFileStorage:
    def __init__(self, storage_root: Path) -> None:
        self.root = storage_root.expanduser().resolve()
        self.uploads_root = self.root / "uploads"
        self.processed_root = self.root / "processed"

    def ensure_directories(self) -> None:
        self.uploads_root.mkdir(parents=True, exist_ok=True)
        self.processed_root.mkdir(parents=True, exist_ok=True)

    def resolve_path(self, area: StorageArea, relative_path: str | Path) -> Path:
        area_root = self._get_area_root(area)
        relative = Path(relative_path)
        if not str(relative_path) or relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Storage path must be a non-empty relative path without traversal")

        resolved = (area_root / relative).resolve()
        try:
            resolved.relative_to(area_root.resolve())
        except ValueError as exc:
            raise ValueError("Storage path resolves outside its permitted area") from exc
        return resolved

    def exists(self, area: StorageArea, relative_path: str | Path) -> bool:
        return self.resolve_path(area, relative_path).is_file()

    def write_bytes(
        self,
        area: StorageArea,
        relative_path: str | Path,
        content: bytes,
    ) -> Path:
        path = self.resolve_path(area, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        created = False
        try:
            with path.open("xb") as file:
                created = True
                file.write(content)
        except Exception:
            if created:
                path.unlink(missing_ok=True)
            raise
        return path

    def delete_file(self, area: StorageArea, relative_path: str | Path) -> None:
        self.resolve_path(area, relative_path).unlink(missing_ok=True)

    def read_bytes(self, area: StorageArea, relative_path: str | Path) -> bytes:
        path = self.resolve_path(area, relative_path)
        if not path.is_file():
            raise FileNotFoundError("Stored file does not exist")
        return path.read_bytes()

    def _get_area_root(self, area: StorageArea) -> Path:
        if area == "uploads":
            return self.uploads_root
        if area == "processed":
            return self.processed_root
        raise ValueError(f"Unsupported storage area: {area}")
