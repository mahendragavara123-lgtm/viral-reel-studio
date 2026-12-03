"""Application configuration loaded from environment variables (.env supported)."""
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    env: Literal["development", "production", "test"] = "development"
    secret_key: str = Field(default="dev-insecure-change-me", min_length=16)
    database_url: str = "postgresql+psycopg://vrs:vrs_dev_pw@localhost:5432/viral_reel_studio"
    redis_url: str = "redis://localhost:6379/0"

    # CORS / cookies
    cors_origins: str = "http://localhost:3000"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    session_hours: int = 24 * 7
    public_api_base: str = Field("", validate_default=True)  # e.g. https://api.example.com ; empty = relative URLs (/api/...)

    # Storage
    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: Path = BASE_DIR / "data" / "storage"
    work_dir: Path = BASE_DIR / "data" / "work"
    s3_bucket: str = ""
    s3_region: str = "auto"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    signed_url_ttl: int = 3600 * 6

    # Limits
    max_upload_mb: int = 1024
    max_video_seconds: int = 60 * 20
    max_image_mb: int = 10
    max_audio_mb: int = 50

    # AI provider: "auto" picks anthropic -> openai -> ollama -> rules depending on what is configured
    ai_provider: Literal["auto", "anthropic", "openai", "ollama", "rules"] = "auto"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    ollama_base_url: str = ""  # e.g. http://localhost:11434
    ollama_model: str = "llama3.1"

    # Engines
    whisper_model: str = "small"  # faster-whisper name ("small", "base"...) or a local directory
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_threads: int = 4
    ffmpeg_preset: str = "veryfast"
    ffmpeg_threads: int = 0
    hyperframes_bin: str = str(BASE_DIR / "motion" / "node_modules" / ".bin" / "hyperframes")
    chrome_path: str = ""  # passed to HyperFrames as PUPPETEER_EXECUTABLE_PATH
    edge_tts_enabled: bool = True
    job_timeout_seconds: int = 60 * 60

    @field_validator("database_url")
    @classmethod
    def _normalise_db(cls, v: str) -> str:
        # Render/Heroku/Railway hand out postgres:// URLs; SQLAlchemy needs an explicit driver.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("public_api_base")
    @classmethod
    def _default_public_base(cls, v: str) -> str:
        # On Render, a web service knows its own public URL; use it unless set explicitly.
        return v or os.environ.get("RENDER_EXTERNAL_URL", "")

    public_api_base_file: str = ""  # optional: file holding the public API URL (written by the laptop tunnel helper)

    def public_base(self) -> str:
        """Public URL of this API, for links the browser opens directly (uploads, media). Read from
        PUBLIC_API_BASE_FILE on every call when set, because a free tunnel gets a new URL each time it starts."""
        if self.public_api_base_file:
            try:
                v = Path(self.public_api_base_file).read_text().strip()
                if v.startswith("https://"):
                    return v.rstrip("/")
            except OSError:
                pass
        return self.public_api_base.rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.env == "production" and s.secret_key.startswith("dev-insecure"):
        raise RuntimeError("SECRET_KEY must be set in production")
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    s.work_dir.mkdir(parents=True, exist_ok=True)
    return s
