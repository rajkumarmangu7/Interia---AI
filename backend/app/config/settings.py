"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized configuration for the Interia backend."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Interia API"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = True
    api_prefix: str = "/api"
    log_level: str = "INFO"
    # Optional bearer token to protect GET /metrics in production (empty = open for local scraping)
    metrics_auth_token: str = ""

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "interia_db"

    # JWT Security
    jwt_secret_key: str = Field(
        default="dev-insecure-secret-key-change-in-production-32chars",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=1440, ge=5, le=43200)

    # Storage paths
    upload_dir: str = "uploads"
    generated_images_dir: str = "uploads/generated"
    reference_images_dir: str = "reference_images"
    reference_metadata_file: str = "reference_images/metadata.json"
    faiss_index_dir: str = "faiss_index"
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    public_base_url: str = "http://localhost:8000"

    # Groq Vision & LLM
    groq_api_key: str = ""
    groq_vision_model: str = "qwen/qwen3.8-27b"
    groq_llm_model: str = "openai/gpt-oss-120b"
    # Groq Vision free/on_demand OTPM ceiling is 1,000 tokens/min on qwen/qwen3.8-27b;
    # keep default <= 950 so requests succeed reliably (override via env on paid tiers).
    groq_vision_max_tokens: int = Field(default=950, ge=256, le=4096)
    groq_timeout_seconds: int = Field(default=60, ge=5, le=300)

    # Gemini (Source-Based Renovation Price Research with Google Search Grounding)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: int = Field(default=60, ge=5, le=300)

    # Hugging Face CLIP
    clip_model_name: str = "openai/clip-vit-base-patch32"
    clip_device: Literal["auto", "cpu", "cuda"] = "auto"

    # Separate Free-Tier Image-to-Image Generation Provider (Cloudflare Workers AI)
    # NOTE: Stability AI and deprecated SD v1.5 models have been removed.
    image_gen_provider: str = "cloudflare"
    image_gen_timeout_seconds: int = Field(default=120, ge=10, le=300)

    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_img2img_model: str = "@cf/black-forest-labs/flux-2-klein-4b"
    cloudflare_api_base_url: str = "https://api.cloudflare.com/client/v4"
    cloudflare_output_width: int = Field(default=768, ge=256, le=1024)
    cloudflare_output_height: int = Field(default=768, ge=256, le=1024)

    @field_validator("public_base_url", "cloudflare_api_base_url")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("image_gen_provider", mode="before")
    @classmethod
    def normalize_image_gen_provider(cls, value: str) -> str:
        if not isinstance(value, str):
            return "cloudflare"
        cleaned = value.strip().lower()
        if cleaned.startswith("image_gen_provider="):
            cleaned = cleaned.split("=", 1)[1].strip().lower()
        return cleaned or "cloudflare"

    @field_validator("cloudflare_account_id", "cloudflare_api_token", "cloudflare_img2img_model", mode="before")
    @classmethod
    def normalize_cloudflare_setting(cls, value: str, info) -> str:
        if not isinstance(value, str):
            return "" if info.field_name != "cloudflare_img2img_model" else value
        cleaned = value.strip()
        expected_prefix = f"{info.field_name}="
        while cleaned.lower().startswith(expected_prefix.lower()):
            cleaned = cleaned.split("=", 1)[1].strip()
        return cleaned

    @field_validator("groq_api_key", "gemini_api_key", mode="before")
    @classmethod
    def normalize_api_key(cls, value: str, info) -> str:
        if not isinstance(value, str):
            return ""
        cleaned = value.strip()
        expected_prefix = f"{info.field_name}="
        while cleaned.lower().startswith(expected_prefix.lower()):
            cleaned = cleaned.split("=", 1)[1].strip()
        return cleaned

    @field_validator("groq_vision_model", "groq_llm_model", "gemini_model", mode="before")
    @classmethod
    def normalize_groq_model(cls, value: str, info) -> str:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        expected_prefix = f"{info.field_name}="
        while cleaned.lower().startswith(expected_prefix.lower()):
            cleaned = cleaned.split("=", 1)[1].strip()
        return cleaned

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def _resolve_path(self, configured: str) -> Path:
        path = Path(configured)
        return path if path.is_absolute() else (BACKEND_ROOT / path).resolve()

    @property
    def upload_path(self) -> Path:
        return self._resolve_path(self.upload_dir)

    @property
    def generated_images_path(self) -> Path:
        return self._resolve_path(self.generated_images_dir)

    @property
    def reference_images_path(self) -> Path:
        return self._resolve_path(self.reference_images_dir)

    @property
    def reference_metadata_path(self) -> Path:
        return self._resolve_path(self.reference_metadata_file)

    @property
    def faiss_index_path(self) -> Path:
        return self._resolve_path(self.faiss_index_dir)


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
