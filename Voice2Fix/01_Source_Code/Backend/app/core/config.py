"""Pydantic Settings and path configuration for Voice2Fix Backend Core."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_ENV_FILE = BACKEND_ROOT / ".env"
DEFAULT_DATA_DIR = BACKEND_ROOT / "data"
DEFAULT_QDRANT_PATH = DEFAULT_DATA_DIR / "qdrant_local"
DEFAULT_UPLOADS_DIR = DEFAULT_DATA_DIR / "uploads"
DEFAULT_DATASETS_DIR = PROJECT_ROOT / "Database" / "datasets"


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

    # Database (MongoDB Atlas primary & only operational store)
    mongodb_uri: str | None = Field(default=None)
    mongodb_db_name: str = Field(default="voice2fix")
    # Redis L2 cache, LLM cooldowns, conversation/intent hot cache & event pub/sub
    redis_url: str | None = Field(default=None)
    redis_enabled: bool = Field(default=True)
    redis_key_prefix: str = Field(default="v2f")
    redis_socket_timeout_s: float = Field(default=2.0, ge=0.2, le=10.0)
    redis_l1_max_entries: int = Field(default=4096, ge=128, le=50000)
    cors_allowed_origins: str = Field(default="")
    demo_synthetic_evidence: bool = Field(default=False)
    demo_mock_actions: bool = Field(default=True)

    # Vector store (Qdrant Cloud with local Qdrant fallback)
    intake_encryption_key: str | None = None
    intake_routing_enabled: bool = False
    intake_embedding_model: str | None = None
    intake_embedding_key: str | None = None
    max_clarification_turns: int = Field(default=3, ge=1, le=8)
    vector_db: str = Field(default="qdrant")
    qdrant_url: str | None = Field(default=None)
    qdrant_api_key: str | None = Field(default=None)
    qdrant_local_path: Path = Field(default=DEFAULT_QDRANT_PATH)
    qdrant_collection: str = Field(default="grievances_v1")
    embed_provider: str = Field(default="hashed_384")
    embed_dim: int = Field(default=384)
    embedding_api_url: str | None = Field(default=None)
    embedding_api_key: str | None = Field(default=None)
    embedding_model: str | None = Field(default=None)
    embedding_dim: int | None = Field(default=None)

    # Observability (Langfuse v5)
    langfuse_public_key: str | None = Field(default=None)
    langfuse_secret_key: str | None = Field(default=None)
    langfuse_base_url: str | None = Field(default=None)
    langfuse_host: str | None = Field(default=None)
    publish_demo_traces: bool = Field(default=False)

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
    # "auto" prefers Gemini when GEMINI_API_KEY is set, else Groq -> OpenRouter.
    llm_provider: str = Field(default="auto")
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
    gemini_api_key_2: str | None = Field(default=None)
    gemini_api_key_3: str | None = Field(default=None)
    groq_llm_model: str = Field(default="openai/gpt-oss-120b")
    groq_fallback_llm_model: str = Field(default="openai/gpt-oss-20b")
    groq_fast_llm_model: str = Field(default="qwen/qwen3.8-27b")
    openrouter_model: str = Field(default="openrouter/auto")
    openrouter_vision_model: str = Field(default="openrouter/auto")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_live_model: str = Field(default="gemini-3.1-flash-live-preview")
    gemini_live_fallback_model: str = Field(default="gemini-3.8-live")
    gemini_tts_model: str = Field(default="gemini-3.8-flash-lite-tts")
    gemini_tts_fallback_model: str = Field(default="gemini-3.1-flash-tts-preview")
    gemini_stt_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_voice_name: str = Field(default="Aoede")
    voice_stt_profile: str = Field(default="balanced")
    voice_stt_silence_ms: int = Field(default=800, ge=100, le=5000)
    voice_tts_keepalive: bool = Field(default=True)
    voice_realtime_enabled: bool = Field(default=False)
    voice_stt_engine: str = Field(default="groq_whisper")
    voice_stt_mode: str = Field(default="accuracy")
    voice_openrouter_audio_rescue: bool = Field(default=False)
    voice_openrouter_audio_model: str = Field(default="google/gemini-3.5-flash-lite")
    voice_tts_engine: str = Field(default="local_device")
    voice_max_turn_seconds: int = Field(default=25, ge=5, le=120)
    voice_max_sessions_per_user: int = Field(default=1, ge=1, le=10)
    voice_max_queue_ms: int = Field(default=400, ge=50, le=5000)
    livekit_url: str | None = Field(default=None)
    livekit_api_key: str | None = Field(default=None)
    livekit_api_secret: str | None = Field(default=None)
    webrtc_ice_servers: str = Field(default="stun:stun.l.google.com:19302")

    # SLA & Action / Channels configuration
    sla_scan_interval_min: int = Field(default=15)
    # Extension 07: how long each level gets, and the demo clock (never active in production).
    escalation_auto_enabled: bool = Field(default=True)
    escalation_duty_hours: int = Field(default=72, ge=1)
    escalation_supervisor_hours: int = Field(default=48, ge=1)
    escalation_senior_hours: int = Field(default=24, ge=1)
    escalation_demo_enabled: bool = Field(default=False)
    # Extension 03: a task is locked after more transfers than this, inside the window, with no progress.
    # Extension 04: field verification
    evidence_storage_backend: str = Field(default="mongo", pattern="^(mongo|local)$")
    # Ask every configured vision provider and report disagreements (costs one call per provider).
    vision_cross_check: bool = Field(default=False)
    evidence_location_match_m: int = Field(default=100, ge=1)
    evidence_location_approx_m: int = Field(default=300, ge=1)
    evidence_phash_max_distance: int = Field(default=6, ge=0, le=32)
    evidence_copy_correlation: float = Field(default=0.9, ge=0.5, le=1.0)
    evidence_response_hours: int = Field(default=24, ge=1)
    evidence_reminder_hours: int = Field(default=6, ge=1)
    evidence_max_reminders: int = Field(default=2, ge=0)
    evidence_demo_enabled: bool = Field(default=False)
    recurrence_radius_m: int = Field(default=150, ge=1)
    recurrence_text_similarity: int = Field(default=70, ge=0, le=100)
    # Reports this close together are one incident; this far apart they are clearly separate.
    hotspot_burst_window_days: int = Field(default=7, ge=1, le=90)
    hotspot_distinct_gap_days: int = Field(default=30, ge=2, le=365)
    repair_durability_window_days: int = Field(default=30, ge=1, le=365)
    repair_reinspection_sla_hours: int = Field(default=24, ge=1, le=720)

    # Civic Impact Intelligence: demonstration weights and bands, not official standards
    civic_weight_severity: float = Field(default=0.30, ge=0)
    civic_weight_urgency: float = Field(default=0.25, ge=0)
    civic_weight_population: float = Field(default=0.20, ge=0)
    civic_weight_vulnerability: float = Field(default=0.15, ge=0)
    civic_weight_recurrence: float = Field(default=0.10, ge=0)
    civic_band_critical: float = Field(default=80, ge=0, le=100)
    civic_band_high: float = Field(default=60, ge=0, le=100)
    civic_band_medium: float = Field(default=40, ge=0, le=100)
    civic_sla_warning_hours: int = Field(default=24, ge=1)
    civic_synthetic_history_enabled: bool = Field(default=True)

    @property
    def civic_uses_synthetic_history(self) -> bool:
        """The synthetic archive never informs a production score."""
        return self.civic_synthetic_history_enabled and self.app_env.strip().lower() != "production"

    # Extension 05: citizen follow-ups run by the background worker.
    followup_auto_enabled: bool = True
    followup_idle_minutes: int = Field(default=30, ge=0, le=10080)
    followup_max_age_days: int = Field(default=7, ge=1, le=365)
    # Parent department orchestration
    parent_nodal_department_id: str = Field(default="D020")  # District Grievance Coordination Cell
    parent_auto_orchestrate: bool = Field(default=True)
    parent_closure_approval_required: bool = Field(default=True)

    task_loop_max_transfers: int = Field(default=3, ge=1)
    task_loop_window_days: int = Field(default=7, ge=1)
    sla_tz: str = Field(default="Asia/Kolkata")
    webhook_signing_default_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    whatsapp_mode: str = Field(default="SIMULATED")
    green_api_url: str = Field(default="https://api.greenapi.com")
    green_api_instance_id: str | None = Field(default=None)
    green_api_token: str | None = Field(default=None)
    green_api_webhook_token: str | None = Field(default=None)
    green_api_poll_enabled: bool = Field(default=True)
    green_api_poll_timeout_s: int = Field(default=15, ge=5, le=45)
    twilio_account_sid: str | None = Field(default=None)
    twilio_auth_token: str | None = Field(default=None)
    twilio_whatsapp_from: str | None = Field(default=None)

    # Exotel Calling AI Grievance Agent
    exotel_calling_enabled: bool = Field(default=False)
    exotel_account_sid: str | None = Field(default=None)
    exotel_api_key: str | None = Field(default=None)
    exotel_api_token: str | None = Field(default=None)
    exotel_subdomain: str = Field(default="api.in.exotel.com")
    exotel_caller_id: str | None = Field(default=None)
    exotel_app_id: str | None = Field(default=None)
    exotel_flow_url: str | None = Field(default=None)
    exotel_webhook_token: str | None = Field(default=None)
    exotel_recording_enabled: bool = Field(default=True)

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

    # Hybrid NLP + LLM Intelligence Engine feature flags
    hybrid_nlp_enabled: bool = True
    spacy_model_en: str = "en_core_web_sm"
    hybrid_prefer_gemini: bool = True
    hybrid_min_confidence: float = Field(default=0.60, ge=0.1, le=0.99)

    # Datasets
    datasets_dir: Path = Field(default=DEFAULT_DATASETS_DIR)

    @model_validator(mode="after")
    def _normalize_derived(self) -> "Settings":
        if self.hotspot_distinct_gap_days <= self.hotspot_burst_window_days:
            raise ValueError("HOTSPOT_DISTINCT_GAP_DAYS must be greater than HOTSPOT_BURST_WINDOW_DAYS.")
        if self.embedding_dim is not None and self.embedding_dim <= 0:
            raise ValueError("EMBEDDING_DIM must be a positive integer.")
        self.voice_stt_profile = (self.voice_stt_profile or "balanced").strip().lower()
        if not self.voice_stt_profile:
            self.voice_stt_profile = "balanced"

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
        self.qdrant_local_path = Path(self.qdrant_local_path)
        self.uploads_dir = Path(self.uploads_dir)
        self.qdrant_local_path.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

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
                ("gemini_api_key", "GEMINI_API_KEY"),
                ("gemini_api_key_2", "GEMINI_API_KEY_2"),
                ("gemini_api_key_3", "GEMINI_API_KEY_3"),
            ):
                if env_name not in os.environ:
                    setattr(self, field_name, None)

        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in (self.cors_allowed_origins or "").split(",") if origin.strip()]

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

    @property
    def green_api_configured(self) -> bool:
        return bool(
            (self.green_api_url or "").strip()
            and (self.green_api_instance_id or "").strip()
            and (self.green_api_token or "").strip()
        )

    @property
    def exotel_configured(self) -> bool:
        return bool(
            (self.exotel_account_sid or "").strip()
            and (self.exotel_api_key or "").strip()
            and (self.exotel_api_token or "").strip()
            and (self.exotel_caller_id or "").strip()
        )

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
