from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from datetime import date, datetime, timezone
import logging
from typing import Annotated, Literal
import uuid

from fastapi import Depends, FastAPI, File, Header, HTTPException, Path as PathParam, Query, UploadFile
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
    MAX_HISTORY,
    MAX_REQUEST_BYTES,
    MAX_OBSERVATIONS,
    MEASUREMENT_FIELDS,
    AnomalyEvidence,
    FarmContext,
    FlockContext,
    InvestigationFailure,
    InvestigationRequest,
    InvestigationResponse,
    Observation,
    investigate,
)
from .services.farm_configuration import FarmConfigurationStore
from .services.observations import (
    FarmListResponse,
    FlockListResponse,
    ObservationPage,
    ObservationReadError,
    ObservationReader,
)
from .services.storage import LocalFileStorage
from .services.prediction_runs import (
    PredictionModelUnavailable,
    PredictionRunConflict,
    PredictionRunError,
    PredictionRunRequest,
    PredictionRunResponse,
    PredictionRunResultsResponse,
    PredictionRunService,
)
from .services.response_workflow import (
    AuditRecord,
    CreateIncidentRequest,
    IncidentRecord,
    InvestigationRecord,
    InvestigationRequestMetadata,
    NotificationRecord,
    ResponseWorkflowConflict,
    ResponseWorkflowError,
    ResponseWorkflowStore,
    UpdateIncidentStatusRequest,
    WorkflowFailure,
)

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

    def prediction_model_bundle():
        bundle = application.state.model_bundle
        if bundle is None:
            raise PredictionModelUnavailable()
        return bundle

    configuration_store = FarmConfigurationStore(storage)
    prediction_run_service = PredictionRunService(
        storage,
        observation_reader,
        configuration_store,
        prediction_model_bundle,
    )
    response_workflow_store = ResponseWorkflowStore(storage)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        storage.ensure_directories()
        prediction_run_service.recover_incomplete_runs()
        response_workflow_store.recover_incomplete_investigations()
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
    application.state.prediction_run_service = prediction_run_service
    application.state.response_workflow_store = response_workflow_store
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

    def require_prediction_run_farm_access(
        farm_id: str,
        current_user: StoredUserRecord,
    ) -> None:
        try:
            require_farm_access(farm_id, current_user)
        except HTTPException as exc:
            if exc.status_code == 403:
                raise HTTPException(status_code=404, detail="Prediction run was not found") from None
            raise

    def workflow_notification_recipients(farm_id: str) -> list[str]:
        try:
            users = user_store.list_users()
        except AuthError:
            raise HTTPException(status_code=503, detail="Notification recipients are unavailable") from None
        return [
            user.user_id
            for user in users
            if user.is_active and farm_id in user.authorized_farm_ids
        ]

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

    @application.post(
        f"{app_settings.api_prefix}/prediction-runs",
        tags=["prediction-runs"],
        response_model=PredictionRunResponse,
    )
    def start_prediction_run(
        payload: PredictionRunRequest,
        idempotency_key: Annotated[
            str,
            Header(min_length=1, max_length=128, alias="Idempotency-Key"),
        ],
        current_user: Annotated[
            StoredUserRecord,
            Depends(require_roles("farm_admin", "farm_operator")),
        ],
    ) -> JSONResponse:
        try:
            target_records = observation_reader.read_ingestion_batch(payload.ingestion_id)
        except ObservationReadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if not target_records:
            raise HTTPException(status_code=422, detail="Accepted ingestion contains no observations")
        farm_ids = {record.farm_id for record in target_records}
        flock_ids = {record.flock_id for record in target_records}
        if len(farm_ids) != 1 or len(flock_ids) != 1:
            raise HTTPException(status_code=422, detail="Ingestion must contain one farm and one flock")
        require_farm_access(next(iter(farm_ids)), current_user)

        try:
            result = prediction_run_service.start_run(
                ingestion_id=payload.ingestion_id,
                target_records=target_records,
                requested_by_user_id=current_user.user_id,
                idempotency_key=idempotency_key,
            )
        except PredictionRunConflict as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        except PredictionRunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None
        try:
            response_workflow_store.record_audit_once(
                AuditRecord(
                    event_id=f"prediction-run:{result.run.run_id}:created",
                    farm_id=result.run.farm_id,
                    actor_user_id=current_user.user_id,
                    action="prediction_run.created",
                    resource_type="prediction_run",
                    resource_id=result.run.run_id,
                    occurred_at=datetime.now(timezone.utc),
                    details={"ingestion_id": result.run.ingestion_id},
                )
            )
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        return JSONResponse(
            status_code=201 if result.created else 200,
            content=result.run.model_dump(mode="json"),
        )

    @application.get(
        f"{app_settings.api_prefix}/prediction-runs",
        tags=["prediction-runs"],
        response_model=list[PredictionRunResponse],
    )
    def list_prediction_runs(
        farm_id: Annotated[str, Query(min_length=1, max_length=128)],
        flock_id: Annotated[str, Query(min_length=1, max_length=128)],
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> list[PredictionRunResponse]:
        require_farm_access(farm_id, current_user)
        try:
            return prediction_run_service.list_runs_for_flock(farm_id, flock_id)
        except PredictionRunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/prediction-runs/by-ingestion/{{ingestion_id}}",
        tags=["prediction-runs"],
        response_model=PredictionRunResponse,
    )
    def get_latest_prediction_run_for_ingestion(
        ingestion_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> PredictionRunResponse:
        try:
            record = prediction_run_service.get_latest_run_for_ingestion(ingestion_id)
        except PredictionRunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        require_prediction_run_farm_access(record.farm_id, current_user)
        return record

    @application.get(
        f"{app_settings.api_prefix}/prediction-runs/{{run_id}}",
        tags=["prediction-runs"],
        response_model=PredictionRunResponse,
    )
    def get_prediction_run(
        run_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> PredictionRunResponse:
        try:
            record = prediction_run_service.get_run(run_id)
        except PredictionRunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        require_prediction_run_farm_access(record.farm_id, current_user)
        return record

    @application.get(
        f"{app_settings.api_prefix}/prediction-runs/{{run_id}}/predictions",
        tags=["prediction-runs"],
        response_model=PredictionRunResultsResponse,
    )
    def get_prediction_run_results(
        run_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> PredictionRunResultsResponse:
        try:
            record = prediction_run_service.get_run(run_id)
            require_prediction_run_farm_access(record.farm_id, current_user)
            return prediction_run_service.get_predictions(run_id)
        except PredictionRunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.post(
        f"{app_settings.api_prefix}/prediction-runs/{{run_id}}/investigations",
        tags=["investigation"],
        response_model=InvestigationRecord,
        status_code=201,
    )
    async def investigate_prediction_run(
        run_id: str,
        current_user: Annotated[
            StoredUserRecord,
            Depends(require_roles("farm_admin", "farm_operator")),
        ],
    ) -> InvestigationRecord:
        try:
            run = prediction_run_service.get_run(run_id)
            require_prediction_run_farm_access(run.farm_id, current_user)
            if run.status != "completed":
                raise HTTPException(
                    status_code=409,
                    detail="Only completed prediction runs can be investigated",
                )
            prediction_results = prediction_run_service.get_predictions(run.run_id)
            target_records = observation_reader.read_ingestion_batch(run.ingestion_id)
            if not target_records:
                raise HTTPException(status_code=409, detail="Prediction run has no target observations")
            prediction_by_id = {item.record_id: item for item in prediction_results.predictions}
            if set(prediction_by_id) != {item.record_id for item in target_records}:
                raise HTTPException(status_code=503, detail="Prediction evidence is unavailable")

            history_records = []
            for source_id in run.history_source_ids:
                if source_id == "synthetic-base":
                    continue
                if not source_id.startswith("ingestion:"):
                    raise HTTPException(status_code=503, detail="Prediction history is unavailable")
                history_ingestion_id = source_id.removeprefix("ingestion:")
                history_batch = observation_reader.read_ingestion_batch(history_ingestion_id)
                if any(
                    item.farm_id != run.farm_id or item.flock_id != run.flock_id
                    for item in history_batch
                ):
                    raise HTTPException(status_code=503, detail="Prediction history is unavailable")
                history_records.extend(history_batch)

            all_records = [*history_records, *target_records]
            record_ids = [item.record_id for item in all_records]
            timestamps_utc = [item.recorded_at.astimezone(timezone.utc) for item in all_records]
            if (
                len(record_ids) != len(set(record_ids))
                or len(timestamps_utc) != len(set(timestamps_utc))
            ):
                raise HTTPException(status_code=409, detail="Prediction evidence contains overlapping records")

            anomaly_predictions = [
                prediction_by_id[record.record_id]
                for record in target_records
                if prediction_by_id[record.record_id].is_anomaly
            ]
            selected_recent_records = (
                [
                    record
                    for record in target_records
                    if prediction_by_id[record.record_id].is_anomaly
                ][-MAX_OBSERVATIONS:]
                if anomaly_predictions
                else target_records[-MAX_OBSERVATIONS:]
            )
            if not selected_recent_records:
                raise HTTPException(status_code=409, detail="Prediction run has no investigation observations")

            first_recent_utc = selected_recent_records[0].recorded_at.astimezone(timezone.utc)
            prior_records = [
                item for item in all_records
                if item.recorded_at.astimezone(timezone.utc) < first_recent_utc
            ]
            prior_records.sort(
                key=lambda item: (
                    item.recorded_at.astimezone(timezone.utc),
                    item.source_id,
                    item.record_id,
                )
            )
            selected_history_records = prior_records[-MAX_HISTORY:]

            farm_snapshot = run.farm_configuration
            flock_snapshot = run.flock_configuration
            if not isinstance(farm_snapshot, dict) or not isinstance(flock_snapshot, dict):
                raise HTTPException(status_code=503, detail="Prediction configuration is unavailable")
            timezone_name = farm_snapshot.get("timezone")
            flock_type = flock_snapshot.get("flock_type")
            placement_date_value = flock_snapshot.get("placement_date")

            def to_investigation_observation(record):
                return Observation(
                    record_id=record.record_id,
                    recorded_at=record.recorded_at,
                    measurements={
                        name: float(getattr(record, name))
                        for name in MEASUREMENT_FIELDS
                    },
                )

            investigation_request = InvestigationRequest(
                farm=FarmContext(farm_id=run.farm_id, timezone=timezone_name),
                flock=FlockContext(
                    flock_id=run.flock_id,
                    flock_type=flock_type,
                    placement_date=placement_date_value,
                ),
                recent_observations=[
                    to_investigation_observation(item) for item in selected_recent_records
                ],
                historical_observations=[
                    to_investigation_observation(item) for item in selected_history_records
                ],
                anomaly=AnomalyEvidence(
                    is_anomaly=bool(anomaly_predictions),
                    anomaly_score=max(
                        (item.anomaly_score for item in anomaly_predictions),
                        default=max(item.anomaly_score for item in prediction_results.predictions),
                    ),
                    model_version=run.model_version,
                ),
            )
            recipients = workflow_notification_recipients(run.farm_id)
            now = datetime.now(timezone.utc)
            investigation_id = str(uuid.uuid4())
            record = InvestigationRecord(
                investigation_id=investigation_id,
                prediction_run_id=run.run_id,
                ingestion_id=run.ingestion_id,
                farm_id=run.farm_id,
                flock_id=run.flock_id,
                requested_by_user_id=current_user.user_id,
                request_metadata=InvestigationRequestMetadata(
                    target_record_ids=[item.record_id for item in target_records],
                    investigation_record_ids=[
                        item.record_id for item in [*selected_history_records, *selected_recent_records]
                    ],
                    anomaly_record_ids=[
                        item.record_id for item in prediction_results.predictions if item.is_anomaly
                    ],
                    history_source_ids=list(run.history_source_ids),
                ),
                status="pending",
                created_at=now,
            )
            response_workflow_store.begin_investigation(record)
            response_workflow_store.mark_investigation_running(investigation_id)
        except HTTPException:
            raise
        except PredictionRunError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        except ObservationReadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        except (TypeError, ValueError):
            raise HTTPException(status_code=503, detail="Investigation evidence is unavailable") from None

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
            failure = WorkflowFailure(code=exc.code, message=exc.message)
            try:
                return response_workflow_store.fail_investigation(
                    investigation_id,
                    failure,
                    recipients,
                )
            except ResponseWorkflowError as store_exc:
                raise HTTPException(status_code=store_exc.status_code, detail=store_exc.detail) from None
        except Exception as exc:
            logger.warning("Investigation processing failed (%s)", type(exc).__name__)
            failure = WorkflowFailure(
                code="investigation_failed",
                message="Investigation could not be completed. Retry later.",
            )
            try:
                return response_workflow_store.fail_investigation(
                    investigation_id,
                    failure,
                    recipients,
                )
            except ResponseWorkflowError as store_exc:
                raise HTTPException(status_code=store_exc.status_code, detail=store_exc.detail) from None

        try:
            persisted_response = result.model_copy(
                update={"investigation_id": investigation_id}
            )
            return response_workflow_store.finish_investigation(
                investigation_id,
                persisted_response,
                recipients,
            )
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/investigations",
        tags=["investigation"],
        response_model=list[InvestigationRecord],
    )
    def list_persisted_investigations(
        farm_id: Annotated[str, Query(min_length=1, max_length=128)],
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
        flock_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None,
    ) -> list[InvestigationRecord]:
        require_farm_access(farm_id, current_user)
        try:
            return response_workflow_store.list_investigations(farm_id, flock_id)
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/investigations/{{investigation_id}}",
        tags=["investigation"],
        response_model=InvestigationRecord,
    )
    def get_persisted_investigation(
        investigation_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> InvestigationRecord:
        try:
            record = response_workflow_store.get_investigation(investigation_id)
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if record is None:
            raise HTTPException(status_code=404, detail="Investigation was not found")
        require_prediction_run_farm_access(record.farm_id, current_user)
        return record

    @application.post(
        f"{app_settings.api_prefix}/incidents",
        tags=["incidents"],
        response_model=IncidentRecord,
        status_code=201,
    )
    def create_incident(
        payload: CreateIncidentRequest,
        current_user: Annotated[
            StoredUserRecord,
            Depends(require_roles("farm_admin", "farm_operator")),
        ],
    ) -> IncidentRecord:
        try:
            investigation = response_workflow_store.get_investigation(payload.investigation_id)
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if investigation is None:
            raise HTTPException(status_code=404, detail="Investigation was not found")
        require_prediction_run_farm_access(investigation.farm_id, current_user)
        if investigation.status != "completed" or investigation.response is None:
            raise HTTPException(status_code=409, detail="A completed investigation is required")
        hypotheses = investigation.response.hypotheses
        if payload.finding_index >= len(hypotheses):
            raise HTTPException(status_code=422, detail="The selected finding is unavailable")
        finding = hypotheses[payload.finding_index]
        valid_evidence_ids = {item.evidence_id for item in investigation.response.evidence}
        if not finding.evidence_ids or not set(finding.evidence_ids).issubset(valid_evidence_ids):
            raise HTTPException(status_code=409, detail="Finding evidence is unavailable")
        now = datetime.now(timezone.utc)
        incident = IncidentRecord(
            incident_id=str(uuid.uuid4()),
            farm_id=investigation.farm_id,
            flock_id=investigation.flock_id,
            prediction_run_id=investigation.prediction_run_id,
            investigation_id=investigation.investigation_id,
            finding_index=payload.finding_index,
            title=payload.title,
            description=payload.description,
            evidence_ids=list(finding.evidence_ids),
            status="open",
            created_at=now,
            updated_at=now,
            created_by_user_id=current_user.user_id,
        )
        try:
            return response_workflow_store.create_incident(
                incident,
                workflow_notification_recipients(investigation.farm_id),
            )
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/incidents",
        tags=["incidents"],
        response_model=list[IncidentRecord],
    )
    def list_incidents(
        farm_id: Annotated[str, Query(min_length=1, max_length=128)],
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> list[IncidentRecord]:
        require_farm_access(farm_id, current_user)
        try:
            return response_workflow_store.list_incidents(farm_id)
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/incidents/{{incident_id}}",
        tags=["incidents"],
        response_model=IncidentRecord,
    )
    def get_incident(
        incident_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> IncidentRecord:
        try:
            record = response_workflow_store.get_incident(incident_id)
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if record is None:
            raise HTTPException(status_code=404, detail="Incident was not found")
        require_prediction_run_farm_access(record.farm_id, current_user)
        return record

    @application.patch(
        f"{app_settings.api_prefix}/incidents/{{incident_id}}",
        tags=["incidents"],
        response_model=IncidentRecord,
    )
    def update_incident_status(
        incident_id: str,
        payload: UpdateIncidentStatusRequest,
        current_user: Annotated[
            StoredUserRecord,
            Depends(require_roles("farm_admin", "farm_operator")),
        ],
    ) -> IncidentRecord:
        try:
            current = response_workflow_store.get_incident(incident_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Incident was not found")
            require_prediction_run_farm_access(current.farm_id, current_user)
            updated = response_workflow_store.update_incident_status(
                incident_id,
                payload.status,
                current_user.user_id,
            )
            if updated is None:
                raise HTTPException(status_code=404, detail="Incident was not found")
            return updated
        except ResponseWorkflowConflict as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/notifications",
        tags=["notifications"],
    )
    def list_notifications(
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> list[NotificationRecord]:
        try:
            return response_workflow_store.list_notifications(
                current_user.user_id,
                set(current_user.authorized_farm_ids),
            )
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.patch(
        f"{app_settings.api_prefix}/notifications/{{notification_id}}/read",
        tags=["notifications"],
    )
    def mark_notification_read(
        notification_id: str,
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> NotificationRecord:
        try:
            record = response_workflow_store.mark_notification_read(
                notification_id,
                current_user.user_id,
                set(current_user.authorized_farm_ids),
            )
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None
        if record is None:
            raise HTTPException(status_code=404, detail="Notification was not found")
        return record

    @application.get(
        f"{app_settings.api_prefix}/farms/{{farm_id}}/audit",
        tags=["audit"],
    )
    def list_audit_events(
        farm_id: Annotated[str, PathParam(min_length=1, max_length=128)],
        current_user: Annotated[StoredUserRecord, Depends(get_current_user)],
    ) -> list:
        require_farm_access(farm_id, current_user)
        try:
            return response_workflow_store.list_audit_events(farm_id)
        except ResponseWorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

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
