"""Verified farm and flock configuration stored beneath the data root."""

from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .storage import LocalFileStorage

_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ConfigurationError(Exception):
    """A required verified farm or flock configuration is unavailable or invalid."""


class ConfigurationProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["operator_verified"]
    verified_by_user_id: str = Field(min_length=1, max_length=128, strict=True)
    verified_at: datetime

    @field_validator("verified_by_user_id")
    @classmethod
    def validate_verifier(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError("verified_by_user_id must be non-empty and trimmed")
        return value

    @field_validator("verified_at", mode="before")
    @classmethod
    def parse_verified_at(cls, value: object) -> datetime:
        if not isinstance(value, str):
            raise ValueError("verified_at must be an ISO-8601 timestamp string")
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("verified_at must be a valid ISO-8601 timestamp") from exc

    @field_validator("verified_at")
    @classmethod
    def validate_verified_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("verified_at must include a UTC offset")
        return value


class FarmConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(min_length=1, max_length=128, strict=True)
    timezone: str = Field(min_length=1, max_length=128, strict=True)
    provenance: ConfigurationProvenance

    @field_validator("farm_id")
    @classmethod
    def validate_farm_id(cls, value: str) -> str:
        if not _IDENTIFIER_PATTERN.fullmatch(value):
            raise ValueError("farm_id is invalid")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone is not a recognized timezone") from exc
        return value


class FlockConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(min_length=1, max_length=128, strict=True)
    flock_id: str = Field(min_length=1, max_length=128, strict=True)
    flock_type: Literal["layer", "broiler"]
    placement_date: date
    provenance: ConfigurationProvenance

    @field_validator("farm_id", "flock_id")
    @classmethod
    def validate_identifiers(cls, value: str) -> str:
        if not _IDENTIFIER_PATTERN.fullmatch(value):
            raise ValueError("flock identity is invalid")
        return value

    @field_validator("placement_date", mode="before")
    @classmethod
    def validate_placement_date(cls, value: object) -> date:
        if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
            raise ValueError("placement_date must use canonical YYYY-MM-DD format")
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError("placement_date must use canonical YYYY-MM-DD format")
        return parsed


class FarmConfigurationStore:
    def __init__(self, storage: LocalFileStorage) -> None:
        self.storage = storage
        self.root = storage.root / "configs"

    def load(self, farm_id: str, flock_id: str) -> tuple[FarmConfiguration, FlockConfiguration]:
        if not _IDENTIFIER_PATTERN.fullmatch(farm_id) or not _IDENTIFIER_PATTERN.fullmatch(
            flock_id
        ):
            raise ConfigurationError("Farm or flock identifier is invalid")

        farm_path = self._resolve(Path("farms") / f"{farm_id}.json")
        flock_path = self._resolve(Path("flocks") / farm_id / f"{flock_id}.json")
        try:
            farm_value = json.loads(farm_path.read_text(encoding="utf-8"))
            flock_value = json.loads(flock_path.read_text(encoding="utf-8"))
            farm = FarmConfiguration.model_validate(farm_value)
            flock = FlockConfiguration.model_validate(flock_value)
        except (OSError, UnicodeError, json.JSONDecodeError, ValidationError, ValueError):
            raise ConfigurationError("Verified farm or flock configuration is unavailable") from None

        if farm.farm_id != farm_id or flock.farm_id != farm_id or flock.flock_id != flock_id:
            raise ConfigurationError("Configured farm and flock identities do not match")
        return farm, flock

    def _resolve(self, relative_path: Path) -> Path:
        try:
            storage_root = self.storage.root.resolve()
            config_root = self.root.resolve()
            if relative_path.is_absolute() or ".." in relative_path.parts:
                raise ValueError
            config_root.relative_to(storage_root)
            resolved = (config_root / relative_path).resolve()
            resolved.relative_to(storage_root)
            resolved.relative_to(config_root)
        except (OSError, RuntimeError, ValueError):
            raise ConfigurationError("Configuration path is invalid") from None
        return resolved
