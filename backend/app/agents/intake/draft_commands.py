"""Explicit unambiguous conversational commands for the active grievance draft."""

from __future__ import annotations

import re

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
    r"(?:start|create|file|report|open)(?: a| an)? (?:new|another|different|separate) (?:grievance|complaint|issue|report)"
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
    },
}


def draft_command(text: str) -> str | None:
    """Return an explicit draft command ONLY when unambiguous (never matches questions/negations)."""
    raw = (text or "").strip()
    if not raw or _QUESTION_RE.search(raw) or _NEGATION_RE.search(raw):
        return None
    phrase = " ".join(raw.casefold().replace(",", " ").replace("'", "").split()).rstrip(".!।")
    phrase = phrase.removeprefix("please ").removesuffix(" please").strip()
    if not phrase:
        return None
    patterns = (
        ("new_grievance", _NEW_GRIEVANCE),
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
