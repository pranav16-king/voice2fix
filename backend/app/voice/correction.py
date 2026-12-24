"""Guarded contextual transcript correction, quality checks, and safe read-only prep.

Rules:
- Never mutate or overwrite the verbatim transcript; callers store both separately.
- Never invent digits, dates, names, locations, or complaint details.
- Never write to the database or create/update drafts during speculative prep.
"""

from __future__ import annotations

import re
from typing import Any

from app.core.nlp import normalize_locality_alias

from .vocabulary import load_civic_keyterms

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DIGIT_SEQ_RE = re.compile(r"\d+")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?।])")

# Deterministic phonetic/compound spacing fixes only (same script, zero semantic invention).
_SAFE_PHRASE_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"महानगर\s+पालिका"), "महानगरपालिका"),
    (re.compile(r"ग्राम\s+पंचायत"), "ग्रामपंचायत"),
    (re.compile(r"पाणी\s+पुरवठा"), "पाणीपुरवठा"),
    (re.compile(r"विज\s+पुरवठा"), "वीजपुरवठा"),
    (re.compile(r"वीज\s+पुरवठा"), "वीजपुरवठा"),
    (re.compile(r"पा[इई]प\s+ला[इई]न"), "पाइपलाइन"),
    (re.compile(r"रस्त्या\s+वर"), "रस्त्यावर"),
    (re.compile(r"सिड़को"), "सिडको"),
    (re.compile(r"तरोड़ा"), "तरोडा"),
    (re.compile(r"वज[िी]रा\s+बाद"), "वजिराबाद"),
    (re.compile(r"इत\s+वारा"), "इतवारा"),
    (re.compile(r"नान्देड"), "नांदेड"),
    (re.compile(r"कचरा\s+गाड़ी"), "कचरा गाडी"),
    (re.compile(r"\bwazirabad\b", re.IGNORECASE), "Vazirabad"),
    (re.compile(r"\bshivajinagar\b|\bsivaji\s+nagar\b|\bshivaji\s+nuggar\b", re.IGNORECASE), "Shivaji Nagar"),
    (re.compile(r"\btarada\s*naka\b|\btarodanaka\b", re.IGNORECASE), "Taroda Naka"),
    (re.compile(r"\bcidko\b", re.IGNORECASE), "CIDCO"),
    (re.compile(r"\bpublic\s+works\s+dept\.?\b", re.IGNORECASE), "Public Works Department"),
    (re.compile(r"\bstreet\s*lights\b", re.IGNORECASE), "streetlights"),
)

_UNCLEAR_MARKER_RE = re.compile(
    r"\[(?:inaudible|unclear|unknown|noise|silence|music)\]|<unk>|\?{3,}",
    re.IGNORECASE,
)

_PUNCT_ONLY_RE = re.compile(r"^[\s.,;:!?।…\-–—_~`'\"()\[\]{}]+$")
_BARE_URL_RE = re.compile(r"^(?:https?://|www\.)\S+$", re.IGNORECASE)

# Known ASR hallucinations emitted on quiet noise / silence (e.g. YouTube outro artifacts).
_HALLUCINATION_RE = re.compile(
    r"^(?:\s*(?:"
    r"thank(?:s|\s+you)\s+for\s+watching[.!\s]*(?:please\s+subscribe(?:\s+to\s+my\s+channel)?[.!\s]*)?"
    r"|please\s+subscribe(?:\s+to\s+(?:my|the)\s+channel)?[.!\s]*"
    r"|subtitles\s+by\s+[\w\s.\-]+"
    r"|amara\.org"
    r"|transcribed\s+by\s+[\w\s.\-]+"
    r"|mbc\s*뉴스"
    r"|you[.!?\s]*"
    r"|देखने\s+के\s+लिए\s+धन्यवाद[.।!\s]*"
    r"|बघितल्याबद्दल\s+धन्यवाद[.।!\s]*"
    r")\s*)$",
    re.IGNORECASE,
)


def _digit_signature(text: str) -> list[str]:
    return _DIGIT_SEQ_RE.findall((text or "").translate(_DEVANAGARI_DIGITS))


def correct_transcript_guarded(verbatim: str, *, language: str = "auto") -> dict[str, Any]:
    """Apply safe deterministic civic-term corrections while preserving verbatim text.

    Reverts strictly to ``verbatim`` if digits change or token drift exceeds safe bounds.
    """
    raw = str(verbatim or "")
    stripped = raw.strip()
    if not stripped:
        return {
            "verbatim": raw,
            "corrected": "",
            "changed": False,
        }

    candidate = stripped
    for pattern, replacement in _SAFE_PHRASE_FIXES:
        candidate = pattern.sub(replacement, candidate)

    # Collapse redundant spacing and punctuation gaps.
    candidate = _MULTI_SPACE_RE.sub(" ", candidate)
    candidate = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", candidate).strip()

    # Invariant guard: never alter numbers/dates or drift token count sharply.
    if _digit_signature(candidate) != _digit_signature(stripped):
        candidate = stripped
    elif abs(len(candidate.split()) - len(stripped.split())) > 6:
        candidate = stripped

    return {
        "verbatim": raw,
        "corrected": candidate,
        "changed": candidate != stripped,
    }


def assess_transcript_quality(
    verbatim: str,
    *,
    confidence: float | None = None,
    no_speech_prob: float | None = None,
) -> dict[str, Any]:
    """Check whether transcript needs clarification or is a silence hallucination."""
    text = str(verbatim or "").strip()
    if not text:
        return {
            "needs_clarification": False,
            "reason": "",
            "confidence": confidence,
            "hallucination_filtered": False,
        }

    if no_speech_prob is not None and no_speech_prob >= 0.72:
        return {
            "needs_clarification": False,
            "reason": "hallucination_silence",
            "confidence": confidence,
            "hallucination_filtered": True,
        }

    if _PUNCT_ONLY_RE.match(text) or _BARE_URL_RE.match(text) or _HALLUCINATION_RE.match(text):
        return {
            "needs_clarification": False,
            "reason": "hallucination_silence",
            "confidence": confidence,
            "hallucination_filtered": True,
        }

    if _UNCLEAR_MARKER_RE.search(text):
        return {
            "needs_clarification": True,
            "reason": "inaudible_segment",
            "confidence": confidence,
            "hallucination_filtered": False,
        }

    if confidence is not None and confidence < 0.45:
        return {
            "needs_clarification": True,
            "reason": "low_confidence",
            "confidence": confidence,
            "hallucination_filtered": False,
        }

    return {
        "needs_clarification": False,
        "reason": "",
        "confidence": confidence,
        "hallucination_filtered": False,
    }


def speculative_warm_context(partial_text: str) -> dict[str, Any]:
    """Read-only context warm-up triggered by stable partial transcripts.

    Strictly zero DB writes, zero LLM calls, zero ticket/draft mutations.
    """
    text = str(partial_text or "").strip()
    if not text:
        return {}
    terms = load_civic_keyterms()
    lowered = text.casefold()
    matched_terms = [t for t in terms if len(t) >= 3 and t.casefold() in lowered][:5]
    locality_hint = ""
    for tok in re.findall(r"[^\s,.;:!?।]+", text):
        norm = normalize_locality_alias(tok)
        if norm != tok and norm.isascii():
            locality_hint = norm
            break
    return {
        "partial_len": len(text),
        "matched_keyterms": matched_terms,
        "locality_hint": locality_hint,
    }
