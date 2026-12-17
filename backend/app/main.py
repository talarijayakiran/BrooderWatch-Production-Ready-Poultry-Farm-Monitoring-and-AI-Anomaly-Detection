from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from datetime import date
import logging
from typing import Annotated, Literal
import uuid

from fastapi import Depends, FastAPI, File, HTTPException, Path as PathParam, Query, UploadFile
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import pandas as pd
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .core.config import Settings
from .core.exceptions import register_exception_handlers
from .core.logging import configure_logging
from .services.anomaly_detection import (
    ModelArtifactError,
    PredictionBatchResponse,
    load_model_bundle,
    predict_anomalies,
)
from .services.auth import (
    AuthConfigurationError,
    AuthError,
    CreateUserRequest,
    LoginRequest,
    LoginResponse,
    Role,
    StoredUserRecord,
    UpdateUserRequest,
    UserListResponse,
    UserPublic,
    UserStore,
    authenticate_user,
    create_access_token,
    require_jwt_signing_key,
    validate_farm_ids,
    verify_bearer_token,
)
from .services.csv_ingestion import (
    extract_ingestion_farm_ids,
    load_ingestion,
    persist_ingestion,
    validate_csv,
)
from .services.investigation import (
    MAX_REQUEST_BYTES,
    InvestigationFailure,
    InvestigationRequest,
    InvestigationResponse,
    investigate,
)
from .services.observations import (
    FarmListResponse,
    FlockListResponse,
    ObservationPage,
    ObservationReadError,
    ObservationReader,
)
from .services.storage import LocalFileStorage

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)


class InvestigationRequestSizeLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        path: str,
        max_bytes: int,
    ) -> None:
        self.app = app
        self.path = path
        self.max_bytes = max_bytes

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != self.path
        ):
            await self.app(scope, receive, send)
            return

        messages: list[Message] = []
        total_bytes = 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] == "http.request":
                total_bytes += len(message.get("body", b""))
                if total_bytes > self.max_bytes:
                    response = JSONResponse(
                        status_code=413,
                        content={
                            "detail": (
                                "Investigation request exceeds the configured "
                                "size limit"
                            )
                        },
                    )
                    await response(scope, receive, send)
                    return
                if not message.get("more_body", False):
                    break
            elif message["type"] == "http.disconnect":
                break

        message_index = 0

        async def replay_body() -> Message:
            nonlocal message_index
            if message_index < len(messages):
                message = messages[message_index]
                message_index += 1
                return message
            return await receive()

        await self.app(scope, replay_body, send)


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings()
    configure_logging(app_settings.log_level)
    storage = LocalFileStorage(app_settings.storage_root)
    user_store = UserStore(storage)
    observation_reader = ObservationReader(app_settings.storage_root)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        storage.ensure_directories()
        try:
            require_jwt_signing_key(app_settings)
        except AuthConfigurationError:
            logger.warning("Authentication signing configuration is unavailable")
        application.state.model_bundle = None
        application.state.model_error = None
        try:
            application.state.model_bundle = load_model_bundle(
                app_settings.model_artifact_path
            )
            logger.info("Anomaly model loaded")
        except FileNotFoundError:
            logger.info("Anomaly model is unavailable")
        except ModelArtifactError as exc:
            application.state.model_error = "invalid"
            logger.error("Anomaly model artifact is invalid (%s)", type(exc).__name__)
        logger.info("Application startup complete")
        yield
        logger.info("Application shutdown complete")

    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        lifespan=lifespan,
    )
    application.add_middleware(
        InvestigationRequestSizeLimitMiddleware,
        path=f"{app_settings.api_prefix}/investigations",
        max_bytes=MAX_REQUEST_BYTES,
    )
    application.state.settings = app_settings
    application.state.storage = storage
    application.state.user_store = user_store
    application.state.model_bundle = None
    application.state.model_error = None
    register_exception_handlers(application)

    def get_current_user(
        credentials: Annotated[
            HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
        ],
    ) -> StoredUserRecord:
        if credentials is None or not credentials.credentials.strip():
            raise HTTPException(
                status_code=401,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            return verify_bearer_token(
                credentials.credentials,
                user_store,
                app_settings,
            )
        except AuthError as exc:
            headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.detail,
                headers=headers,
            ) from None

    def require_roles(*allowed_roles: Role):
        def dependency(
            current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
        ) -> StoredUserRecord:
            if current_user.role not in allowed_roles:
                raise HTTPException(
                    status_code=403,
                    detail="You do not have permission to perform this action",
                )
            return current_user

        return dependency

    def require_farm_access(farm_id: str, current_user: StoredUserRecord) -> None:
        if farm_id not in current_user.authorized_farm_ids:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this farm",
            )

    @application.get("/", tags=["system"])
    async def root() -> dict[str, str]:
        return {
            "name": app_settings.app_name,
            "version": app_settings.app_version,
            "status": "ok",
        }

    @application.get(f"{app_settings.api_prefix}/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "application": app_settings.app_name,
            "version": app_settings.app_version,
        }

    @application.post(
        f"{app_settings.api_prefix}/auth/login",
        tags=["authentication"],
        response_model=LoginResponse,
    )
    def login(payload: LoginRequest) -> LoginResponse:
        try:
            require_jwt_signing_key(app_settings)
            user = authenticate_user(user_store, payload.username, payload.password)
            token, expires_in = create_access_token(user, app_settings)
        except AuthError as exc:
            headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.detail,
                headers=headers,
            ) from None
        return LoginResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            user=user.to_public(),
        )

    @application.get(
        f"{app_settings.api_prefix}/auth/me",
        tags=["authentication"],
        response_model=UserPublic,
    )
    def auth_me(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> UserPublic:
        return current_user.to_public()

    @application.post(
        f"{app_settings.api_prefix}/auth/logout",
        tags=["authentication"],
    )
    def logout(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> dict[str, str]:
        """Acknowledge logout; token validity ends on expiry or token-version change."""
        logger.info("Logout request acknowledged (user_id=%s)", current_user.user_id)
        return {"status": "logged_out"}

    @application.get(
        f"{app_settings.api_prefix}/users",
        tags=["users"],
        response_model=UserListResponse,
    )
    def list_users(
        current_user: Annotated[
            StoredUserRecord, Depends(require_roles("farm_admin"))
        ],
    ) -> UserListResponse:
        admin_farms = set(current_user.authorized_farm_ids)
        try:
            users = user_store.list_users()
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        scoped = [
            user.to_public()
            for user in users
            if set(user.authorized_farm_ids).issubset(admin_farms)
        ]
        return UserListResponse(users=scoped)

    @application.post(
        f"{app_settings.api_prefix}/users",
        tags=["users"],
        response_model=UserPublic,
        status_code=201,
    )
    def create_user_account(
        payload: CreateUserRequest,
        current_user: Annotated[
            StoredUserRecord, Depends(require_roles("farm_admin"))
        ],
    ) -> UserPublic:
        try:
            validated_farms = validate_farm_ids(payload.authorized_farm_ids)
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if not set(validated_farms).issubset(set(current_user.authorized_farm_ids)):
            raise HTTPException(
                status_code=403,
                detail="Cannot assign farms outside your authorized scope",
            )
        try:
            created = user_store.create_user(
                username=payload.username,
                password=payload.password,
                role=payload.role,
                authorized_farm_ids=validated_farms,
                is_active=payload.is_active,
            )
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        return created.to_public()

    @application.patch(
        f"{app_settings.api_prefix}/users/{{user_id}}",
        tags=["users"],
        response_model=UserPublic,
    )
    def update_user_account(
        user_id: str,
        payload: UpdateUserRequest,
        current_user: Annotated[
            StoredUserRecord, Depends(require_roles("farm_admin"))
        ],
    ) -> UserPublic:
        try:
            canonical_id = str(uuid.UUID(user_id))
            if canonical_id != user_id:
                raise ValueError
        except ValueError:
            raise HTTPException(status_code=404, detail="User was not found") from None

        try:
            target = user_store.get_by_id(user_id)
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if target is None or not set(target.authorized_farm_ids).issubset(
            set(current_user.authorized_farm_ids)
        ):
            raise HTTPException(status_code=404, detail="User was not found")

        if payload.authorized_farm_ids is not None:
            try:
                validated_farms = validate_farm_ids(payload.authorized_farm_ids)
            except AuthError as exc:
                raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
            if not set(validated_farms).issubset(set(current_user.authorized_farm_ids)):
                raise HTTPException(
                    status_code=403,
                    detail="Cannot assign farms outside your authorized scope",
                )
        else:
            validated_farms = None

        if target.user_id == current_user.user_id and (
            payload.is_active is False
            or (payload.role is not None and payload.role != "farm_admin")
        ):
            raise HTTPException(
                status_code=422,
                detail="Administrators cannot deactivate or demote their own account",
            )

        try:
            updated = user_store.update_user(
                user_id,
                role=payload.role,
                authorized_farm_ids=validated_farms,
                is_active=payload.is_active,
            )
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        return updated.to_public()

    @application.get(
        f"{app_settings.api_prefix}/farms",
        tags=["observations"],
        response_model=FarmListResponse,
    )
    def list_farms(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> FarmListResponse:
        try:
            result = observation_reader.list_farms()
        except ObservationReadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        allowed = set(current_user.authorized_farm_ids)
        return FarmListResponse(
            farms=[farm for farm in result.farms if farm.farm_id in allowed]
        )

    @application.get(
        f"{app_settings.api_prefix}/farms/{{farm_id}}/flocks",
        tags=["observations"],
        response_model=FlockListResponse,
    )
    def list_flocks(
        farm_id: Annotated[str, PathParam(min_length=1, max_length=128)],
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> FlockListResponse:
        require_farm_access(farm_id, current_user)
        try:
            return observation_reader.list_flocks(farm_id)
        except ObservationReadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/farms/{{farm_id}}/observations",
        tags=["observations"],
        response_model=ObservationPage,
    )
    def list_farm_observations(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
        farm_id: Annotated[str, PathParam(min_length=1, max_length=128)],
        flock_id: Annotated[str, Query(min_length=1, max_length=128)],
        source_id: str | None = Query(default=None, max_length=64),
        start_date: date | None = Query(default=None),
        end_date: date | None = Query(default=None),
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
        sort: Literal["asc", "desc"] = "desc",
    ) -> ObservationPage:
        require_farm_access(farm_id, current_user)
        try:
            return observation_reader.list_observations(
                farm_id,
                flock_id,
                source_id=source_id,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
                offset=offset,
                sort=sort,
            )
        except ObservationReadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.post(
        f"{app_settings.api_prefix}/ingestions",
        tags=["ingestion"],
        status_code=201,
    )
    async def upload_csv(
        current_user: Annotated[
            StoredUserRecord,
            Depends(require_roles("farm_admin", "farm_operator")),
        ],
        file: UploadFile = File(...),
    ) -> JSONResponse:
        filename = file.filename or ""
        if not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=415, detail="Only .csv files are supported")

        content = await file.read(app_settings.max_upload_size_bytes + 1)
        if len(content) > app_settings.max_upload_size_bytes:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds the configured size limit")

        validation_result = validate_csv(content)
        allowed_farms = set(current_user.authorized_farm_ids)
        if any(farm_id not in allowed_farms for farm_id in validation_result.farm_ids):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to upload observations for this farm",
            )

        ingestion = persist_ingestion(
            storage,
            filename,
            content,
            validation_result,
            uploaded_by_user_id=current_user.user_id,
        )
        status_code = 201 if validation_result.is_valid else 422
        return JSONResponse(status_code=status_code, content=ingestion)

    @application.get(
        f"{app_settings.api_prefix}/ingestions/{{ingestion_id}}",
        tags=["ingestion"],
    )
    async def get_ingestion(
        ingestion_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> dict[str, object]:
        try:
            uuid.UUID(ingestion_id)
            ingestion = load_ingestion(storage, ingestion_id)
        except (ValueError, FileNotFoundError):
            raise HTTPException(status_code=404, detail="Ingestion was not found") from None

        metadata = ingestion.get("metadata")
        if not isinstance(metadata, dict):
            raise HTTPException(status_code=404, detail="Ingestion was not found")
        farm_ids = extract_ingestion_farm_ids(storage, ingestion_id, metadata)
        allowed_farms = set(current_user.authorized_farm_ids)
        if farm_ids:
            if not set(farm_ids).issubset(allowed_farms):
                raise HTTPException(status_code=404, detail="Ingestion was not found")
        elif metadata.get("uploaded_by_user_id") != current_user.user_id:
            raise HTTPException(status_code=404, detail="Ingestion was not found")
        return ingestion

    def require_model():
        if application.state.model_bundle is not None:
            return application.state.model_bundle
        if application.state.model_error == "invalid":
            raise HTTPException(
                status_code=503,
                detail="Anomaly detection model artifact is invalid",
            )
        raise HTTPException(
            status_code=503,
            detail="Anomaly detection model is not trained",
        )

    @application.get(f"{app_settings.api_prefix}/model/status", tags=["anomaly-detection"])
    async def model_status(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> dict[str, object]:
        del current_user
        bundle = require_model()
        return {
            "status": "ready",
            "model_version": bundle.metadata["model_version"],
            "feature_count": bundle.metadata["feature_count"],
        }

    @application.get(f"{app_settings.api_prefix}/model/metadata", tags=["anomaly-detection"])
    async def model_metadata(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> dict[str, object]:
        del current_user
        bundle = require_model()
        return {
            key: bundle.metadata[key]
            for key in (
                "model_version",
                "model_type",
                "feature_count",
                "model_configuration",
                "random_seed",
                "threshold_behavior",
                "preprocessing",
                "training",
                "evaluation",
            )
        }

    @application.get(
        f"{app_settings.api_prefix}/model/predictions",
        tags=["anomaly-detection"],
        response_model=PredictionBatchResponse,
    )
    async def model_predictions(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> PredictionBatchResponse:
        bundle = require_model()
        feature_path = storage.resolve_path("processed", "processed_features.csv")
        try:
            features = pd.read_csv(
                feature_path,
                dtype={
                    "record_id": str,
                    "farm_id": str,
                    "flock_id": str,
                    "recorded_at": str,
                    "placement_date": str,
                },
                keep_default_na=False,
            )
        except FileNotFoundError:
            raise HTTPException(
                status_code=503,
                detail="Processed feature data is unavailable",
            ) from None
        except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError):
            raise HTTPException(
                status_code=422,
                detail="Processed feature data is invalid",
            ) from None

        try:
            predictions = predict_anomalies(bundle, features)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        except (ArithmeticError, RuntimeError) as exc:
            logger.exception("Anomaly prediction failed (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=500,
                detail="Anomaly prediction failed",
            ) from None
        allowed_farms = set(current_user.authorized_farm_ids)
        scoped_predictions = [
            prediction
            for prediction in predictions
            if prediction["farm_id"] in allowed_farms
        ]
        return PredictionBatchResponse(
            model_version=str(bundle.metadata["model_version"]),
            prediction_count=len(scoped_predictions),
            predictions=scoped_predictions,
        )

    @application.post(
        f"{app_settings.api_prefix}/investigations",
        tags=["investigation"],
        response_model=InvestigationResponse,
    )
    async def create_investigation(
        investigation_request: InvestigationRequest,
        current_user: Annotated[
            StoredUserRecord,
            Depends(require_roles("farm_admin", "farm_operator")),
        ],
    ) -> InvestigationResponse | JSONResponse:
        require_farm_access(investigation_request.farm.farm_id, current_user)
        try:
            result = await run_in_threadpool(
                investigate,
                investigation_request,
                api_key=(
                    app_settings.gemini_api_key.get_secret_value()
                    if app_settings.gemini_api_key is not None
                    else None
                ),
                model=app_settings.gemini_model,
                fallback_model=app_settings.gemini_fallback_model,
                timeout_seconds=app_settings.gemini_timeout_seconds,
                max_output_tokens=app_settings.gemini_max_output_tokens,
            )
        except InvestigationFailure as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "status": "unavailable" if exc.status_code == 503 else "failed",
                    "error": exc.code,
                    "detail": exc.message,
                },
            )
        return result

    return application


app = create_app()
