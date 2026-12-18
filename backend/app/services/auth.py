from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
import re
import threading
from typing import Any, Literal
import uuid

import jwt
from jwt import exceptions as jwt_exceptions
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from ..core.config import Settings
from .csv_ingestion import IDENTIFIER_PATTERN
from .storage import LocalFileStorage

logger = logging.getLogger(__name__)

Role = Literal["farm_admin", "farm_operator", "farm_viewer"]
VALID_ROLES: tuple[Role, ...] = ("farm_admin", "farm_operator", "farm_viewer")

USERNAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._@+-]{2,127}$")
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
MIN_JWT_SECRET_BYTES = 32
USERS_RELATIVE_PATH = "users.json"
USERS_SCHEMA_VERSION = 1
DISALLOWED_FARM_IDS = frozenset({"*", "all", "global"})
_WEAK_SECRET_VALUES = frozenset(
    {
        "changeme",
        "change-me",
        "default",
        "password",
        "secret",
        "secret-key",
        "brooderwatch-secret",
        "replace-me",
    }
)

_PASSWORD_HASHER = PasswordHash((Argon2Hasher(),))
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("brooderwatch-timing-guard-placeholder")


class AuthError(Exception):
    status_code = 500
    detail = "Authentication error"

    def __init__(self, detail: str | None = None) -> None:
        message = detail or self.detail
        super().__init__(message)
        self.detail = message


class AuthConfigurationError(AuthError):
    status_code = 503
    detail = "Authentication service is not configured"


class UserStoreError(AuthError):
    status_code = 503
    detail = "User store is unavailable"


class AuthenticationFailedError(AuthError):
    status_code = 401
    detail = "Invalid username or password"


class InvalidTokenError(AuthError):
    status_code = 401
    detail = "Invalid or expired authentication token"


class AuthorizationError(AuthError):
    status_code = 403
    detail = "You do not have permission to perform this action"


class DuplicateUserError(AuthError):
    status_code = 409
    detail = "A user with this identifier already exists"


class UserNotFoundError(AuthError):
    status_code = 404
    detail = "User was not found"


class InvalidUserInputError(AuthError):
    status_code = 422
    detail = "Invalid user input"


def normalize_username(username: str) -> str:
    if not isinstance(username, str):
        raise InvalidUserInputError("Username must be a string")
    normalized = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise InvalidUserInputError(
            "Username must be 3-128 characters using lowercase letters, digits, or . _ @ + -"
        )
    return normalized


def validate_password(password: str) -> str:
    if not isinstance(password, str):
        raise InvalidUserInputError("Password must be a string")
    if "\x00" in password:
        raise InvalidUserInputError("Password contains invalid characters")
    if not password.strip():
        raise InvalidUserInputError("Password must not be blank")
    if len(password) < MIN_PASSWORD_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidUserInputError(
            f"Password must be between {MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH} characters"
        )
    return password


def validate_farm_ids(farm_ids: list[str]) -> list[str]:
    if not isinstance(farm_ids, list) or not farm_ids:
        raise InvalidUserInputError("At least one authorized farm_id is required")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_farm_id in farm_ids:
        if not isinstance(raw_farm_id, str):
            raise InvalidUserInputError("Farm identifier must be a string")
        farm_id = raw_farm_id.strip()
        if (
            not farm_id
            or farm_id.lower() in DISALLOWED_FARM_IDS
            or not IDENTIFIER_PATTERN.fullmatch(farm_id)
        ):
            raise InvalidUserInputError("Invalid farm identifier")
        if farm_id not in seen:
            seen.add(farm_id)
            normalized.append(farm_id)
    return normalized


def hash_password(password: str) -> str:
    validated = validate_password(password)
    return _PASSWORD_HASHER.hash(validated)


def verify_password(password: str, password_hash: str) -> bool:
    if not isinstance(password, str) or not password or "\x00" in password:
        return False
    if not isinstance(password_hash, str) or not password_hash.startswith("$argon2"):
        return False
    try:
        return _PASSWORD_HASHER.verify(password, password_hash)
    except (UnknownHashError, ValueError, TypeError):
        return False


class StoredUserRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    username: str
    password_hash: str = Field(repr=False)
    role: Role
    authorized_farm_ids: list[str]
    is_active: bool
    token_version: int = Field(default=1, ge=1)
    created_at: datetime
    updated_at: datetime

    @field_validator("user_id")
    @classmethod
    def valid_user_id(cls, value: str) -> str:
        try:
            canonical = str(uuid.UUID(value))
        except ValueError as exc:
            raise ValueError("user_id must be a valid UUID") from exc
        if canonical != value:
            raise ValueError("user_id must be canonical UUID")
        return value

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str) -> str:
        if value != value.strip().lower() or not USERNAME_PATTERN.fullmatch(value):
            raise ValueError("username must be normalized and valid")
        return value

    @field_validator("password_hash")
    @classmethod
    def valid_password_hash(cls, value: str) -> str:
        if not value.startswith("$argon2"):
            raise ValueError("password_hash must be an Argon2 hash")
        return value

    @field_validator("authorized_farm_ids")
    @classmethod
    def valid_farms(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("authorized_farm_ids must not be empty")
        seen: set[str] = set()
        for farm_id in value:
            if (
                farm_id.lower() in DISALLOWED_FARM_IDS
                or not IDENTIFIER_PATTERN.fullmatch(farm_id)
            ):
                raise ValueError("invalid farm_id")
            if farm_id in seen:
                raise ValueError("duplicate farm_id")
            seen.add(farm_id)
        return value

    def to_public(self) -> UserPublic:
        return UserPublic(
            user_id=self.user_id,
            username=self.username,
            role=self.role,
            authorized_farm_ids=list(self.authorized_farm_ids),
            is_active=self.is_active,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    username: str
    role: Role
    authorized_farm_ids: list[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128, repr=False)


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str = Field(repr=False)
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserPublic


class CreateUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH, repr=False)
    role: Role
    authorized_farm_ids: list[str] = Field(min_length=1)
    is_active: bool = True


class UpdateUserRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role | None = None
    authorized_farm_ids: list[str] | None = Field(default=None, min_length=1)
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> UpdateUserRequest:
        if (
            self.role is None
            and self.authorized_farm_ids is None
            and self.is_active is None
        ):
            raise ValueError("At least one field must be provided for update")
        return self


class UserListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    users: list[UserPublic]


class UserStore:
    """Single-process file-backed user store with atomic replacement and in-process locking."""

    def __init__(self, storage: LocalFileStorage) -> None:
        self.storage = storage
        self._lock = threading.RLock()

    def get_by_username(self, username: str) -> StoredUserRecord | None:
        try:
            normalized = normalize_username(username)
        except InvalidUserInputError:
            return None
        with self._lock:
            records = self._read_records_unlocked()
            return next((record for record in records if record.username == normalized), None)

    def get_by_id(self, user_id: str) -> StoredUserRecord | None:
        with self._lock:
            records = self._read_records_unlocked()
            return next((record for record in records if record.user_id == user_id), None)

    def list_users(self) -> list[StoredUserRecord]:
        with self._lock:
            records = self._read_records_unlocked()
            return sorted(records, key=lambda record: record.username)

    def create_user(
        self,
        *,
        username: str,
        password: str,
        role: Role,
        authorized_farm_ids: list[str],
        is_active: bool = True,
    ) -> StoredUserRecord:
        normalized_username = normalize_username(username)
        if role not in VALID_ROLES:
            raise InvalidUserInputError("Unsupported role")
        validated_farms = validate_farm_ids(authorized_farm_ids)
        password_hash = hash_password(password)
        now = datetime.now(timezone.utc)
        record = StoredUserRecord(
            user_id=str(uuid.uuid4()),
            username=normalized_username,
            password_hash=password_hash,
            role=role,
            authorized_farm_ids=validated_farms,
            is_active=is_active,
            token_version=1,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            records = self._read_records_unlocked()
            if any(existing.username == normalized_username for existing in records):
                raise DuplicateUserError()
            records.append(record)
            self._write_records_unlocked(records)
        logger.info("Provisioned user account (user_id=%s role=%s)", record.user_id, record.role)
        return record

    def bootstrap_admin(
        self,
        *,
        username: str,
        password: str,
        authorized_farm_ids: list[str],
    ) -> StoredUserRecord:
        normalized_username = normalize_username(username)
        validated_farms = validate_farm_ids(authorized_farm_ids)
        password_hash = hash_password(password)
        now = datetime.now(timezone.utc)
        record = StoredUserRecord(
            user_id=str(uuid.uuid4()),
            username=normalized_username,
            password_hash=password_hash,
            role="farm_admin",
            authorized_farm_ids=validated_farms,
            is_active=True,
            token_version=1,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            records = self._read_records_unlocked()
            if any(existing.role == "farm_admin" for existing in records):
                raise DuplicateUserError("An administrator account has already been bootstrapped")
            if any(existing.username == normalized_username for existing in records):
                raise DuplicateUserError()
            records.append(record)
            self._write_records_unlocked(records)
        logger.info("Bootstrapped initial administrator account (user_id=%s)", record.user_id)
        return record

    def update_user(
        self,
        user_id: str,
        *,
        role: Role | None = None,
        authorized_farm_ids: list[str] | None = None,
        is_active: bool | None = None,
    ) -> StoredUserRecord:
        if role is not None and role not in VALID_ROLES:
            raise InvalidUserInputError("Unsupported role")
        validated_farms = (
            validate_farm_ids(authorized_farm_ids)
            if authorized_farm_ids is not None
            else None
        )
        with self._lock:
            records = self._read_records_unlocked()
            index = next(
                (idx for idx, existing in enumerate(records) if existing.user_id == user_id),
                None,
            )
            if index is None:
                raise UserNotFoundError()
            current = records[index]
            updated_role = role if role is not None else current.role
            updated_farms = (
                validated_farms
                if validated_farms is not None
                else list(current.authorized_farm_ids)
            )
            updated_active = is_active if is_active is not None else current.is_active
            changed_security_attrs = (
                updated_role != current.role
                or updated_farms != current.authorized_farm_ids
                or updated_active != current.is_active
            )
            updated = StoredUserRecord(
                user_id=current.user_id,
                username=current.username,
                password_hash=current.password_hash,
                role=updated_role,
                authorized_farm_ids=updated_farms,
                is_active=updated_active,
                token_version=(
                    current.token_version + 1
                    if changed_security_attrs
                    else current.token_version
                ),
                created_at=current.created_at,
                updated_at=datetime.now(timezone.utc),
            )
            records[index] = updated
            self._write_records_unlocked(records)
        logger.info("Updated user account (user_id=%s role=%s is_active=%s)", updated.user_id, updated.role, updated.is_active)
        return updated

    def reset_farm_admin_password(
        self,
        username: str,
        password: str,
        *,
        required_farm_id: str,
    ) -> StoredUserRecord:
        """Reset an existing scoped farm admin password from a local operator tool."""
        normalized_username = normalize_username(username)
        with self._lock:
            records = self._read_records_unlocked()
            index = next(
                (i for i, record in enumerate(records) if record.username == normalized_username),
                None,
            )
            if index is None:
                raise UserNotFoundError()

            current = records[index]
            if current.role != "farm_admin" or required_farm_id not in current.authorized_farm_ids:
                raise InvalidUserInputError(
                    "Password recovery target is not an authorized farm administrator"
                )

            updated = current.model_copy(
                update={
                    "password_hash": hash_password(password),
                    "token_version": current.token_version + 1,
                    "updated_at": datetime.now(timezone.utc),
                }
            )
            records[index] = updated
            self._write_records_unlocked(records)
        logger.info("Farm admin password recovery completed")
        return updated

    def _read_records_unlocked(self) -> list[StoredUserRecord]:
        if not self.storage.exists("auth", USERS_RELATIVE_PATH):
            return []
        try:
            raw = self.storage.read_bytes("auth", USERS_RELATIVE_PATH)
            payload: Any = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.error("Failed to read user store (%s)", type(exc).__name__)
            raise UserStoreError() from None

        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != USERS_SCHEMA_VERSION
            or not isinstance(payload.get("users"), list)
        ):
            logger.error("User store structure is invalid")
            raise UserStoreError()

        records: list[StoredUserRecord] = []
        seen_ids: set[str] = set()
        seen_usernames: set[str] = set()
        for item in payload["users"]:
            try:
                record = StoredUserRecord.model_validate(item)
            except ValidationError as exc:
                logger.error("User store contains corrupted user record (%s)", type(exc).__name__)
                raise UserStoreError() from None
            if record.user_id in seen_ids or record.username in seen_usernames:
                logger.error("User store contains duplicate user identifiers")
                raise UserStoreError()
            seen_ids.add(record.user_id)
            seen_usernames.add(record.username)
            records.append(record)
        return records

    def _write_records_unlocked(self, records: list[StoredUserRecord]) -> None:
        payload = {
            "schema_version": USERS_SCHEMA_VERSION,
            "users": [record.model_dump(mode="json") for record in records],
        }
        content = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            self.storage.atomic_write_bytes("auth", USERS_RELATIVE_PATH, content)
        except OSError as exc:
            logger.error("Failed to persist user store (%s)", type(exc).__name__)
            raise UserStoreError() from None


def require_jwt_signing_key(settings: Settings) -> str:
    if settings.jwt_secret_key is None:
        raise AuthConfigurationError()
    secret = settings.jwt_secret_key.get_secret_value()
    stripped = secret.strip()
    if (
        not stripped
        or len(secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES
        or stripped.lower() in _WEAK_SECRET_VALUES
        or len(set(secret)) < 4
    ):
        raise AuthConfigurationError()
    return secret


def authenticate_user(
    user_store: UserStore,
    username: str,
    password: str,
) -> StoredUserRecord:
    record = user_store.get_by_username(username)
    if record is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        logger.warning("Authentication failed for unknown username")
        raise AuthenticationFailedError()

    password_valid = verify_password(password, record.password_hash)
    if not password_valid or not record.is_active:
        logger.warning(
            "Authentication failed (user_id=%s active=%s)",
            record.user_id,
            record.is_active,
        )
        raise AuthenticationFailedError()
    return record


def create_access_token(
    user: StoredUserRecord,
    settings: Settings,
) -> tuple[str, int]:
    signing_key = require_jwt_signing_key(settings)
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=settings.jwt_access_token_expire_minutes)
    expires_at = now + expires_delta
    payload = {
        "sub": user.user_id,
        "username": user.username,
        "role": user.role,
        "tv": user.token_version,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, signing_key, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    signing_key = require_jwt_signing_key(settings)
    if not token or not isinstance(token, str):
        raise InvalidTokenError()
    try:
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": ["sub", "exp", "iat", "nbf", "iss", "aud", "jti", "tv"],
            },
        )
    except jwt_exceptions.PyJWTError as exc:
        logger.warning("Access token validation failed (%s)", type(exc).__name__)
        raise InvalidTokenError() from None

    subject = payload.get("sub")
    token_version = payload.get("tv")
    if (
        not isinstance(subject, str)
        or not subject
        or isinstance(token_version, bool)
        or not isinstance(token_version, int)
    ):
        raise InvalidTokenError()
    return payload


def verify_bearer_token(
    token: str,
    user_store: UserStore,
    settings: Settings,
) -> StoredUserRecord:
    payload = decode_access_token(token, settings)
    user = user_store.get_by_id(payload["sub"])
    if user is None or not user.is_active or user.token_version != payload["tv"]:
        logger.warning("Access token rejected for inactive, missing, or rotated user")
        raise InvalidTokenError()
    return user
