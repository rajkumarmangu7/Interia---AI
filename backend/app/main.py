"""FastAPI application factory and entrypoint for Interia backend."""

import secrets
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.config.settings import get_settings
from app.database.mongodb import mongo_manager
from app.routes import (
    auth,
    designs,
    image_generation,
    presence,
    pricing,
    recommendations,
    room_analysis,
    similarity,
    uploads,
    users,
)
from app.utils.exceptions import InteriaException
from app.utils.file_handler import ensure_storage_directories
from app.utils.logger import get_logger, setup_logging
from app.utils.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_PROGRESS,
    HTTP_REQUESTS_TOTAL,
    update_process_metrics,
)

settings = get_settings()
setup_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage startup (storage dirs, MongoDB connection) and shutdown cleanup."""
    ensure_storage_directories()
    if settings.environment != "test":
        try:
            mongo_manager.connect()
        except InteriaException as exc:
            logger.warning("Startup DB connection warning: %s", exc.message)
    yield
    if settings.environment != "test":
        mongo_manager.disconnect()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app_settings = get_settings()
    ensure_storage_directories()

    application = FastAPI(
        title=app_settings.app_name,
        version=app_settings.app_version,
        description=(
            "Backend REST API for Interia – Smart Interior Design Assistant. "
            "Provides JWT authentication, room image uploads, Groq Vision room analysis, "
            "Groq LLM interior design recommendations, CLIP + FAISS similarity search, "
            "separate image-to-image generation, and MongoDB-backed design management."
        ),
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # CORS configuration for future React/Vite frontend
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Prometheus HTTP metrics middleware (tracks requests, response time, error rate)
    @application.middleware("http")
    async def prometheus_metrics_middleware(request: Request, call_next):
        if request.url.path == "/metrics" or request.url.path.startswith(f"{app_settings.api_prefix}/presence/"):
            return await call_next(request)
        method = request.method
        start = time.perf_counter()
        HTTP_REQUESTS_IN_PROGRESS.inc()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            route = request.scope.get("route")
            path_label = getattr(route, "path", None) or request.url.path
            # Collapse unmatched paths to avoid high-cardinality metric labels
            if route is None and path_label.startswith("/media/"):
                path_label = "/media/*"
            elif route is None and status_code == 404:
                path_label = "/unmatched"
            HTTP_REQUESTS_TOTAL.labels(
                method=method,
                path=path_label,
                status=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=method,
                path=path_label,
            ).observe(duration)
            HTTP_REQUESTS_IN_PROGRESS.dec()

    # Exception handlers with clean JSON structure (never leaks secrets or stack traces)
    @application.exception_handler(InteriaException)
    async def handle_interia_exception(_request: Request, exc: InteriaException) -> JSONResponse:
        content = {
            "error": {
                "code": exc.error_code,
                "message": exc.message,
            }
        }
        if exc.details is not None:
            content["error"]["details"] = exc.details
        return JSONResponse(status_code=exc.status_code, content=content)

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "validation_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed.",
                    "details": sanitized_errors,
                }
            },
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal server error occurred.",
                }
            },
        )

    # Register API routers
    prefix = app_settings.api_prefix
    application.include_router(auth.router, prefix=prefix)
    application.include_router(users.router, prefix=prefix)
    application.include_router(uploads.router, prefix=prefix)
    application.include_router(room_analysis.router, prefix=prefix)
    application.include_router(recommendations.router, prefix=prefix)
    application.include_router(pricing.router, prefix=prefix)
    application.include_router(similarity.router, prefix=prefix)
    application.include_router(image_generation.router, prefix=prefix)
    application.include_router(designs.router, prefix=prefix)
    application.include_router(presence.router, prefix=prefix)

    # Serve uploaded, generated, and reference images over /media/*
    application.mount(
        "/media/uploads",
        StaticFiles(directory=str(app_settings.upload_path)),
        name="media_uploads",
    )
    application.mount(
        "/media/reference_images",
        StaticFiles(directory=str(app_settings.reference_images_path)),
        name="media_reference_images",
    )

    @application.get("/", tags=["Health"])
    def root() -> dict:
        return {
            "service": app_settings.app_name,
            "version": app_settings.app_version,
            "status": "running",
        }

    @application.get("/health", tags=["Health"])
    def health_check() -> dict:
        db_ok = mongo_manager.ping()
        return {
            "status": "healthy" if db_ok else "degraded",
            "database": "connected" if db_ok else "disconnected",
            "groq_configured": bool(app_settings.groq_api_key),
            "gemini_configured": bool(app_settings.gemini_api_key),
            "image_gen_provider": app_settings.image_gen_provider,
            "image_gen_configured": image_generation.image_generation_service.get_status().configured,
        }

    @application.get("/metrics", tags=["Monitoring"], include_in_schema=False)
    def prometheus_metrics(request: Request) -> Response:
        configured_token = (app_settings.metrics_auth_token or "").strip()
        if configured_token:
            auth_header = request.headers.get("Authorization", "")
            expected = f"Bearer {configured_token}"
            if not secrets.compare_digest(auth_header, expected):
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"error": {"code": "UNAUTHORIZED", "message": "Invalid metrics token."}},
                )
        update_process_metrics()
        presence.refresh_active_users_gauge()
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return application


app = create_app()
