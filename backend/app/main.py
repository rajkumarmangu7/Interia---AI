"""FastAPI application factory and entrypoint for Interia backend."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config.settings import get_settings
from app.database.mongodb import mongo_manager
from app.routes import (
    auth,
    designs,
    image_generation,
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

    return application


app = create_app()
