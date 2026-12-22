"""Pipecat 1.19.0 + Gemini Live + Silero VAD + SmallWebRTC voice pipeline.

Safety invariant: voice tools are strictly read-only or draft-preparing only.
No voice tool may ever submit, confirm, assign, or close a grievance ticket.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from google.genai import types
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.services.google.gemini_live.llm import (
    ContextWindowCompressionParams,
    GeminiLiveLLMService,
    GeminiModalities,
    GeminiVADParams,
)
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.turns.user_start import VADUserTurnStartStrategy
from pipecat.turns.user_stop import SpeechTimeoutUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from starlette.concurrency import run_in_threadpool

from app.agents.intake.agent import process_intake_message
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.db.models import CategoryMaster, Ticket, User

from .config import CONFIG, clamp_silence_ms, normalize_keyterms, recognition_locale

log = logging.getLogger("voice2fix.voice.pipecat")

_LANGUAGE_ENUM_MAP: dict[str, Language] = {
    "mr-IN": Language.MR_IN,
    "hi-IN": Language.HI_IN,
    "en-IN": Language.EN_IN,
}


def resolve_pipecat_language(language_mode: str | None) -> Language:
    """Map BCP-47 preference to Pipecat Language enum (defaults to en-IN for auto)."""
    tag = recognition_locale(language_mode)
    return _LANGUAGE_ENUM_MAP.get(tag, Language.EN_IN)


def create_silero_vad(silence_ms: int = 1000) -> SileroVADAnalyzer:
    """Create a 16 kHz Silero ONNX VAD analyzer tuned for Indian civic voice intake."""
    eff_silence = clamp_silence_ms(silence_ms, CONFIG.silence_ms)
    params = VADParams(
        confidence=CONFIG.vad_confidence,
        start_secs=CONFIG.vad_start_secs,
        stop_secs=max(0.5, min(3.0, eff_silence / 1000.0)),
        min_volume=CONFIG.vad_min_volume,
    )
    vad = SileroVADAnalyzer(params=params)
    vad.set_sample_rate(CONFIG.rate)
    return vad


def build_system_instruction(
    language_mode: str,
    keyterms: Sequence[str],
    user_name: str = "",
) -> str:
    """Compose grounded, confirmation-safe system prompt for Gemini Live."""
    eff_lang = recognition_locale(language_mode)
    terms = normalize_keyterms(keyterms)
    lang_rule = {
        "mr-IN": "Respond naturally in Marathi (Devanagari script) unless the citizen switches language.",
        "hi-IN": "Respond naturally in Hindi (Devanagari script) unless the citizen switches language.",
        "en-IN": "Respond naturally in clear Indian English unless the citizen switches language.",
    }.get(
        eff_lang,
        "Mirror the citizen's spoken language (Marathi, Hindi, or English). Preserve Marathi and Hindi in Devanagari.",
    )
    greeting_ctx = f" The signed-in citizen's name is {user_name.strip()}." if user_name.strip() else ""
    vocab = f" Local civic vocabulary: {', '.join(terms[:35])}." if terms else ""
    return (
        "You are Voice2Fix, the official civic grievance voice assistant for Nanded."
        f"{greeting_ctx} "
        "Keep every spoken reply concise (1 to 3 short sentences), warm, and actionable. "
        f"{lang_rule} "
        "STRICT RULES: "
        "(1) Never invent ticket IDs, names, ward numbers, locations, dates, SLA estimates, or statuses — "
        "always call the provided tools for live database data. "
        "(2) You may ONLY prepare or update an editable grievance DRAFT via prepare_grievance_draft. "
        "You CANNOT submit, confirm, assign, or close any grievance ticket. "
        "(3) Whenever a draft is prepared or updated, read back the key details (issue, category, location) "
        "and explicitly ask the citizen to review and tap Confirm on screen to submit."
        f"{vocab}"
    )


def _lookup_my_tickets_sync(user_id: str, limit: int) -> dict[str, Any]:
    capped = max(1, min(10, int(limit or 5)))
    with get_session_factory()() as db:
        rows = (
            db.query(Ticket)
            .filter(Ticket.user_id == user_id)
            .order_by(Ticket.created_at.desc())
            .limit(capped)
            .all()
        )
        items: list[dict[str, Any]] = []
        for t in rows:
            restricted = bool(t.restricted or t.sensitive or t.identity_hiding)
            items.append(
                {
                    "ticket_id": t.ticket_id,
                    "category": t.category,
                    "subcategory": "Restricted" if restricted else t.subcategory,
                    "department": t.department,
                    "status": t.status,
                    "priority_band": t.priority_band,
                    "summary": "[RESTRICTED CASE]" if restricted else (t.summary_en or t.description_scrubbed or "")[:180],
                    "location": "Restricted" if restricted else (t.location or t.broad_location_locality or ""),
                    "sla_deadline": t.sla_deadline.isoformat() if t.sla_deadline else None,
                    "updated_at": t.updated_at.isoformat() if t.updated_at else None,
                }
            )
        return {"count": len(items), "tickets": items}


def _get_civic_categories_sync() -> dict[str, Any]:
    with get_session_factory()() as db:
        rows = db.query(CategoryMaster).order_by(CategoryMaster.category.asc()).limit(60).all()
        return {
            "count": len(rows),
            "categories": [
                {
                    "category_id": r.category_id,
                    "category": r.category,
                    "subcategory": r.subcategory,
                    "department": r.responsible_department,
                    "sla_days": r.sla_days,
                }
                for r in rows
            ],
        }


def _prepare_grievance_draft_sync(
    user_id: str,
    session_id: str,
    description: str,
    location: str,
    language: str,
) -> dict[str, Any]:
    desc_clean = " ".join(str(description or "").split()).strip()
    loc_clean = " ".join(str(location or "").split()).strip()
    if not desc_clean:
        return {"error": "Description is required to prepare a grievance draft."}
    combined = f"{desc_clean}. Location: {loc_clean}" if loc_clean and loc_clean.lower() not in desc_clean.lower() else desc_clean
    if len(combined) > 1500:
        combined = combined[:1500].rsplit(" ", 1)[0]
    lang_hint = recognition_locale(language)
    short_hint = lang_hint.split("-")[0] if lang_hint != "auto" else None

    with get_session_factory()() as db:
        user = db.query(User).filter(User.user_id == user_id).first()
        if user is None:
            return {"error": "Authenticated user account was not found."}
        result = process_intake_message(
            db,
            user=user,
            text=combined,
            session_id=session_id,
            language_hint=short_hint,
            response_language=short_hint,
            source_mode="VOICE",
        )
        draft = result.get("draft") if isinstance(result, dict) else None
        if not isinstance(draft, dict):
            return {
                "requires_citizen_confirmation": True,
                "status": "needs_more_details",
                "reply": str(result.get("reply") or result.get("message") or "")[:400] if isinstance(result, dict) else "",
            }
        return {
            "draft_id": draft.get("draft_id"),
            "status": draft.get("status"),
            "category": draft.get("category"),
            "subcategory": draft.get("subcategory"),
            "location": draft.get("location"),
            "urgency": draft.get("urgency"),
            "missing_details": draft.get("missing_details") or draft.get("missing_details_json") or [],
            "requires_citizen_confirmation": True,
            "note": "Draft saved only. Ask citizen to review and confirm on screen before submitting.",
            "reply": str(result.get("reply") or result.get("message") or "")[:400],
        }


def build_civic_tools(user_id: str, session_id: str) -> tuple[ToolsSchema, dict[str, Any]]:
    """Return validated read-only / draft-safe ToolsSchema and async handler registry.

    Explicitly omits any ticket submission, confirmation, assignment, or deletion tool.
    """
    lookup_schema = FunctionSchema(
        name="lookup_my_tickets",
        description="Read the authenticated citizen's real submitted grievance tickets from the database (read-only).",
        properties={
            "limit": {
                "type": "integer",
                "description": "Maximum number of recent tickets to return (1 to 10).",
            }
        },
        required=[],
    )
    categories_schema = FunctionSchema(
        name="get_civic_categories",
        description="Read the live civic Category Master catalog of departments, subcategories, and SLA days.",
        properties={},
        required=[],
    )
    draft_schema = FunctionSchema(
        name="prepare_grievance_draft",
        description=(
            "Create or update an editable grievance DRAFT from the citizen's spoken issue and location. "
            "Never submits or confirms a final ticket — the citizen must explicitly confirm on screen."
        ),
        properties={
            "description": {
                "type": "string",
                "description": "Verbatim description of the civic problem reported by the citizen.",
            },
            "location": {
                "type": "string",
                "description": "Location, ward, landmark, or area only if stated by the citizen.",
            },
            "language": {
                "type": "string",
                "description": "Spoken language hint: mr-IN, hi-IN, en-IN, or auto.",
            },
        },
        required=["description"],
    )

    async def handle_lookup_my_tickets(params: FunctionCallParams) -> None:
        raw_limit = params.arguments.get("limit", 5)
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            limit = 5
        try:
            data = await run_in_threadpool(_lookup_my_tickets_sync, user_id, limit)
        except Exception as exc:
            log.warning("voice_tool_lookup_failed type=%s", type(exc).__name__)
            data = {"error": "Unable to read tickets right now."}
        await params.result_callback(data)

    async def handle_get_civic_categories(params: FunctionCallParams) -> None:
        try:
            data = await run_in_threadpool(_get_civic_categories_sync)
        except Exception as exc:
            log.warning("voice_tool_categories_failed type=%s", type(exc).__name__)
            data = {"error": "Unable to read civic categories right now."}
        await params.result_callback(data)

    async def handle_prepare_grievance_draft(params: FunctionCallParams) -> None:
        description = str(params.arguments.get("description") or "")
        location = str(params.arguments.get("location") or "")
        language = str(params.arguments.get("language") or "auto")
        try:
            data = await run_in_threadpool(
                _prepare_grievance_draft_sync,
                user_id,
                session_id,
                description,
                location,
                language,
            )
        except ValueError as exc:
            data = {"error": str(exc), "requires_citizen_confirmation": True}
        except Exception as exc:
            log.warning("voice_tool_draft_failed type=%s", type(exc).__name__)
            data = {"error": "Unable to save draft right now.", "requires_citizen_confirmation": True}
        await params.result_callback(data)

    tools = ToolsSchema(standard_tools=[lookup_schema, categories_schema, draft_schema])
    handlers = {
        "lookup_my_tickets": handle_lookup_my_tickets,
        "get_civic_categories": handle_get_civic_categories,
        "prepare_grievance_draft": handle_prepare_grievance_draft,
    }
    return tools, handlers


def create_gemini_live_service(
    api_key: str,
    *,
    language_mode: str = "auto",
    voice_id: str | None = None,
    silence_ms: int = 1000,
    tools: ToolsSchema | None = None,
    system_instruction: str = "",
    model: str | None = None,
) -> GeminiLiveLLMService:
    """Instantiate a non-deprecated Pipecat 1.19 GeminiLiveLLMService over v1beta."""
    app_settings = get_settings()
    eff_model = (model or app_settings.gemini_live_model or CONFIG.live_model).strip()
    eff_voice = (voice_id or app_settings.gemini_voice_name or CONFIG.voice_name).strip()
    eff_silence = clamp_silence_ms(silence_ms, CONFIG.silence_ms)
    eff_lang = resolve_pipecat_language(language_mode)

    service_settings = GeminiLiveLLMService.Settings(
        model=eff_model,
        voice=eff_voice,
        modalities=GeminiModalities.AUDIO,
        language=eff_lang,
        system_instruction=system_instruction,
        context_window_compression=ContextWindowCompressionParams(
            enabled=True,
            trigger_tokens=24000,
        ),
        vad=GeminiVADParams(silence_duration_ms=eff_silence),
    )
    return GeminiLiveLLMService(
        api_key=api_key,
        settings=service_settings,
        tools=tools,
        user_audio_preroll_secs=CONFIG.preroll_secs,
        http_options=types.HttpOptions(api_version="v1beta"),
    )


def build_webrtc_pipeline(
    connection: SmallWebRTCConnection,
    *,
    api_key: str,
    user_id: str,
    session_id: str,
    speech_lang: str = "auto",
    silence_ms: int = 1000,
    allow_interruptions: bool = True,
    keyterms: Sequence[str] = (),
    user_name: str = "",
    model: str | None = None,
) -> tuple[PipelineTask, PipelineRunner]:
    """Assemble SmallWebRTCTransport + Silero VAD + Gemini Live + draft-safe tools."""
    eff_silence = clamp_silence_ms(silence_ms, CONFIG.silence_ms)
    transport = SmallWebRTCTransport(
        connection,
        TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_in_sample_rate=CONFIG.rate,
            audio_out_sample_rate=CONFIG.rate,
        ),
    )
    vad = create_silero_vad(eff_silence)
    tools, handlers = build_civic_tools(user_id, session_id)
    instruction = build_system_instruction(speech_lang, keyterms, user_name=user_name)
    llm = create_gemini_live_service(
        api_key,
        language_mode=speech_lang,
        silence_ms=eff_silence,
        tools=tools,
        system_instruction=instruction,
        model=model,
    )
    for name, handler in handlers.items():
        llm.register_function(name, handler)

    context = LLMContext()
    context_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=vad,
            user_turn_strategies=UserTurnStrategies(
                start=[VADUserTurnStartStrategy(enable_interruptions=bool(allow_interruptions))],
                stop=[
                    SpeechTimeoutUserTurnStopStrategy(
                        user_speech_timeout=max(0.5, min(3.0, eff_silence / 1000.0)),
                        wait_for_transcript=False,
                    )
                ],
            ),
        ),
        realtime_service_mode=True,
    )

    pipeline = Pipeline(
        [
            transport.input(),
            context_aggregator.user(),
            llm,
            transport.output(),
            context_aggregator.assistant(),
        ]
    )
    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            audio_in_sample_rate=CONFIG.rate,
            audio_out_sample_rate=CONFIG.rate,
            enable_metrics=True,
            enable_usage_metrics=True,
        ),
        idle_timeout_secs=CONFIG.max_session_s,
        cancel_on_idle_timeout=True,
    )
    runner = PipelineRunner(handle_sigint=False, handle_sigterm=False)
    return task, runner
