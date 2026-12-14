"""Pydantic Settings and path configuration for Voice2Fix Backend Core."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_ENV_FILE = BACKEND_ROOT / ".env"
DEFAULT_DATA_DIR = BACKEND_ROOT / "data"
DEFAULT_SQLITE_PATH = DEFAULT_DATA_DIR / "voice2fix.db"
DEFAULT_QDRANT_PATH = DEFAULT_DATA_DIR / "qdrant_local"
DEFAULT_UPLOADS_DIR = DEFAULT_DATA_DIR / "uploads"
DEFAULT_TTS_CACHE_DIR = DEFAULT_DATA_DIR / "tts_cache"
DEFAULT_OMNIVOICE_MODEL_DIR = BACKEND_ROOT / "models" / "OmniVoice"
DEFAULT_OMNIVOICE_REF_AUDIO = BACKEND_ROOT / "assets" / "voice_reference" / "reference_voice.wav"
DEFAULT_OMNIVOICE_PROMPT_CACHE = BACKEND_ROOT / "assets" / "voice_reference" / "voice_prompt.pt"
DEFAULT_DATASETS_DIR = PROJECT_ROOT / "docs" / "datasets"


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # Core runtime
    app_env: str = Field(default="development")
    app_name: str = Field(default="Voice2Fix Civic Grievance API")
    public_base_url: str = Field(default="http://127.0.0.1:8000")

    # Database (SQLite WAL fallback + optional MongoDB mirror)
    database_url: str | None = Field(default=None)
    sqlite_path: Path = Field(default=DEFAULT_SQLITE_PATH)
    mongodb_uri: str | None = Field(default=None)
    mongodb_db_name: str = Field(default="voice2fix")

    # Vector store (Qdrant Cloud with local Qdrant fallback)
    vector_db: str = Field(default="qdrant")
    qdrant_url: str | None = Field(default=None)
    qdrant_api_key: str | None = Field(default=None)
    qdrant_local_path: Path = Field(default=DEFAULT_QDRANT_PATH)
    qdrant_collection: str = Field(default="grievances_v1")
    embed_provider: str = Field(default="hashed_384")
    embed_dim: int = Field(default=384)

    # Observability (Langfuse v5)
    langfuse_public_key: str | None = Field(default=None)
    langfuse_secret_key: str | None = Field(default=None)
    langfuse_base_url: str | None = Field(default=None)
    langfuse_host: str | None = Field(default=None)
    publish_demo_traces: bool = Field(default=True)

    # Media storage (Cloudinary + local uploads fallback)
    cloudinary_url: str | None = Field(default=None)
    cloudinary_cloud_name: str | None = Field(default=None)
    cloudinary_api_key: str | None = Field(default=None)
    cloudinary_api_secret: str | None = Field(default=None)
    uploads_dir: Path = Field(default=DEFAULT_UPLOADS_DIR)
    max_upload_bytes: int = Field(default=5 * 1024 * 1024)

    # Transactional Email (Brevo)
    brevo_sender_email: str | None = Field(
        default=None,
        validation_alias=AliasChoices("brevo_sende_email", "brevo_sender_email", "BREVO_SENDER_EMAIL"),
    )
    brevo_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("brevo_api_key", "BREVO_API_KEY"),
    )
    brevo_sender_name: str = Field(default="Voice2Fix Civic System")

    # LLM providers & per-agent key routing + multi-key backup pool
    llm_provider: str = Field(default="groq")
    groq_api_key: str | None = Field(default=None)
    groq_api_key_intake: str | None = Field(default=None)
    groq_api_key_arena: str | None = Field(default=None)
    groq_api_key_pillars: str | None = Field(default=None)
    groq_api_key_synth: str | None = Field(default=None)
    groq_api_key_extra: str | None = Field(default=None)
    groq_api_key_extra2: str | None = Field(default=None)
    groq_api_key_fallback: str | None = Field(default=None)
    openrouter_api_key: str | None = Field(default=None)
    openrouter_api_key_2: str | None = Field(default=None)
    gemini_api_key: str | None = Field(default=None)
    groq_stt_model: str = Field(default="whisper-large-v3")
    groq_fallback_stt_model: str = Field(default="whisper-large-v3-turbo")
    faster_whisper_model: str = Field(default="base")
    groq_llm_model: str = Field(default="openai/gpt-oss-120b")
    groq_fallback_llm_model: str = Field(default="openai/gpt-oss-20b")
    groq_fast_llm_model: str = Field(default="qwen/qwen3.8-27b")
    openrouter_model: str = Field(default="openrouter/auto")
    openrouter_vision_model: str = Field(default="openrouter/auto")
    gemini_model: str = Field(default="gemini-2.5-flash")

    # SLA & Action / Channels configuration
    sla_scan_interval_min: int = Field(default=15)
    sla_tz: str = Field(default="Asia/Kolkata")
    webhook_signing_default_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    whatsapp_mode: str = Field(default="SIMULATED")
    twilio_account_sid: str | None = Field(default=None)
    twilio_auth_token: str | None = Field(default=None)
    twilio_whatsapp_from: str | None = Field(default=None)

    # Security / Auth / Service tokens
    jwt_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=60 * 24 * 7)
    agent_token_intake: str | None = Field(default=None)
    agent_token_rag: str | None = Field(default=None)
    agent_token_duplicate: str | None = Field(default=None)
    agent_token_policy: str | None = Field(default=None)
    agent_token_predictive: str | None = Field(default=None)
    agent_token_action: str | None = Field(default=None)

    # Datasets & Voice Cloning TTS (k2-fsa/OmniVoice)
    datasets_dir: Path = Field(default=DEFAULT_DATASETS_DIR)
    omnivoice_enabled: bool = Field(default=False)
    omnivoice_model_path: str = Field(default=str(DEFAULT_OMNIVOICE_MODEL_DIR))
    omnivoice_ref_audio_path: Path = Field(default=DEFAULT_OMNIVOICE_REF_AUDIO)
    omnivoice_ref_text: str = Field(default="")
    omnivoice_prompt_cache_path: Path = Field(default=DEFAULT_OMNIVOICE_PROMPT_CACHE)
    omnivoice_num_step: int = Field(default=8)
    omnivoice_device: str = Field(default="cpu")
    tts_cache_dir: Path = Field(default=DEFAULT_TTS_CACHE_DIR)

    @model_validator(mode="after")
    def _normalize_derived(self) -> "Settings":
        if self.app_env.strip().lower() == "production":
            if (
                "jwt_secret" not in self.model_fields_set
                or len(self.jwt_secret) < 32
                or self.jwt_secret.strip().lower().startswith(("replace-", "change-", "your-"))
            ):
                raise ValueError("Production requires an explicitly configured JWT_SECRET of at least 32 characters.")
            if (
                "webhook_signing_default_secret" not in self.model_fields_set
                or len(self.webhook_signing_default_secret) < 32
                or self.webhook_signing_default_secret.strip().lower().startswith(("replace-", "change-", "your-"))
            ):
                raise ValueError("Production requires an explicitly configured WEBHOOK_SIGNING_DEFAULT_SECRET of at least 32 characters.")

        # Normalize Langfuse base URL / host symmetrically
        resolved_lf = self.langfuse_base_url or self.langfuse_host or "https://us.cloud.langfuse.com"
        self.langfuse_base_url = resolved_lf
        self.langfuse_host = resolved_lf

        # Ensure data directories exist
        self.sqlite_path = Path(self.sqlite_path)
        self.qdrant_local_path = Path(self.qdrant_local_path)
        self.uploads_dir = Path(self.uploads_dir)
        self.tts_cache_dir = Path(self.tts_cache_dir)
        self.omnivoice_ref_audio_path = Path(self.omnivoice_ref_audio_path)
        self.omnivoice_prompt_cache_path = Path(self.omnivoice_prompt_cache_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.qdrant_local_path.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.tts_cache_dir.mkdir(parents=True, exist_ok=True)

        if not self.database_url:
            db_posix = self.sqlite_path.resolve().as_posix()
            self.database_url = f"sqlite:///{db_posix}"

        # Respect offline test isolation when tests explicitly set APP_ENV=test & GROQ_API_KEY=""
        # without unsetting extra .env per-agent/backup keys individually.
        if (
            self.app_env == "test"
            and os.environ.get("GROQ_API_KEY") == ""
            and os.environ.get("ALLOW_LIVE_LLM_IN_TESTS") != "1"
        ):
            for field_name, env_name in (
                ("groq_api_key_intake", "GROQ_API_KEY_INTAKE"),
                ("groq_api_key_arena", "GROQ_API_KEY_ARENA"),
                ("groq_api_key_pillars", "GROQ_API_KEY_PILLARS"),
                ("groq_api_key_synth", "GROQ_API_KEY_SYNTH"),
                ("groq_api_key_extra", "GROQ_API_KEY_EXTRA"),
                ("groq_api_key_extra2", "GROQ_API_KEY_EXTRA2"),
                ("groq_api_key_fallback", "GROQ_API_KEY_FALLBACK"),
                ("openrouter_api_key", "OPENROUTER_API_KEY"),
                ("openrouter_api_key_2", "OPENROUTER_API_KEY_2"),
            ):
                if env_name not in os.environ:
                    setattr(self, field_name, None)

        return self

    @property
    def effective_database_url(self) -> str:
        assert self.database_url is not None
        return self.database_url

    @property
    def is_sqlite(self) -> bool:
        return self.effective_database_url.startswith("sqlite")

    @property
    def langfuse_configured(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key and self.langfuse_base_url)

    @property
    def cloudinary_configured(self) -> bool:
        return bool(
            self.cloudinary_url
            or (self.cloudinary_cloud_name and self.cloudinary_api_key and self.cloudinary_api_secret)
        )

    @property
    def brevo_configured(self) -> bool:
        return bool(self.brevo_sender_email and self.brevo_api_key)

    def agent_static_tokens(self) -> dict[str, str]:
        mapping: dict[str, str | None] = {
            "intake": self.agent_token_intake,
            "rag": self.agent_token_rag,
            "duplicate": self.agent_token_duplicate,
            "policy": self.agent_token_policy,
            "predictive": self.agent_token_predictive,
            "action": self.agent_token_action,
        }
        return {k: v for k, v in mapping.items() if v}

    def export_sdk_env(self) -> None:
        """Expose key SDK environment variables without overwriting explicit process env."""
        pairs: dict[str, Any] = {
            "LANGFUSE_PUBLIC_KEY": self.langfuse_public_key,
            "LANGFUSE_SECRET_KEY": self.langfuse_secret_key,
            "LANGFUSE_BASE_URL": self.langfuse_base_url,
            "LANGFUSE_HOST": self.langfuse_host,
            "CLOUDINARY_URL": self.cloudinary_url,
            "CLOUDINARY_CLOUD_NAME": self.cloudinary_cloud_name,
            "CLOUDINARY_API_KEY": self.cloudinary_api_key,
            "CLOUDINARY_API_SECRET": self.cloudinary_api_secret,
        }
        for key, val in pairs.items():
            if val and not os.environ.get(key):
                os.environ[key] = str(val)
        os.environ["LANGFUSE_TRACING_ENABLED"] = "true" if self.langfuse_configured else "false"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    settings = Settings()
    settings.export_sdk_env()
    return settings
