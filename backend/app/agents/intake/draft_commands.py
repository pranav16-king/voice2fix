"""Explicit commands for the open draft. The client performs authorized actions."""
import re

_SUBMIT = re.compile(
    r"(?:(?:without (?:a )?photo|no photo)(?: and)? )?"
    r"(?:submit|confirm and submit)"
    r"(?: (?:the |my |this )?(?:draft|complaint|grievance|it))?"
    r"(?: now)?(?: without (?:a )?photo)?"
)
_CANCEL = re.compile(r"(?:cancel|discard)(?: (?:the |my |this )?(?:draft|complaint|grievance|it))?(?: now)?")
_LOCATION = re.compile(r"(?:use|detect|share|add|get)(?: my| the)?(?: current| live| gps)? location")
_LOCAL = {
    "submit": {"सबमिट", "सबमिट करा", "सबमिट करो", "अभी सबमिट करो", "जमा करें",
               "तक्रार नोंदवा", "फोटोशिवाय सबमिट करा", "बिना फोटो के सबमिट करो"},
    "cancel": {"रद्द करा", "रद्द करो", "रद्द करें", "ड्राफ्ट रद्द करा", "ड्राफ्ट रद्द करो", "कैंसल करो"},
    "location": {"माझे स्थान वापरा", "माझे लोकेशन वापरा", "मेरी लोकेशन लो", "मेरा स्थान इस्तेमाल करें"},
}


def draft_command(text: str) -> str | None:
    phrase = " ".join(text.casefold().replace(",", " ").split()).rstrip(".!।")
    phrase = phrase.removeprefix("please ").removesuffix(" please")
    for action, pattern in (("submit", _SUBMIT), ("cancel", _CANCEL), ("location", _LOCATION)):
        if pattern.fullmatch(phrase) or phrase in _LOCAL[action]:
            return action
    return None
