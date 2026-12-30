"""Three-layer persistent conversational memory with strict Qdrant isolation and Atlas mirroring.

Layers:
  A. Short-term memory   — recent turns in ChatSession / ChatSessionMessage.
  B. Persistent memory   — structured grievance facts, chronological citizen instructions,
                           corrections, asked fields, and review state on Draft.payload_json["memory"]
                           (mirrored to MongoDB Atlas when configured).
  C. Qdrant memory index — dedicated `conversation_memory_v1` collection strictly filtered by
                           (user_id, session_id, draft_id, speaker="citizen") so different citizens,
                           chats, drafts, assistant responses, and historical cases NEVER mix.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from qdrant_client import models

from app.core.mongo import get_mongo_database
from app.core.redact import redact_dict, redact_text
from app.services.vector import get_embedding_version, get_vector_store

logger = logging.getLogger(__name__)

MEMORY_COLLECTION = "conversation_memory_v1"

CONVERSATION_STATES = frozenset({
    "COLLECTING_DETAILS",
    "AWAITING_CLARIFICATION",
    "DRAFT_UPDATING",
    "READY_FOR_REVIEW",
    "AWAITING_CITIZEN_CONFIRMATION",
    "SUBMITTING",
    "SUBMITTED",
    "CANCELLED",
})


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_memory(
    *,
    user_id: str,
    session_id: str,
    draft_id: str,
    original_complaint: str = "",
) -> dict[str, Any]:
    """Initialize an isolated persistent grievance memory record."""
    return {
        "schema_version": 1,
        "user_id": user_id,
        "session_id": session_id,
        "draft_id": draft_id,
        "original_complaint": original_complaint.strip(),
        "instructions": [],
        "facts": {
            "issue_summary": "",
            "state": "",
            "district": "",
            "taluka": "",
            "locality": "",
            "landmark": "",
            "street": "",
            "latitude": None,
            "longitude": None,
            "location_source": "none",
            "location_precision": "unknown",
            "location_confirmed": False,
            "duration_text": "",
            "issue_duration": None,
            "affected_area": "",
            "affected_people": None,
            "affected_households": None,
            "affected_households_unit": None,
            "affected_scope": None,
            "reported_impact": "",
            "previous_complaints": "",
            "safety_concerns": "",
            "requested_action": "",
        },
        "corrections": [],
        "confirmed_fields": [],
        "uncertain_fields": [],
        "optional_fields": ["photo_optional"],
        "asked_fields": [],
        "last_asked_field": None,
        "last_asked_question": None,
        "conversation_state": "COLLECTING_DETAILS",
        "presented_for_review_version": None,
        "updated_at": _utc_iso(),
    }


def load_draft_memory(draft: Any) -> dict[str, Any]:
    """Load or upgrade structured persistent memory from a Draft row safely."""
    payload = dict(getattr(draft, "payload_json", None) or {})
    raw = payload.get("memory")
    mem = default_memory(
        user_id=str(getattr(draft, "user_id", "")),
        session_id=str(getattr(draft, "session_id", "")),
        draft_id=str(getattr(draft, "draft_id", "")),
        original_complaint=str(payload.get("original_text") or getattr(draft, "description", "") or ""),
    )
    if isinstance(raw, dict):
        # Strictly reject cross-scope corruption if ever present.
        if (
            (not raw.get("user_id") or raw.get("user_id") == mem["user_id"])
            and (not raw.get("draft_id") or raw.get("draft_id") == mem["draft_id"])
        ):
            for k in (
                "original_complaint",
                "instructions",
                "corrections",
                "confirmed_fields",
                "uncertain_fields",
                "optional_fields",
                "asked_fields",
                "last_asked_field",
                "last_asked_question",
                "conversation_state",
                "presented_for_review_version",
                "updated_at",
            ):
                if k in raw and raw[k] is not None:
                    mem[k] = raw[k]
            if isinstance(raw.get("facts"), dict):
                mem["facts"] = {**mem["facts"], **raw["facts"]}

    # Backfill facts from authoritative Draft columns when upgrading legacy drafts.
    facts = mem["facts"]
    if not facts.get("taluka") and getattr(draft, "broad_location_taluka", ""):
        facts["taluka"] = str(draft.broad_location_taluka).strip()
    if not facts.get("locality") and getattr(draft, "broad_location_locality", ""):
        facts["locality"] = str(draft.broad_location_locality).strip()
    if not facts.get("duration_text") and payload.get("duration_text"):
        facts["duration_text"] = str(payload["duration_text"]).strip()
    if not facts.get("issue_duration") and isinstance(payload.get("issue_duration"), dict):
        facts["issue_duration"] = payload.get("issue_duration")
    if not facts.get("affected_people") and isinstance(payload.get("affected_people"), dict):
        facts["affected_people"] = payload.get("affected_people")
    if facts.get("affected_households") is None and payload.get("affected_households") is not None:
        facts["affected_households"] = payload.get("affected_households")
    if not facts.get("affected_households_unit") and payload.get("affected_households_unit"):
        facts["affected_households_unit"] = payload.get("affected_households_unit")
    if not facts.get("affected_scope") and payload.get("affected_scope"):
        facts["affected_scope"] = payload.get("affected_scope")
    if facts.get("latitude") is None and payload.get("latitude") is not None:
        facts["latitude"] = payload.get("latitude")
        facts["longitude"] = payload.get("longitude")
        facts["location_source"] = str(payload.get("location_source") or "gps")
    if not mem["original_complaint"] and getattr(draft, "description", ""):
        mem["original_complaint"] = str(draft.description).strip()
    return mem


def append_citizen_instruction(
    memory: dict[str, Any],
    *,
    text: str,
    source_mode: str = "TEXT",
    entry_type: str = "addition",
    field_hints: list[str] | None = None,
) -> dict[str, Any]:
    """Chronologically append a citizen-only instruction (never assistant prose)."""
    clean = " ".join(str(text or "").split()).strip()
    if not clean:
        return {}
    instructions: list[dict[str, Any]] = list(memory.get("instructions") or [])
    seq = len(instructions) + 1
    entry = {
        "seq": seq,
        "role": "citizen",
        "text": clean,
        "source_mode": source_mode if source_mode in {"TEXT", "VOICE", "MANUAL"} else "TEXT",
        "entry_type": entry_type,
        "field_hints": list(field_hints or []),
        "timestamp": _utc_iso(),
    }
    instructions.append(entry)
    memory["instructions"] = instructions
    if not memory.get("original_complaint"):
        memory["original_complaint"] = clean
    memory["updated_at"] = entry["timestamp"]
    return entry


def record_correction(
    memory: dict[str, Any],
    *,
    field: str,
    old_value: Any,
    new_value: Any,
    seq: int | None = None,
) -> None:
    """Log an explicit citizen fact correction (replacing old active value)."""
    old_s = str(old_value or "").strip()
    new_s = str(new_value or "").strip()
    if not new_s or old_s.casefold() == new_s.casefold():
        return
    corrections: list[dict[str, Any]] = list(memory.get("corrections") or [])
    corrections.append({
        "seq": seq or len(memory.get("instructions") or []),
        "field": field,
        "old_value": old_s,
        "new_value": new_s,
        "timestamp": _utc_iso(),
    })
    memory["corrections"] = corrections[-40:]
    memory["updated_at"] = _utc_iso()


def build_memory_summary(memory: dict[str, Any]) -> str:
    """Build a compact factual summary of ALL active facts and corrections (never drops older turns)."""
    facts = memory.get("facts") or {}
    parts: list[str] = []
    if memory.get("original_complaint"):
        parts.append(f"Original complaint: {memory['original_complaint']}")
    label_map = (
        ("issue_summary", "Core issue"),
        ("state", "State"),
        ("district", "District"),
        ("taluka", "Taluka"),
        ("locality", "Locality"),
        ("landmark", "Landmark"),
        ("street", "Street/Address"),
        ("duration_text", "Issue Duration"),
        ("affected_area", "Affected area"),
        ("affected_people", "People Affected"),
        ("affected_scope", "Affected scope"),
        ("affected_households", "Affected households"),
        ("reported_impact", "Reported impact"),
        ("previous_complaints", "Previous complaints"),
        ("safety_concerns", "Safety concerns"),
        ("requested_action", "Requested action"),
    )
    for key, label in label_map:
        val = facts.get(key)
        if val not in (None, "", []):
            parts.append(f"{label}: {val}")
    if facts.get("latitude") is not None and facts.get("longitude") is not None:
        parts.append(f"GPS: ({facts['latitude']}, {facts['longitude']}) [{facts.get('location_source', 'gps')}]")
    corrections = memory.get("corrections") or []
    if corrections:
        corr_txt = "; ".join(
            f"{c['field']}: '{c['old_value']}' -> '{c['new_value']}'"
            for c in corrections[-8:]
            if c.get("old_value")
        )
        if corr_txt:
            parts.append(f"Applied corrections: {corr_txt}")
    if memory.get("last_asked_field") and memory.get("last_asked_question"):
        parts.append(
            f"Pending AI question (expected field={memory['last_asked_field']}): {memory['last_asked_question']}"
        )
    return " | ".join(parts)


def ensure_memory_collection(store: Any | None = None) -> str:
    """Ensure `conversation_memory_v1` collection and strict isolation payload indexes exist."""
    active_store = store if store is not None else get_vector_store()
    client = active_store.get_client()
    name = active_store.ensure_collection(MEMORY_COLLECTION)
    if active_store.mode != "local":
        for field_name, schema_type in (
            ("user_id", models.PayloadSchemaType.KEYWORD),
            ("session_id", models.PayloadSchemaType.KEYWORD),
            ("draft_id", models.PayloadSchemaType.KEYWORD),
            ("speaker", models.PayloadSchemaType.KEYWORD),
            ("entry_type", models.PayloadSchemaType.KEYWORD),
        ):
            try:
                client.create_payload_index(
                    collection_name=name,
                    field_name=field_name,
                    field_schema=schema_type,
                )
            except Exception:
                pass
    return name


def _memory_point_id(user_id: str, draft_id: str, kind: str, seq: int | str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"v2f-mem:{user_id}:{draft_id}:{kind}:{seq}"))


def sync_memory_to_qdrant(
    memory: dict[str, Any],
    *,
    latest_instruction: dict[str, Any] | None = None,
    restricted: bool = False,
    store: Any | None = None,
) -> bool:
    """Upsert scrubbed citizen instruction + factual summary vector into `conversation_memory_v1`."""
    user_id = str(memory.get("user_id") or "").strip()
    session_id = str(memory.get("session_id") or "").strip()
    draft_id = str(memory.get("draft_id") or "").strip()
    if not (user_id and session_id and draft_id):
        return False
    try:
        active_store = store if store is not None else get_vector_store()
        client = active_store.get_client()
        col_name = ensure_memory_collection(active_store)
        embed_ver = get_embedding_version()

        points: list[models.PointStruct] = []
        if latest_instruction and latest_instruction.get("text"):
            raw_txt = str(latest_instruction["text"])
            scrubbed_txt, _ = redact_text(raw_txt)
            seq = int(latest_instruction.get("seq") or 0)
            vec = active_store.embed_text(scrubbed_txt)
            payload = redact_dict({
                "user_id": user_id,
                "session_id": session_id,
                "draft_id": draft_id,
                "speaker": "citizen",
                "entry_type": str(latest_instruction.get("entry_type") or "addition"),
                "seq": seq,
                "field_hints": list(latest_instruction.get("field_hints") or []),
                "text_scrubbed": "" if restricted else scrubbed_txt,
                "restricted": bool(restricted),
                "timestamp": str(latest_instruction.get("timestamp") or _utc_iso()),
                "embedding_version": embed_ver,
            })
            points.append(
                models.PointStruct(
                    id=_memory_point_id(user_id, draft_id, "instr", seq),
                    vector=vec,
                    payload=payload,
                )
            )

        summary_txt = build_memory_summary(memory)
        if summary_txt:
            scrubbed_summary, _ = redact_text(summary_txt)
            vec = active_store.embed_text(scrubbed_summary)
            payload = redact_dict({
                "user_id": user_id,
                "session_id": session_id,
                "draft_id": draft_id,
                "speaker": "citizen",
                "entry_type": "summary",
                "seq": len(memory.get("instructions") or []),
                "conversation_state": str(memory.get("conversation_state") or "COLLECTING_DETAILS"),
                "text_scrubbed": "" if restricted else scrubbed_summary,
                "restricted": bool(restricted),
                "timestamp": _utc_iso(),
                "embedding_version": embed_ver,
            })
            points.append(
                models.PointStruct(
                    id=_memory_point_id(user_id, draft_id, "summary", 0),
                    vector=vec,
                    payload=payload,
                )
            )

        if points:
            client.upsert(collection_name=col_name, points=points, wait=True)
        return True
    except Exception as exc:
        logger.warning("Qdrant conversation memory sync degraded (%s)", type(exc).__name__)
        return False


def retrieve_relevant_memory(
    *,
    user_id: str,
    session_id: str,
    draft_id: str,
    query: str,
    limit: int = 6,
    fallback_memory: dict[str, Any] | None = None,
    store: Any | None = None,
) -> list[dict[str, Any]]:
    """Retrieve strictly isolated citizen memory entries from Qdrant for (user_id, session_id, draft_id)."""
    if not (user_id and session_id and draft_id):
        return []
    clean_q, _ = redact_text((query or "").strip())
    if clean_q:
        try:
            active_store = store if store is not None else get_vector_store()
            client = active_store.get_client()
            if client.collection_exists(MEMORY_COLLECTION):
                q_vec = active_store.embed_text(clean_q)
                q_filter = models.Filter(
                    must=[
                        models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id)),
                        models.FieldCondition(key="session_id", match=models.MatchValue(value=session_id)),
                        models.FieldCondition(key="draft_id", match=models.MatchValue(value=draft_id)),
                        models.FieldCondition(key="speaker", match=models.MatchValue(value="citizen")),
                    ]
                )
                response = client.query_points(
                    collection_name=MEMORY_COLLECTION,
                    query=q_vec,
                    query_filter=q_filter,
                    limit=max(1, int(limit)),
                    with_payload=True,
                )
                hits: list[dict[str, Any]] = []
                for pt in response.points:
                    payload = dict(pt.payload or {})
                    if (
                        payload.get("user_id") != user_id
                        or payload.get("session_id") != session_id
                        or payload.get("draft_id") != draft_id
                        or payload.get("speaker") != "citizen"
                    ):
                        continue
                    hits.append({
                        "seq": payload.get("seq", 0),
                        "entry_type": payload.get("entry_type", "addition"),
                        "text": payload.get("text_scrubbed", ""),
                        "field_hints": payload.get("field_hints", []),
                        "score": round(float(pt.score), 4),
                        "source": "qdrant_memory",
                    })
                if hits:
                    return hits
        except Exception as exc:
            logger.warning("Qdrant conversation memory lookup degraded (%s)", type(exc).__name__)

    if fallback_memory:
        instrs = list(fallback_memory.get("instructions") or [])
        return [
            {
                "seq": item.get("seq", 0),
                "entry_type": item.get("entry_type", "addition"),
                "text": item.get("text", ""),
                "field_hints": item.get("field_hints", []),
                "score": 1.0,
                "source": "persistent_sql_memory",
            }
            for item in instrs[-limit:]
            if item.get("role") == "citizen" and item.get("text")
        ]
    return []


def mirror_memory_to_atlas(memory: dict[str, Any]) -> None:
    """Persist structured grievance memory to MongoDB Atlas `conversation_memory`."""
    draft_id = str(memory.get("draft_id") or "").strip()
    if not draft_id:
        return
    mdb = get_mongo_database()
    if mdb is None:
        return
    try:
        doc = dict(memory)
        doc["_id"] = draft_id
        mdb["conversation_memory"].replace_one({"_id": draft_id}, doc, upsert=True)
    except Exception:
        logger.debug("conversation_memory MongoDB write skipped", exc_info=True)
