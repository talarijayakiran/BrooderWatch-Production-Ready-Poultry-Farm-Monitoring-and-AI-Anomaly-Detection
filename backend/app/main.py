from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator
from datetime import date
import logging
from typing import Annotated, Literal
import uuid

from fastapi import FastAPI, File, HTTPException, Path as PathParam, Query, UploadFile
from fastapi.responses import JSONResponse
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
from .services.csv_ingestion import load_ingestion, persist_ingestion, validate_csv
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
    observation_reader = ObservationReader(app_settings.storage_root)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        storage.ensure_directories()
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
    application.state.model_bundle = None
    application.state.model_error = None
    register_exception_handlers(application)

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

    @application.get(
        f"{app_settings.api_prefix}/farms",
        tags=["observations"],
        response_model=FarmListResponse,
    )
    def list_farms() -> FarmListResponse:
        try:
            return observation_reader.list_farms()
        except ObservationReadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from None

    @application.get(
        f"{app_settings.api_prefix}/farms/{{farm_id}}/flocks",
        tags=["observations"],
        response_model=FlockListResponse,
    )
    def list_flocks(
        farm_id: Annotated[str, PathParam(min_length=1, max_length=128)],
    ) -> FlockListResponse:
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
        farm_id: Annotated[str, PathParam(min_length=1, max_length=128)],
        flock_id: Annotated[str, Query(min_length=1, max_length=128)],
        source_id: str | None = Query(default=None, max_length=64),
        start_date: date | None = Query(default=None),
        end_date: date | None = Query(default=None),
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
        sort: Literal["asc", "desc"] = "desc",
    ) -> ObservationPage:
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
    async def upload_csv(file: UploadFile = File(...)) -> JSONResponse:
        filename = file.filename or ""
        if not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=415, detail="Only .csv files are supported")

        content = await file.read(app_settings.max_upload_size_bytes + 1)
        if len(content) > app_settings.max_upload_size_bytes:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds the configured size limit")

        validation_result = validate_csv(content)
        ingestion = persist_ingestion(
            storage,
            filename,
            content,
            validation_result,
        )
        status_code = 201 if validation_result.is_valid else 422
        return JSONResponse(status_code=status_code, content=ingestion)

    @application.get(
        f"{app_settings.api_prefix}/ingestions/{{ingestion_id}}",
        tags=["ingestion"],
    )
    async def get_ingestion(ingestion_id: str) -> dict[str, object]:
        try:
            uuid.UUID(ingestion_id)
            return load_ingestion(storage, ingestion_id)
        except (ValueError, FileNotFoundError):
            raise HTTPException(status_code=404, detail="Ingestion was not found") from None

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
    async def model_status() -> dict[str, object]:
        bundle = require_model()
        return {
            "status": "ready",
            "model_version": bundle.metadata["model_version"],
            "feature_count": bundle.metadata["feature_count"],
        }

    @application.get(f"{app_settings.api_prefix}/model/metadata", tags=["anomaly-detection"])
    async def model_metadata() -> dict[str, object]:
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
    async def model_predictions() -> PredictionBatchResponse:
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
        return PredictionBatchResponse(
            model_version=str(bundle.metadata["model_version"]),
            prediction_count=len(predictions),
            predictions=predictions,
        )

    @application.post(
        f"{app_settings.api_prefix}/investigations",
        tags=["investigation"],
        response_model=InvestigationResponse,
    )
    async def create_investigation(
        investigation_request: InvestigationRequest,
    ) -> InvestigationResponse | JSONResponse:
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
