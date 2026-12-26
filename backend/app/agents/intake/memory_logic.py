"""Pure intelligent grievance-officer helpers: multi-turn merging, location memory,
corrections, grounded description synthesis, readiness scoring, and single-question prompting.
"""

from __future__ import annotations

import re
from typing import Any

from app.core.mongo_orm import Session

from app.core.nlp import (
    _DEVANAGARI_RE,
    extract_duration_and_households,
    is_valid_locality_name,
    normalize_locality_alias,
    resolve_structured_location,
)
from app.db.models import CategoryMaster

_CORRECTION_RE = re.compile(
    r"\b(?:actually|correction|instead|not\s+[^,.]+,?|change\s+(?:it\s+)?to|make\s+it|replace|update\s+(?:it\s+)?to)\b"
    r"|नाही[,:\s]|बदल|बदला|खरे तर|वास्तव में|बल्कि|सुधार",
    re.IGNORECASE,
)
_LANDMARK_RE = re.compile(
    r"(?:(?:near|opposite|opp\.?|behind|beside|next\s+to|in\s+front\s+of|at|by)\s+(?:the\s+)?)"
    r"([A-Za-z0-9][A-Za-z0-9\s\-']{2,60})",
    re.IGNORECASE,
)
_DEV_LANDMARK_RE = re.compile(
    r"([\u0900-\u097FA-Za-z0-9]+(?:\s+[\u0900-\u097FA-Za-z0-9]+){0,3}\s+(?:शाळा|मंदिर|चौक|टँक|टंकी|हॉस्पिटल|रुग्णालय|कॉलेज|गेट|स्टँड|स्टेशन|स्कूल|बस\s*स्टॉप|बाजार)(?:\s*जवळ|\s*समोर|\s*मागे|\s*के\s*पास|\s*के\s*सामने)?)"
)
_REQUEST_ACTION_RE = re.compile(
    r"\b(?:please|kindly|request(?:ing)?\s+(?:to\s+)?|need(?:s)?\s+(?:to\s+)?|fix|repair|restore|clean|clear|remove|inspect|resolve)\b",
    re.IGNORECASE,
)
_GENERIC_LOCATION_WORDS = frozenset({
    "", "unknown", "unspecified", "none", "n/a", "na", "pending", "missing", "here", "my area", "area", "locality", "place",
})
_OUTSIDE_DISTRICTS: dict[str, str] = {
    "buldhana": "Buldhana",
    "buldana": "Buldhana",
    "aurangabad": "Chhatrapati Sambhajinagar",
    "sambhajinagar": "Chhatrapati Sambhajinagar",
    "parbhani": "Parbhani",
    "hingoli": "Hingoli",
    "latur": "Latur",
    "osmanabad": "Dharashiv",
    "dharashiv": "Dharashiv",
    "akola": "Akola",
    "amravati": "Amravati",
    "nagpur": "Nagpur",
    "pune": "Pune",
    "mumbai": "Mumbai",
    "nashik": "Nashik",
    "jalna": "Jalna",
    "beed": "Beed",
    "yavatmal": "Yavatmal",
    "washim": "Washim",
    "buldhana district": "Buldhana",
    "बुलढाणा": "Buldhana",
    "पुणे": "Pune",
    "मुंबई": "Mumbai",
    "परभणी": "Parbhani",
    "हिंगोली": "Hingoli",
    "लातूर": "Latur",
    "नागपूर": "Nagpur",
}
_IMPACT_CLUES = (
    "water is being wasted", "wasting water", "water wasted", "accident", "accidents",
    "slipping", "flooding", "overflow", "dark", "danger", "shock", "spark", "smell",
    "sick", "mosquito", "traffic", "blocked", "no drinking water", "suffering",
    "पाणी वाया", "अपघात", "अंधार", "धोका", "दुर्गंधी", "आजारी", "पानी बर्बाद", "दुर्घटना",
)
_PREVIOUS_COMPLAINT_CLUES = (
    "already complained", "earlier complaint", "previously", "multiple times", "no action",
    "repeated", "twice", "third time", "last week complained", "आधी तक्रार", "पुन्हा", "पहले शिकायत",
)
_EXPLICIT_LOC_CHANGE_RE = re.compile(
    r"(?:change\s+location|location\s*(?:is|to|changed|बदल|बदला)|move\s+to|actually\s+(?:it(?:'s|\s+is)\s+)?(?:in|at|near)|not\s+in\s+[A-Za-z0-9\s]+,?\s*(?:in|at))",
    re.IGNORECASE,
)


def is_explicit_correction(text: str) -> bool:
    return bool(_CORRECTION_RE.search(text or ""))


def is_location_only_reply(text: str, last_asked_field: str | None = None) -> bool:
    """Detect short follow-up replies that only supply or correct location/landmark/duration."""
    clean = " ".join((text or "").split()).strip()
    if not clean:
        return False
    if last_asked_field in {"location", "locality", "taluka", "landmark", "duration_text", "reported_impact"}:
        if len(clean.split()) <= 10:
            return True
    if len(clean.split()) <= 5 and not re.search(
        r"\b(pothole|leak|leaking|burst|garbage|trash|drain|sewer|streetlight|wire|ration|harass|school|hospital|water|road|power|electricity)\b"
        r"|खड्डा|खड्डे|गळती|कचरा|गटार|दिवा|तार|राशन|छळ|पाणी|रस्ता|वीज",
        clean,
        re.IGNORECASE,
    ):
        return True
    return False


def has_specific_location(facts: dict[str, Any], raw_location: str = "") -> bool:
    """Return True only when a genuine, sufficiently specific incident location exists."""
    loc = str(facts.get("locality") or "").strip()
    taluka = str(facts.get("taluka") or "").strip()
    landmark = str(facts.get("landmark") or "").strip()
    street = str(facts.get("street") or "").strip()
    combined = str(raw_location or "").strip()
    has_gps = facts.get("latitude") is not None and facts.get("longitude") is not None

    if has_gps:
        return True
    for candidate in (loc, street, landmark):
        low = candidate.casefold().strip(" ,.-")
        if low and low not in _GENERIC_LOCATION_WORDS and len(low) >= 3:
            return True
    if taluka and taluka.casefold() not in _GENERIC_LOCATION_WORDS and len(taluka) >= 3:
        return True
    if combined and combined.casefold().strip(" ,.-") not in _GENERIC_LOCATION_WORDS and len(combined) >= 4:
        return True
    return False


def extract_landmark(text: str) -> str:
    """Extract a citizen-stated landmark (never invented)."""
    raw = " ".join((text or "").split()).strip(" .।")
    if not raw:
        return ""
    m_dev = _DEV_LANDMARK_RE.search(raw)
    if m_dev:
        return m_dev.group(1).strip(" ,.-।")
    m = _LANDMARK_RE.search(raw)
    if m:
        phrase = m.group(1).strip(" ,.-।")
        # Trim trailing clause after comma/duration words.
        phrase = re.split(r"[,;.]|\b(?:for|since|from|has|have|is|are|was|and\s+(?:it|a|the))\b", phrase, maxsplit=1)[0].strip(" ,.-")
        if phrase and phrase.casefold() not in _GENERIC_LOCATION_WORDS and len(phrase) >= 3:
            return phrase
    return ""


def _extract_district(text: str, taluka: str = "") -> str:
    low = (text or "").casefold()
    if "nanded" in low or "नांदेड" in (text or ""):
        return "Nanded"
    for key, canonical in _OUTSIDE_DISTRICTS.items():
        if key in low:
            return canonical
    if taluka:
        return "Nanded"
    return ""


def compose_location_string(facts: dict[str, Any]) -> str:
    """Combine landmark, street, locality, taluka, and non-redundant district into one clear location."""
    parts: list[str] = []
    seen: set[str] = set()
    landmark = str(facts.get("landmark") or "").strip()
    street = str(facts.get("street") or "").strip()
    locality = str(facts.get("locality") or "").strip()
    taluka = str(facts.get("taluka") or "").strip()
    district = str(facts.get("district") or "").strip()

    def _add(val: str) -> None:
        if not val:
            return
        k = val.casefold()
        if any(k == s or k in s for s in seen):
            return
        parts.append(val)
        seen.add(k)

    if landmark:
        _add(f"Near {landmark}" if not re.match(r"^(?:near|opposite|behind|beside|opp\.?)\b", landmark, re.I) and landmark.isascii() else landmark)
    _add(street)
    _add(locality)
    _add(taluka)
    if district and district.casefold() != taluka.casefold():
        _add(district)
    return ", ".join(parts)[:255]


def merge_location_facts(
    db: Session,
    memory: dict[str, Any],
    *,
    new_text: str,
    proposed_taluka: str = "",
    proposed_locality: str = "",
    proposed_landmark: str = "",
    proposed_street: str = "",
    proposed_district: str = "",
    last_asked_field: str | None = None,
    seq: int | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Combine multi-turn location facts without overwriting prior valid place details.

    Explicit location changes clear superseded fields and stale GPS coordinates.
    """
    from app.services.memory import record_correction

    facts = dict(memory.get("facts") or {})
    changed: list[str] = []
    clean = " ".join((new_text or "").split()).strip()
    resolved = resolve_structured_location(db, clean)
    is_loc_change = bool(_EXPLICIT_LOC_CHANGE_RE.search(clean)) or (
        is_explicit_correction(clean) and any((resolved["taluka"], resolved["locality"], proposed_taluka, proposed_locality))
    )

    det_taluka = resolved["taluka"] or ""
    det_locality = resolved["locality"] or ""
    det_landmark = extract_landmark(clean)
    det_district = _extract_district(clean, det_taluka or proposed_taluka)

    # Interpret short bare reply directly using pending question context.
    if last_asked_field == "landmark" and not det_landmark and clean and len(clean.split()) <= 8:
        cand = clean.strip(" ,.-।")
        if cand.casefold() not in _GENERIC_LOCATION_WORDS:
            det_landmark = re.sub(r"^(?:it(?:'s|\s+is)\s+)?", "", cand, flags=re.I).strip(" ,.-")
    elif last_asked_field in {"location", "locality"} and not det_locality and not det_taluka and clean and len(clean.split()) <= 6:
        cand_parts = [p.strip(" ,.-।") for p in clean.split(",") if p.strip(" ,.-।")]
        if cand_parts:
            norm_first = normalize_locality_alias(cand_parts[0])
            if norm_first and norm_first.casefold() not in _GENERIC_LOCATION_WORDS and is_valid_locality_name(norm_first):
                det_locality = norm_first
            elif cand_parts[0].casefold() not in _GENERIC_LOCATION_WORDS and len(cand_parts[0]) >= 3:
                # Preserve unfamiliar/outside-jurisdiction locality honestly rather than forcing Nanded taluka.
                if _extract_district(cand_parts[0]) == "":
                    det_locality = cand_parts[0]
            if len(cand_parts) > 1:
                maybe_dist = _extract_district(cand_parts[1])
                if maybe_dist and not det_district:
                    det_district = maybe_dist

    # Ground LLM proposals: only accept if actually echoed in citizen text.
    low = clean.casefold()
    p_taluka = proposed_taluka.strip() if proposed_taluka and proposed_taluka.strip().casefold() in low else ""
    p_loc = proposed_locality.strip() if proposed_locality and proposed_locality.strip().casefold() in low else ""
    if p_loc:
        p_loc = normalize_locality_alias(p_loc)
    p_land = proposed_landmark.strip() if proposed_landmark and proposed_landmark.strip().casefold() in low else ""
    p_street = proposed_street.strip() if proposed_street and proposed_street.strip().casefold() in low else ""
    p_dist = proposed_district.strip() if proposed_district and proposed_district.strip().casefold() in low else ""

    new_taluka = det_taluka or p_taluka
    new_locality = det_locality or p_loc
    new_landmark = det_landmark or p_land
    new_street = p_street
    new_district = det_district or p_dist

    # Avoid assigning an outside-district place into Nanded taluka.
    if new_district and new_district != "Nanded" and facts.get("taluka") and is_loc_change:
        record_correction(memory, field="taluka", old_value=facts.get("taluka"), new_value="", seq=seq)
        facts["taluka"] = ""
        facts["latitude"] = None
        facts["longitude"] = None
        facts["location_source"] = "manual"
        changed.append("location")

    if is_loc_change and (new_locality or new_taluka):
        if new_locality and facts.get("locality") and new_locality.casefold() != str(facts["locality"]).casefold():
            record_correction(memory, field="locality", old_value=facts["locality"], new_value=new_locality, seq=seq)
            if not new_landmark and facts.get("landmark"):
                facts["landmark"] = ""
            facts["latitude"] = None
            facts["longitude"] = None
            facts["location_source"] = "manual"
        if new_taluka and facts.get("taluka") and new_taluka.casefold() != str(facts["taluka"]).casefold():
            record_correction(memory, field="taluka", old_value=facts["taluka"], new_value=new_taluka, seq=seq)
            facts["latitude"] = None
            facts["longitude"] = None
            facts["location_source"] = "manual"

    for key, val in (
        ("district", new_district),
        ("taluka", new_taluka),
        ("locality", new_locality),
        ("landmark", new_landmark),
        ("street", new_street),
    ):
        if not val:
            continue
        old_val = str(facts.get(key) or "").strip()
        if old_val.casefold() != val.casefold():
            if old_val:
                record_correction(memory, field=key, old_value=old_val, new_value=val, seq=seq)
                if key in {"locality", "taluka", "district"}:
                    facts["latitude"] = None
                    facts["longitude"] = None
                    facts["location_source"] = "manual"
            facts[key] = val
            if "location" not in changed:
                changed.append("location")
            if key == "landmark" and "landmark" not in changed:
                changed.append("landmark")

    if facts.get("district") == "Nanded" or facts.get("taluka"):
        if not facts.get("state"):
            facts["state"] = "Maharashtra"
    if has_specific_location(facts):
        facts["location_confirmed"] = True
        if facts.get("landmark") or facts.get("street"):
            facts["location_precision"] = "landmark"
        elif facts.get("locality"):
            facts["location_precision"] = "locality"
        elif facts.get("taluka"):
            facts["location_precision"] = "taluka"
        if facts.get("location_source") in ("none", "", None):
            facts["location_source"] = "citizen_chat"

    memory["facts"] = facts
    return facts, changed


def merge_issue_facts(
    memory: dict[str, Any],
    *,
    new_text: str,
    extracted_facts: dict[str, Any] | None = None,
    last_asked_field: str | None = None,
    seq: int | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Merge duration, affected population, impact, previous complaints, and requested action."""
    from app.services.memory import record_correction

    facts = dict(memory.get("facts") or {})
    changed: list[str] = []
    clean = " ".join((new_text or "").split()).strip()
    low = clean.casefold()
    ext = extracted_facts or {}

    parsed = extract_duration_and_households(clean)
    new_issue_dur = parsed.get("issue_duration")
    new_dur = parsed.get("duration_text") or (
        str(ext.get("duration_text") or "").strip() if not new_issue_dur else None
    )
    if not new_dur and last_asked_field == "duration_text":
        # Support "since yesterday", "from morning", "today morning", "कालपासून", "कल से"
        if any(tok in low for tok in ("yesterday", "today", "morning", "evening", "week", "month", "day", "hour", "काल", "आज", "कल", "आठवड", "महिन्")):
            re_dur = extract_duration_and_households(clean).get("issue_duration")
            if re_dur:
                new_issue_dur = re_dur
                new_dur = re_dur.get("display")
            else:
                new_dur = clean.strip(" .।")[:60]

    # Explicit numeric correction: e.g., "Make it three days, not five days"
    corr_match = re.search(
        r"(?:make\s+it|change\s+(?:it\s+)?to|actually)\s+([^,.]+?)(?:\s*,?\s*not\s+[^,.]+)?[.!।]?$",
        clean,
        re.IGNORECASE,
    )
    if corr_match and last_asked_field != "landmark":
        maybe_parsed = extract_duration_and_households(corr_match.group(1))
        if maybe_parsed.get("issue_duration"):
            new_issue_dur = maybe_parsed["issue_duration"]
            new_dur = maybe_parsed.get("duration_text")

    if new_dur:
        old_dur = str(facts.get("duration_text") or "").strip()
        if old_dur.casefold() != new_dur.casefold():
            if old_dur:
                record_correction(memory, field="duration_text", old_value=old_dur, new_value=new_dur, seq=seq)
            facts["duration_text"] = new_dur
            facts["issue_duration"] = new_issue_dur
            changed.append("duration")

    new_people = parsed.get("affected_people")
    new_hh = parsed.get("affected_households")
    new_hh_unit = parsed.get("affected_households_unit")
    new_scope = parsed.get("affected_scope")
    ext_hh_raw = ext.get("affected_households")
    if new_hh is None and isinstance(ext_hh_raw, int) and ext_hh_raw > 0:
        new_hh = ext_hh_raw
        new_hh_unit = new_hh_unit or ("household" if new_hh == 1 else "households")
    if not new_scope and isinstance(ext.get("affected_scope"), str) and str(ext.get("affected_scope")).strip():
        from app.core.nlp import parse_affected_input
        parsed_ext = parse_affected_input(ext.get("affected_scope"))
        if new_people is None and parsed_ext.get("affected_people"):
            new_people = parsed_ext.get("affected_people")
        new_scope = parsed_ext.get("affected_scope")
        if new_hh is None and parsed_ext.get("affected_households") is not None:
            new_hh = parsed_ext.get("affected_households")
            new_hh_unit = parsed_ext.get("affected_households_unit")
    elif not new_people and not new_scope and last_asked_field in {"affected_people", "affected_households"} and clean:
        from app.core.nlp import parse_affected_input
        parsed_ans = parse_affected_input(clean)
        new_people = parsed_ans.get("affected_people")
        new_scope = parsed_ans.get("affected_scope")
        if new_hh is None and parsed_ans.get("affected_households") is not None:
            new_hh = parsed_ans.get("affected_households")
            new_hh_unit = parsed_ans.get("affected_households_unit")
    if new_people is not None:
        old_people = facts.get("affected_people")
        old_disp = old_people.get("display") if isinstance(old_people, dict) else None
        new_disp = new_people.get("display")
        if old_disp != new_disp:
            if old_disp:
                record_correction(memory, field="affected_people", old_value=old_disp, new_value=new_disp, seq=seq)
            facts["affected_people"] = new_people
            changed.append("affected_people")
    if new_hh is not None and new_hh != facts.get("affected_households"):
        if facts.get("affected_households") is not None:
            record_correction(memory, field="affected_households", old_value=facts["affected_households"], new_value=new_hh, seq=seq)
        facts["affected_households"] = int(new_hh)
        if new_hh_unit:
            facts["affected_households_unit"] = new_hh_unit
        changed.append("affected_households")
    if new_scope and str(new_scope).strip() != str(facts.get("affected_scope") or "").strip():
        if facts.get("affected_scope"):
            record_correction(memory, field="affected_scope", old_value=facts["affected_scope"], new_value=new_scope, seq=seq)
        facts["affected_scope"] = str(new_scope).strip()
        if "affected_households" not in changed and "affected_people" not in changed:
            changed.append("affected_scope")

    # Reported impact (never invented)
    ext_impact = str(ext.get("reported_impact") or "").strip()
    if ext_impact and any(w in low for w in ext_impact.lower().split()[:2]):
        if facts.get("reported_impact") != ext_impact:
            facts["reported_impact"] = ext_impact
            changed.append("reported_impact")
    elif any(clue in low for clue in _IMPACT_CLUES):
        if clean not in str(facts.get("reported_impact") or ""):
            prev_imp = str(facts.get("reported_impact") or "").strip()
            facts["reported_impact"] = (f"{prev_imp}; {clean}" if prev_imp else clean)[:300]
            changed.append("reported_impact")

    # Previous complaints
    ext_prev = str(ext.get("previous_complaints") or "").strip()
    if ext_prev and any(w in low for w in ext_prev.lower().split()[:2]):
        facts["previous_complaints"] = ext_prev[:240]
        changed.append("previous_complaints")
    elif any(clue in low for clue in _PREVIOUS_COMPLAINT_CLUES):
        facts["previous_complaints"] = clean[:240]
        changed.append("previous_complaints")

    # Safety concerns
    ext_safety = str(ext.get("safety_concerns") or "").strip()
    if ext_safety and any(w in low for w in ext_safety.lower().split()[:2]):
        facts["safety_concerns"] = ext_safety[:240]

    # Requested action
    ext_req = str(ext.get("requested_action") or "").strip()
    if ext_req:
        facts["requested_action"] = ext_req[:200]
    elif _REQUEST_ACTION_RE.search(clean) and not facts.get("requested_action"):
        facts["requested_action"] = "inspection and repair"

    # Issue summary: keep concise core complaint without wiping prior core issue on short follow-ups.
    ext_issue = str(ext.get("issue_summary") or "").strip()
    if not facts.get("issue_summary"):
        facts["issue_summary"] = (ext_issue or clean)[:300]
    elif ext_issue and not is_location_only_reply(clean, last_asked_field) and len(clean.split()) >= 6:
        if ext_issue.casefold() not in str(facts["issue_summary"]).casefold():
            facts["issue_summary"] = ext_issue[:300]

    memory["facts"] = facts
    return facts, changed


def synthesize_grounded_description(
    memory: dict[str, Any],
    *,
    category: str | None = None,
    subcategory: str | None = None,
    lang: str = "en",
) -> str:
    """Build a crisp, factual grievance description strictly from citizen-provided memory facts."""
    facts = memory.get("facts") or {}
    issue = str(facts.get("issue_summary") or memory.get("original_complaint") or "").strip().rstrip(".।")
    if lang in {"mr", "hi"} and _DEVANAGARI_RE.search(issue):
        parts = [issue]
        loc = compose_location_string(facts)
        if loc and loc.casefold() not in issue.casefold():
            parts.append(f"ठिकाण: {loc}" if lang == "mr" else f"स्थान: {loc}")
        if facts.get("duration_text") and str(facts["duration_text"]).casefold() not in issue.casefold():
            parts.append(f"कालावधी: {facts['duration_text']}" if lang == "mr" else f"अवधि: {facts['duration_text']}")
        if facts.get("reported_impact") and str(facts["reported_impact"]).casefold() not in issue.casefold():
            parts.append(str(facts["reported_impact"]).rstrip(".।"))
        return "। ".join(parts) + ("।" if not parts[-1].endswith("।") else "")

    loc = compose_location_string(facts)
    dur = str(facts.get("duration_text") or "").strip()
    hh = facts.get("affected_households")
    hh_unit = str(facts.get("affected_households_unit") or "households").strip()
    people_obj = facts.get("affected_people") if isinstance(facts.get("affected_people"), dict) else None
    people_disp = str(people_obj.get("display") or "").strip() if people_obj else ""
    aff_scope = str(facts.get("affected_scope") or "").strip()
    impact = str(facts.get("reported_impact") or "").strip().rstrip(".")
    prev = str(facts.get("previous_complaints") or "").strip().rstrip(".")
    safety = str(facts.get("safety_concerns") or "").strip().rstrip(".")
    req_action = str(facts.get("requested_action") or "").strip().rstrip(".")

    subject = issue
    if not subject and subcategory:
        subject = f"{subcategory} issue"
    elif not subject and category:
        subject = f"{category} issue"
    if subject and subject[0].isupper() and not subject.startswith("The citizen"):
        subject_body = subject[0].lower() + subject[1:]
    else:
        subject_body = subject

    # Strip stale superseded durations if an explicit correction happened.
    for corr in memory.get("corrections") or []:
        if corr.get("field") in {"duration_text", "locality", "landmark", "taluka"}:
            old_v = str(corr.get("old_value") or "").strip()
            new_v = str(corr.get("new_value") or "").strip()
            if old_v and new_v and old_v.casefold() in subject_body.casefold():
                subject_body = re.sub(re.escape(old_v), new_v, subject_body, flags=re.IGNORECASE)

    sentences: list[str] = []
    if subject_body.startswith("the citizen reports"):
        lead = subject_body[0].upper() + subject_body[1:]
    else:
        lead = f"The citizen reports {subject_body}"
    if loc and loc.casefold() not in lead.casefold():
        loc_key = str(facts.get("locality") or "").strip().casefold()
        if not (loc_key and loc_key in lead.casefold() and not facts.get("landmark")):
            lead += f" at {loc}" if re.match(r"^(?:near|opposite|behind)\b", loc, re.I) else f" in {loc}"
    if dur and dur.casefold() not in lead.casefold():
        lead += f" for {dur}" if re.match(r"^\d+", dur) else f" ({dur})"
    sentences.append(lead.rstrip(".") + ".")

    if people_disp:
        sentences.append(f"Reported people affected: {people_disp}.")
    if hh:
        sentences.append(f"Approximately {hh} {hh_unit} are reported to be affected.")
    elif aff_scope and not people_disp:
        sentences.append(f"Reported affected scope: {aff_scope}.")
    if impact and impact.casefold() not in " ".join(sentences).casefold():
        sentences.append(impact[0].upper() + impact[1:] + ".")
    if prev and prev.casefold() not in " ".join(sentences).casefold():
        sentences.append(f"Previous report noted: {prev}.")
    if safety and safety.casefold() not in " ".join(sentences).casefold():
        sentences.append(f"Safety concern reported: {safety}.")
    action_phrase = req_action or "inspection and appropriate action"
    if action_phrase.casefold() not in " ".join(sentences).casefold():
        sentences.append(f"The citizen requests {action_phrase}.")
    return " ".join(sentences)


def evaluate_readiness_and_next_question(
    memory: dict[str, Any],
    *,
    category_row: CategoryMaster | None,
    description: str,
    location: str,
    is_sensitive: bool = False,
    has_photos: bool = False,
    photo_declined: bool = False,
    draft_version: int = 1,
    lang: str = "en",
) -> dict[str, Any]:
    """Evaluate mandatory completeness and return AT MOST ONE focused follow-up question."""
    facts = memory.get("facts") or {}
    asked = set(memory.get("asked_fields") or [])
    confirmed: list[str] = []
    missing_mandatory: list[str] = []
    missing_recommended: list[str] = []
    optional_fields: list[str] = []

    if len((description or "").strip()) >= 10:
        confirmed.append("description")
    else:
        missing_mandatory.append("more_description")

    loc_ok = has_specific_location(facts, location)
    if loc_ok:
        confirmed.append("location")
    else:
        missing_mandatory.append("location")

    if category_row is not None:
        confirmed.append("category")

    if facts.get("landmark") or facts.get("street"):
        confirmed.append("landmark")
    elif loc_ok and "landmark" not in asked:
        missing_recommended.append("landmark")

    if facts.get("duration_text"):
        confirmed.append("duration_text")
    elif loc_ok and "duration_text" not in asked:
        missing_recommended.append("duration_text")

    if isinstance(facts.get("affected_people"), dict) and facts["affected_people"].get("display"):
        confirmed.append("affected_people")
    elif loc_ok and "affected_people" not in asked:
        missing_recommended.append("affected_people")

    if not has_photos and not photo_declined:
        optional_fields.append("photo_optional")

    memory["confirmed_fields"] = confirmed
    memory["optional_fields"] = optional_fields

    # Priority order: 1) mandatory missing description, 2) mandatory missing location,
    # 3) one category-aware detail (landmark, then duration) — NEVER repeat already-asked fields!
    next_field: str | None = None
    next_question: str | None = None
    if "more_description" in missing_mandatory:
        next_field = "more_description"
        next_question = "Could you briefly describe what civic problem you are facing?"
    elif "location" in missing_mandatory:
        next_field = "location"
        if category_row and "water" in (category_row.category or "").lower():
            next_question = "I understand. Could you tell me the locality where the water issue is happening?"
        elif category_row and "electric" in (category_row.category or "").lower():
            next_question = "Please share the exact area or locality of this electrical hazard so it can be escalated immediately."
        else:
            next_question = "Could you tell me the locality and taluka where this issue is happening?"
    elif is_sensitive and "safety_concerns" not in asked and not facts.get("safety_concerns"):
        # Sensitive safety hazard: ask landmark first if missing, otherwise safety/danger.
        if "landmark" in missing_recommended:
            next_field = "landmark"
            next_question = "Which nearby landmark or street can help locate this quickly?"
    elif "landmark" in missing_recommended:
        next_field = "landmark"
        place_label = str(facts.get("locality") or facts.get("taluka") or location).strip()
        next_question = (
            f"Got it. Is there a nearby landmark or street in {place_label} so the department can locate this?"
            if place_label
            else "Is there a nearby landmark or street so the department can locate this?"
        )
    elif "duration_text" in missing_recommended:
        next_field = "duration_text"
        next_question = {
            "mr": "तुम्हाला ही समस्या किती दिवसांपासून येत आहे?",
            "hi": "आपको यह समस्या कितने समय से हो रही है?",
        }.get(lang, "How long have you been experiencing this problem?")
    elif "affected_people" in missing_recommended:
        next_field = "affected_people"
        next_question = {
            "mr": "या समस्येमुळे अंदाजे किती लोक प्रभावित झाले आहेत?",
            "hi": "इस समस्या से लगभग कितने लोग प्रभावित हैं?",
        }.get(lang, "Approximately how many people are affected by this problem?")

    if next_field:
        memory["last_asked_field"] = next_field
        memory["last_asked_question"] = next_question
        if next_field not in asked:
            memory["asked_fields"] = list(memory.get("asked_fields") or []) + [next_field]
        conv_state = "AWAITING_CLARIFICATION"
        memory["presented_for_review_version"] = None
    else:
        memory["last_asked_field"] = None
        memory["last_asked_question"] = None
        conv_state = "AWAITING_CITIZEN_CONFIRMATION" if not missing_mandatory else "COLLECTING_DETAILS"
        if not missing_mandatory:
            memory["presented_for_review_version"] = draft_version

    memory["conversation_state"] = conv_state
    missing_details_out = list(missing_mandatory)
    if next_field == "landmark" and "landmark_or_ward" not in missing_details_out:
        missing_details_out.append("landmark_or_ward")
    missing_details_out.extend(optional_fields)

    return {
        "ready_for_review": len(missing_mandatory) == 0 and next_field is None,
        "can_submit": len(missing_mandatory) == 0 and category_row is not None,
        "conversation_state": conv_state,
        "missing_mandatory": missing_mandatory,
        "missing_details": missing_details_out,
        "next_field": next_field,
        "next_question": next_question,
    }
