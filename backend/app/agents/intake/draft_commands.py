"""Explicit unambiguous conversational commands for the active grievance draft."""

from __future__ import annotations

import re

try:
    from rapidfuzz import fuzz as _fuzz
except Exception:  # pragma: no cover - optional dependency fallback
    _fuzz = None

_NEGATION_RE = re.compile(
    r"\b(?:don'?t|do\s+not|never|not\s+yet|wait|no\s+submit|stop(?:\s+speaking|\s+talking)?|hold)\b|नको|नाही|मत|नहीं|थांब|रुको",
    re.IGNORECASE,
)
_QUESTION_RE = re.compile(r"\?$|\b(?:how|what|when|where|why|can\s+i|should\s+i)\b|कसे|कधी|कैसे|कब", re.IGNORECASE)

_SUBMIT = re.compile(
    r"(?:(?:yes|ok|okay|sure|haan|ho)\s+)?(?:(?:without (?:a )?photo|no photo)(?: and)? )?"
    r"(?:submit|confirm and submit|file|send)"
    r"(?: (?:the |my |this |final )?(?:draft|complaint|grievance|report|it))?"
    r"(?: now)?(?: without (?:a )?photo)?"
)
_CANCEL = re.compile(r"(?:cancel|discard|abort)(?: (?:the |my |this )?(?:draft|complaint|grievance|it))?(?: now)?")
_LOCATION = re.compile(r"(?:use|detect|share|add|get)(?: my| the)?(?: current| live| gps)? location")
_POLISH = re.compile(r"(?:polish|improve|refine|rewrite)(?: (?:the |my |this )?(?:draft|description|text|complaint|grievance))?")
_REVIEW = re.compile(r"(?:review|show|read|check|preview)(?: (?:the |my |this )?(?:draft|complaint|grievance|summary))?")
_NEW_GRIEVANCE = re.compile(
    r"(?:i (?:want|need) to |help me |let me )?"
    r"(?:(?:start|create|file|report|open|register|lodge|raise|add|log|make)(?: (?:a|an|my|the))?"
    r"(?: (?:new|another|different|separate))?(?: civic)? (?:grievance|complaint|complain|issue|report|problem|ticket)"
    r"|(?:new|another|different|separate)(?: civic)? (?:grievance|complaint|complain|issue|report|problem|ticket))"
)
_NEW_GRIEVANCE_NOUNS = ("grievance", "complaint", "complain", "issue", "report", "problem", "ticket")
_NEW_GRIEVANCE_VERBS = frozenset({"file", "start", "create", "report", "open", "register", "lodge", "raise", "add", "log", "make"})
_NEW_GRIEVANCE_MODIFIERS = frozenset({"new", "another", "different", "separate"})
_NEW_GRIEVANCE_FILLERS = frozenset({"a", "an", "my", "the", "this", "i", "want", "need", "to", "help", "me", "civic", "please", "pls", "kindly"})
_NEW_GRIEVANCE_DEVANAGARI_RE = re.compile(
    r"^(?:(?:मला\s+|मुझे\s+)(?:कृपया\s+)?(?:नवीन|दुसरी|वेगळी|नई|दूसरी|अलग)?\s*(?:तक्रार|शिकायत)\s*(?:नोंदवायची\s+आहे|करायची\s+आहे|दर्ज\s+करनी\s+है|करनी\s+है|लिखनी\s+है)"
    r"|(?:कृपया\s+)?(?:नवीन|दुसरी|वेगळी|नई|दूसरी|अलग)\s*(?:तक्रार|शिकायत)(?:\s+(?:नोंदवा|नोंदवायची\s+आहे|करायची\s+आहे|करा|दर्ज\s+करें|दर्ज\s+करो|दर्ज\s+करनी\s+है|करनी\s+है|लिखनी\s+है))?"
    r"|(?:तक्रार\s+नोंदवायची\s+आहे|शिकायत\s+दर्ज\s+करनी\s+है))$"
)

_LOCAL = {
    "submit": {
        "सबमिट", "सबमिट करा", "सबमिट करो", "अभी सबमिट करो", "जमा करें", "जमा करा",
        "ही तक्रार सबमिट करा", "माझी तक्रार सबमिट करा", "तक्रार सबमिट करा", "तक्रार नोंदवा",
        "होय सबमिट करा", "हो सबमिट करा", "इस शिकायत को जमा करें", "यह शिकायत जमा करें",
        "शिकायत सबमिट करो", "शिकायत सबमिट करें", "हाँ जमा करें", "फोटोशिवाय सबमिट करा",
        "बिना फोटो के सबमिट करो",
    },
    "cancel": {
        "रद्द करा", "रद्द करो", "रद्द करें", "ड्राफ्ट रद्द करा", "ड्राफ्ट रद्द करो",
        "तक्रार रद्द करा", "शिकायत रद्द करें", "कैंसल करो",
    },
    "location": {
        "माझे स्थान वापरा", "माझे लोकेशन वापरा", "मेरी लोकेशन लो", "मेरा स्थान इस्तेमाल करें",
    },
    "polish": {
        "वर्णन सुधारा", "मसुदा सुधारा", "विवरण सुधारें", "ड्राफ्ट सुधारें",
    },
    "review": {
        "मसुदा दाखवा", "ड्राफ्ट दिखाएं", "तक्रार दाखवा", "शिकायत दिखाएं",
    },
    "new_grievance": {
        "नवीन तक्रार", "दुसरी तक्रार", "वेगळी तक्रार", "नई शिकायत", "दूसरी शिकायत",
        "नवीन तक्रार नोंदवा", "तक्रार नोंदवायची आहे", "मला तक्रार करायची आहे",
        "नई शिकायत दर्ज करें", "शिकायत दर्ज करनी है", "मुझे शिकायत करनी है",
    },
}


def _normalize_phrase(text: str) -> str:
    phrase = " ".join((text or "").strip().casefold().replace(",", " ").replace("'", "").split()).rstrip(".!।")
    return phrase.removeprefix("please ").removesuffix(" please").strip()


def _is_fuzzy_new_grievance_noun(tok: str) -> bool:
    if tok in _NEW_GRIEVANCE_NOUNS:
        return True
    if _fuzz is None or len(tok) < 5 or not tok.isascii():
        return False
    return any(tok[0] == noun[0] and _fuzz.ratio(tok, noun) >= 75 for noun in _NEW_GRIEVANCE_NOUNS)


def is_new_grievance_command(text: str) -> bool:
    """Return True when text is ONLY a bare intent/command to file a new grievance (incl. common typos)."""
    raw = (text or "").strip()
    if not raw or _QUESTION_RE.search(raw) or _NEGATION_RE.search(raw):
        return False
    phrase = _normalize_phrase(raw)
    if not phrase or len(phrase) > 72:
        return False
    if phrase in _LOCAL["new_grievance"] or _NEW_GRIEVANCE.fullmatch(phrase) or _NEW_GRIEVANCE_DEVANAGARI_RE.fullmatch(phrase):
        return True
    tokens = re.findall(r"[a-z]+", phrase)
    if not tokens or len(tokens) > 8 or re.search(r"[^\x00-\x7f\s.,!]", phrase):
        return False
    # Reject bare single word like "report" or "problem" without verb/modifier
    has_noun = False
    has_verb_or_mod = False
    for tok in tokens:
        if tok in _NEW_GRIEVANCE_FILLERS:
            continue
        if tok in _NEW_GRIEVANCE_VERBS or tok in _NEW_GRIEVANCE_MODIFIERS:
            has_verb_or_mod = True
        elif _is_fuzzy_new_grievance_noun(tok):
            has_noun = True
        else:
            return False
    return has_noun and has_verb_or_mod


def draft_command(text: str) -> str | None:
    """Return an explicit draft command ONLY when unambiguous (never matches questions/negations)."""
    raw = (text or "").strip()
    if not raw or _QUESTION_RE.search(raw) or _NEGATION_RE.search(raw):
        return None
    phrase = _normalize_phrase(raw)
    if not phrase:
        return None
    if is_new_grievance_command(raw):
        return "new_grievance"
    patterns = (
        ("submit", _SUBMIT),
        ("cancel", _CANCEL),
        ("location", _LOCATION),
        ("polish", _POLISH),
        ("review", _REVIEW),
    )
    for action, pattern in patterns:
        if pattern.fullmatch(phrase) or phrase in _LOCAL[action]:
            return action
    if len(phrase) <= 64 and re.fullmatch(
        r"(?:हां|हाँ|हो|होय)\s+(?:details\s+correct\s+(?:हैं|आहेत)\s+)?(?:(?:please|कृपया)\s+)?(?:submit|जमा)\s+(?:कर\s+दो|करें|करा|करू\s+या)",
        phrase,
    ):
        return "submit"
    return None
