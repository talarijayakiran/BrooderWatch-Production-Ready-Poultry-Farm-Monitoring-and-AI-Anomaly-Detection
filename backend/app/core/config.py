from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BROODERWATCH_",
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
    )

    app_name: str = Field(default="BrooderWatch", min_length=1)
    app_version: str = Field(default="0.1.0", min_length=1)
    environment: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    storage_root: Path = PROJECT_ROOT / "data"
    model_artifact_path: Path = PROJECT_ROOT / "models" / "isolation_forest.joblib"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    max_upload_size_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    gemini_model: str = Field(default="gemini-3.8-flash", min_length=1, max_length=128)
    gemini_fallback_model: str = Field(
        default="gemini-3.5-flash-lite",
        min_length=1,
        max_length=128,
    )
    gemini_timeout_seconds: int = Field(default=20, ge=1, le=60)
    gemini_max_output_tokens: int = Field(default=1200, ge=128, le=4096)
    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="GEMINI_API_KEY",
        exclude=True,
        repr=False,
    )
    jwt_secret_key: SecretStr | None = Field(
        default=None,
        exclude=True,
        repr=False,
    )
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=120)
    jwt_issuer: str = Field(default="brooderwatch", min_length=1, max_length=64)
    jwt_audience: str = Field(default="brooderwatch-api", min_length=1, max_length=64)

    @field_validator("app_name", "app_version", "jwt_issuer", "jwt_audience")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("api_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("/") or value == "/" or value.endswith("/"):
            raise ValueError("must start with '/' and must not end with '/'")
        if "?" in value or "#" in value:
            raise ValueError("must be a URL path prefix without query or fragment")
        return value

    @field_validator("storage_root")
    @classmethod
    def normalize_storage_root(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @field_validator("model_artifact_path")
    @classmethod
    def normalize_model_artifact_path(cls, value: Path) -> Path:
        return value.expanduser().resolve()
