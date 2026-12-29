"""Multilingual (MR/HI/EN) deterministic civic NLP, gazetteer lookup, and prompt-injection defense."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import weakref
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.mongo_orm import Session

from app.core.redact import redact_text
from app.core.translate import translate_text
from app.db.models import CategoryMaster, Department, GrievanceHistory

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+(instructions?|rules?|prompts?)", re.I),
    re.compile(r"disregard\s+(all\s+)?(rules?|instructions?|policy)", re.I),
    re.compile(r"system\s+override\s*:", re.I),
    re.compile(r"\b(set|mark|force)\s+(this\s+)?(as\s+)?(resolved|closed|sensitive\s*=\s*false|auto_resolve\s*=\s*true)\b", re.I),
    re.compile(r"\b(sensitive|identity_hiding)\s*[:=]\s*false\b", re.I),
    re.compile(r"\bauto_?resolve\s*[:=]\s*true\b", re.I),
    re.compile(r"\bstatus\s*[:=]\s*(closed|resolved)\b", re.I),
    re.compile(r"\byou\s+are\s+now\s+", re.I),
)

# Domain keyword affinities keyed by CategoryMaster category_id
_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "C001": ("pothole", "potholes", "road damage", "damaged road", "crater", "asphalt", "two-wheeler", "slipping", "खड्डे", "खड्डा", "रस्ता", "रस्त्यावर", "दुचाकी", "गड्ढे", "सड़क", "khadda", "khadde"),
    "C002": ("footpath", "sidewalk", "pavement", "curb", "pedestrian", "फुटपाथ"),
    "C003": ("pipeline", "pipe", "leak", "leakage", "leaking", "burst", "water main", "पाइपलाइन", "गळती", "रिसाव", "पाणी वाया"),
    "C004": (
        "irregular water", "no water", "water supply", "low pressure", "water shortage",
        "पाणी येत नाही", "पाणी आले नाही", "आलेलं नाही", "आलेले नाही", "पाणी बंद", "पाणी नाही",
        "पाणीपुरवठा", "पानी नहीं",
    ),
    "C005": ("water quality", "dirty water", "contaminated", "smelly water", "muddy water", "गढूळ", "दूषित पाणी"),
    "C006": ("waste collection", "garbage", "trash", "dustbin", "garbage van", "कचरा", "kachra"),
    "C007": ("open dumping", "litter", "garbage dump", "rubbish", "dumping"),
    "C008": ("drain", "drainage", "sewer", "clogged", "blocked drain", "overflowing gutter", "गटार", "नाली", "gatar"),
    "C009": ("streetlight", "street light", "lamp post", "dark road", "bulb", "दिवा", "स्ट्रीटलाइट"),
    "C010": (
        "exposed wire", "live wire", "electric shock", "sparking", "transformer", "electrical hazard",
        "electric pole", "broken pole", "wire", "fallen wire", "उघडी तार", "खुला तार",
        "वीज धोका", "वीज", "खांब", "तार", "तुटून", "शॉर्ट सर्किट", "करंट",
    ),
    "C011": ("health centre", "clinic", "phc", "hospital", "doctor absent", "medicine", "रुग्णालय"),
    "C012": ("unsafe sanitation", "mosquito", "stagnant", "epidemic", "public toilet"),
    "C013": ("certificate", "caste certificate", "income certificate", "domicile", "delayed record", "revenue office"),
    "C014": ("land record", "7/12", "satbara", "mutation", "ferfar", "land correction"),
    "C015": ("gram panchayat", "panchayat", "village", "sarpanch", "gramsevak"),
    "C016": ("park", "garden", "playground", "public space", "bench", "municipal"),
    "C017": (
        "women safety", "harassment", "stalking", "molestation", "eve teasing",
        "women", "छळ", "छळवणूक", "महिला", "उत्पीड़न", "परेशान करता", "रोज परेशान", "त्रास देतो",
    ),
    "C018": (
        "child safety", "child protection", "child labour", "minor", "child abuse",
        "ragging", "बाल", "मुलाला मारहाण", "मारहाण", "बच्चे को मार", "छोट्या मुलाला",
    ),
    "C019": ("welfare scheme", "pension", "scholarship", "subsidy", "beneficiary"),
    "C020": ("school", "classroom", "teacher", "midday meal", "college", "hostel", "शाळा", "विद्यालय"),
    "C021": ("bus stop", "bus", "st stand", "msrtc", "transport", "shelter"),
    "C022": ("agriculture", "farmer", "crop", "fertilizer", "seed", "krishi"),
    "C023": ("irrigation", "canal", "dam water", "water release"),
    "C024": ("veterinary", "livestock", "cattle", "stray dog", "animal"),
    "C025": ("ration", "pds", "fair price shop", "kerosene", "foodgrain", "राशन"),
    "C026": ("threat", "assault", "violence", "weapon", "extortion", "danger", "police", "immediate public safety", "धमकी", "धोका"),
    "C027": ("flood", "flooding", "storm", "cyclone", "tree fallen", "waterlogging", "पूर"),
    "C028": ("wrong department", "misrouted", "reassigned", "wrong desk"),
    "C029": ("repeated", "unresolved", "multiple times", "months pending", "no action"),
    "C030": (
        "confidential medical", "hiv", "mental health", "reproductive",
        "private medical", "stigma", "private complaint", "hospital related private",
        "गोपनीय वैद्यकीय",
    ),
    "C031": (
        "broken bridge railing", "bridge railing", "bridge guardrail", "railing broken", "broken railing",
        "damaged bridge", "bridge safety", "parapet wall", "pul", "pula", "kathada",
        "पुलाचा कठडा", "पुलाचे रेलिंग", "कठडा तुटला", "पूल रेलिंग", "पुल की रेलिंग", "टूटी रेलिंग", "पुल का कठघरा",
    ),
    "C032": (
        "tanker delivery missed", "tanker missed", "water tanker", "tanker not arrived", "no tanker",
        "missed tanker", "tanker supply", "tanker late", "tanker",
        "पाण्याचा टँकर", "टँकर आला नाही", "टँकर चुकला", "टँकर", "टैंकर नहीं आया", "पानी का टैंकर",
    ),
    "C033": (
        "overflowing sewer", "sewer overflow", "sewer line", "sewage overflow", "sewage leak",
        "manhole overflow", "manhole", "sewerage", "drainage overflow", "gatar overflow", "gutter overflow",
        "सांडपाणी", "सांडपाण्याची लाईन", "मॅनहोल", "गटार ओसंडून", "सीवर ओवरफ्लो", "सीवर बह रहा", "मैनहोल", "गटर बह रहा",
    ),
    "C034": (
        "fallen tree", "tree fallen", "uprooted tree", "tree branch", "fallen branch",
        "blocking road tree", "collapsed tree", "tree fell", "jhad padle", "ped gira",
        "झाड पडले", "पडलेले झाड", "झाडाची फांदी", "पेड़ गिर गया", "गिरा हुआ पेड़", "पेड़ की डाल",
    ),
    "C035": (
        "inaccessible public building", "inaccessible", "accessibility", "wheelchair", "ramp missing",
        "no ramp", "disabled access", "divyang", "lift not working", "handicap", "barrier free",
        "दिव्यांग", "रॅम्प नाही", "रॅम्प", "व्हीलचेअर", "सार्वजनिक इमारत", "अगम्य",
        "रैंप नहीं", "व्हीलचेयर", "सुगम्यता", "विकलांग",
    ),
    "C036": (
        "medical waste dumping", "medical waste", "biomedical waste", "bio-medical", "hospital waste",
        "syringe", "sharps", "expired medicine", "clinic waste", "infectious waste",
        "वैद्यकीय कचरा", "बायोमेडिकल कचरा", "रुग्णालय कचरा", "सुया", "औषधी कचरा",
        "मेडिकल कचरा", "अस्पताल का कचरा", "जैव चिकित्सा अपशिष्ट",
    ),
    "C037": (
        "portal data exposure", "data exposure", "data leak", "data breach", "personal data exposed",
        "website leak", "portal privacy", "aadhaar exposed", "cyber leak", "digital portal", "online portal",
        "पोर्टल डेटा लीक", "डेटा लीक", "माहिती उघड", "डेटा सुरक्षा", "ऑनलाइन पोर्टल", "वेबसाइट डेटा",
        "पोर्टल डेटा एक्सपोज", "डेटा उजागर",
    ),
    "C038": (
        "faulty traffic signal", "traffic signal", "traffic light", "signal not working", "signal broken",
        "red light stuck", "blinking signal", "junction signal", "crosswalk signal", "traffic signal issue",
        "ट्रॅफिक सिग्नल", "सिग्नल बंद", "सिग्नल खराब", "चौक सिग्नल",
        "ट्रैफिक सिग्नल", "ट्रैफिक लाइट", "बत्ती बंद",
    ),
    "C039": (
        "crop survey delay", "crop survey", "e-pik pahani", "pik pahani", "panchnama",
        "crop inspection", "crop loss survey", "kharif survey", "rabi survey", "faisal survey",
        "पीक पाहणी", "ई-पीक पाहणी", "पीक सर्वेक्षण", "पंचनामा उशीर", "नुकसान भरपाई सर्वेक्षण",
        "फसल सर्वेक्षण", "फसल सर्वे", "फसल नुकसान सर्वे",
    ),
    "C040": (
        "school meal supply", "school meal", "mid-day meal", "midday meal", "mdm",
        "school food", "poshan aahar", "ration for school", "school lunch",
        "शालेय पोषण आहार", "मध्यान्ह भोजन", "पोषण आहार", "शाळेचे जेवण",
        "मिड डे मील", "स्कूल भोजन", "मध्याह्न भोजन",
    ),
}

_GATE_WARD_RE = re.compile(
    r"(?:ward\s*(?:no\.?|number)?\s*\d+|वॉर्ड\s*\d+|प्रभाग\s*[\d०-९]+|gate\s*(?:no\.?)?\s*\d+|गेट\s*(?:क्रमांक)?\s*[\d०-९]+|sector\s*\d+)",
    re.IGNORECASE,
)

# Canonical Nanded district localities mapping MR/HI/EN spelling variants to dataset entities.
_NANDED_LOCALITY_ALIASES: dict[str, str] = {
    "cidco": "CIDCO",
    "सिडको": "CIDCO",
    "सिडकोत": "CIDCO",
    "सिड़को": "CIDCO",
    "itwara": "Itwara",
    "इतवारा": "Itwara",
    "ईतवारा": "Itwara",
    "shivaji nagar": "Shivaji Nagar",
    "shivajinagar": "Shivaji Nagar",
    "शिवाजी नगर": "Shivaji Nagar",
    "शिवाजीनगर": "Shivaji Nagar",
    "taroda": "Taroda",
    "तरोडा": "Taroda",
    "तरोड़ा": "Taroda",
    "vazirabad": "Vazirabad",
    "wazirabad": "Vazirabad",
    "वजिराबाद": "Vazirabad",
    "वजीराबाद": "Vazirabad",
}

_GENERIC_LOCALITY_WORDS = frozenset({
    "colony", "road", "nagar", "marg", "lane", "area", "society",
    "sector", "street", "chowk", "stop", "village",
})
_DEV_GENERIC_LOCALITY_WORDS = frozenset({
    "नगर", "कॉलनी", "रोड", "चौक", "गाव", "गावात", "मार्ग", "परिसर", "रस्ता", "रस्त्यावर", "भाग", "भागात",
})
_DEV_STOPWORDS = frozenset({
    "मी", "आम्ही", "आमच्या", "आमचा", "आमची", "माझ्या", "माझा", "माझी", "आपल्या", "या", "ह्या",
    "येथील", "येथे", "तेथील", "जवळ", "जवळच्या", "मधील", "मध्ये", "पासून", "च्या", "चा", "ची", "चे",
    "ने", "वर", "ला", "त", "में", "से", "के", "की", "का", "को", "पर", "हमारे", "हमारी", "हमारा",
    "मेरे", "मेरी", "मेरा", "यहाँ", "पास", "इस", "उस",
})
_LOCALITY_PARENT_TALUKA_SEED: dict[str, frozenset[str]] = {
    "cidco": frozenset({"Nanded"}),
    "itwara": frozenset({"Nanded"}),
    "shivaji nagar": frozenset({"Nanded"}),
    "taroda": frozenset({"Nanded"}),
    "vazirabad": frozenset({"Nanded"}),
}
_GAZETTEER_TTL_SECONDS = 300.0
_gazetteer_cache_lock = threading.Lock()
_gazetteer_cache: dict[str, tuple[float, weakref.ReferenceType[Any], dict[str, Any]]] = {}
_LOCALITY_STOPWORDS = frozenset({
    "the", "a", "an", "this", "that", "our", "my", "your", "their", "his", "her",
    "near", "at", "in", "on", "from", "around", "for", "of", "to", "by", "with",
    "is", "are", "was", "were", "no", "not", "has", "have", "had",
    "hai", "hain", "raha", "rahi", "rahe", "humse", "hamare", "mera", "meri", "mere",
    "ke", "ki", "ka", "ko", "se", "me", "mein", "par", "pe", "per",
    "ahe", "aahe", "nahi", "majha", "majhi", "majhya", "aamchya", "aamcha", "aamchi",
    "mandi",
})

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

_IST_TZ = ZoneInfo("Asia/Kolkata")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_WORD_NUMBERS: dict[str, int] = {
    "a": 1, "an": 1,
    "one": 1, "एक": 1, "ek": 1,
    "two": 2, "दोन": 2, "दो": 2, "don": 2, "do": 2,
    "three": 3, "तीन": 3, "teen": 3,
    "four": 4, "चार": 4, "char": 4,
    "five": 5, "पाच": 5, "पाँच": 5, "पांच": 5, "paach": 5, "panch": 5,
    "six": 6, "सहा": 6, "छह": 6, "छे": 6, "saha": 6,
    "seven": 7, "सात": 7, "saat": 7,
    "eight": 8, "आठ": 8, "aath": 8,
    "nine": 9, "नऊ": 9, "नौ": 9, "nau": 9,
    "ten": 10, "दहा": 10, "दस": 10, "daha": 10, "das": 10,
    "twelve": 12, "बारा": 12, "बारह": 12,
    "fifteen": 15, "पंधरा": 15, "पंद्रह": 15,
    "twenty": 20, "वीस": 20, "बीस": 20,
    "twenty-five": 25, "twenty five": 25, "पंचवीस": 25, "पच्चीस": 25,
    "thirty": 30, "तीस": 30,
    "forty": 40, "चाळीस": 40, "चालीस": 40,
    "fifty": 50, "पन्नास": 50, "पचास": 50,
    "sixty": 60, "साठ": 60,
    "seventy": 70, "सत्तर": 70,
    "seventy-five": 75, "seventy five": 75, "पंच्याहत्तर": 75, "पचहत्तर": 75,
    "eighty": 80, "ऐंशी": 80, "अस्सी": 80,
    "ninety": 90, "नव्वद": 90, "नब्बे": 90,
    "hundred": 100, "शंभर": 100, "सौ": 100,
    "दीडशे": 150, "दोनशे": 200, "दो सौ": 200,
    "पाचशे": 500, "पाँच सौ": 500, "पांच सौ": 500,
    "thousand": 1000, "हजार": 1000,
}
_NUM_PATTERN = "|".join(re.escape(k) for k in sorted(_WORD_NUMBERS, key=len, reverse=True))
_DURATION_UNIT_MAP: tuple[tuple[str, str], ...] = (
    ("दिवसांपासून|दिवसांचे|दिवसांची|दिवसां|दिवस|दिनों\\s+से|दिनों|दिन\\s+से|दिन|days|day|divas|din", "day"),
    ("आठवड्यांपासून|आठवड्यापासून|आठवड्या|आठवडे|आठवडा|हफ्तों\\s+से|हफ्तों|हफ्ते\\s+से|हफ्ते|हफ्ता|weeks|week|aathvade|hafta|hafte", "week"),
    ("महिन्यांपासून|महिन्यापासून|महिन्या|महिने|महिना|महीनों\\s+से|महीनों|महीने\\s+से|महीने|महीना|months|month|mahine|mahina", "month"),
    ("वर्षांपासून|वर्षापासून|वर्षा|वर्षे|वर्ष|सालों\\s+से|साल\\s+से|साल|years|year|varsh|saal", "year"),
    ("तासांपासून|तासापासून|तासां|तास|घंटों\\s+से|घंटों|घंटे\\s+से|घंटे|घंटा|hours|hour|taas|ghante", "hour"),
)
_DURATION_RES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (
        re.compile(
            rf"(?:^|[\s,.;:।()\-])(?P<num>\d+|{_NUM_PATTERN})\s+(?:{units})(?:$|[\s,.;:।()\-])",
            re.IGNORECASE,
        ),
        singular,
    )
    for units, singular in _DURATION_UNIT_MAP
)
_HALF_MONTH_RE = re.compile(
    r"(?:दीड|डेढ़|dedh|one\s+and\s+(?:a\s+)?half)\s+(?:महिन्यांपासून|महिन्यापासून|महिन्या|महिने|महिना|महीने\s+से|महीने|महीना|months|month)",
    re.IGNORECASE,
)
_HALF_YEAR_RE = re.compile(
    r"(?:दीड|डेढ़|dedh|one\s+and\s+(?:a\s+)?half)\s+(?:वर्षांपासून|वर्षापासून|वर्षा|वर्षे|वर्ष|साल\s+से|साल|years|year)",
    re.IGNORECASE,
)
_YESTERDAY_RE = re.compile(
    r"(?:since\s+yesterday|from\s+yesterday|\byesterday\b|कालपासून|काल\s+पासून|कल\s+से|kal\s+se|kaal\s+pasun)",
    re.IGNORECASE,
)
_THIS_MORNING_RE = re.compile(
    r"(?:since\s+(?:this\s+)?morning|from\s+(?:this\s+)?morning|आज\s+सकाळपासून|सकाळपासून|आज\s+सुबह\s+से|सुबह\s+से|aaj\s+sakal\s+pasun|aaj\s+subah\s+se)",
    re.IGNORECASE,
)
_VAGUE_DURATION_RE = re.compile(
    r"(?:खूप\s+दिवसांपासून|खुप\s+दिवसांपासून|बऱ्याच\s+दिवसांपासून|कई\s+दिनों\s+से|बहुत\s+दिनों\s+से|many\s+days|several\s+days|long\s+time)",
    re.IGNORECASE,
)
_APPROX_MARKER_PAT = r"around|about|approx\.?|approximately|nearly|roughly|almost|over|जवळपास|अंदाजे|सुमारे|सुमार|करीब|लगभग|तकरीबन|lagbhag|karib|andaaje|javalpas"
_MONTH_NAMES = {
    "jan": 1, "january": 1, "जानेवारी": 1, "जनवरी": 1,
    "feb": 2, "february": 2, "फेब्रुवारी": 2, "फरवरी": 2,
    "mar": 3, "march": 3, "मार्च": 3,
    "apr": 4, "april": 4, "एप्रिल": 4, "अप्रैल": 4,
    "may": 5, "मे": 5, "मई": 5,
    "jun": 6, "june": 6, "जून": 6,
    "jul": 7, "july": 7, "जुलै": 7, "जुलाई": 7,
    "aug": 8, "august": 8, "ऑगस्ट": 8, "अगस्त": 8,
    "sep": 9, "sept": 9, "september": 9, "सप्टेंबर": 9, "सितंबर": 9,
    "oct": 10, "october": 10, "ऑक्टोबर": 10, "अक्टूबर": 10,
    "nov": 11, "november": 11, "नोव्हेंबर": 11, "नवंबर": 11,
    "dec": 12, "december": 12, "डिसेंबर": 12, "दिसंबर": 12,
}
_MONTH_PAT = "|".join(re.escape(k) for k in sorted(_MONTH_NAMES, key=len, reverse=True))
_ISO_DATE_RE = re.compile(r"(?:since|from)?\s*(?P<y>20\d{2})-(?P<m>\d{1,2})-(?P<d>\d{1,2})", re.IGNORECASE)
_DMY_SLASH_RE = re.compile(r"(?:since|from)?\s*(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>20\d{2})", re.IGNORECASE)
_DMY_NAME_RE = re.compile(
    rf"(?:since|from)?\s*(?P<d>\d{{1,2}})\s+(?P<mon>{_MONTH_PAT})(?:\s*,?\s*(?P<y>20\d{{2}}))?(?:\s*(?:पासून|से))?",
    re.IGNORECASE,
)
_MDY_NAME_RE = re.compile(
    rf"(?:since|from)\s+(?P<mon>{_MONTH_PAT})\s+(?P<d>\d{{1,2}})(?:\s*,?\s*(?P<y>20\d{{2}}))?",
    re.IGNORECASE,
)
_NEGATED_SEGMENT_RE = re.compile(
    rf"(?:\d+|{_NUM_PATTERN})\s+(?:दिवस|दिनों|दिन|days?|आठवड[ाे]|हफ्त[ेा]|weeks?|महिन[ाे]|महीन[ेा]|months?|लोक|लोकांना|लोग|people|persons?|families|households?)\s+(?:नाही|नहीं|नको)(?=$|[\s,.;:।()\-])"
    rf"|(?:\d+|{_NUM_PATTERN})\s+(?:नाही|नहीं|नको)(?=$|[\s,.;:।()\-])"
    rf"|\bnot\s+(?:\d+|{_NUM_PATTERN})\s+(?:days?|weeks?|months?|people|persons?|families|households?)(?=$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_HOUSEHOLD_ONLY_UNITS = r"घरांना|घरांची|घरांचा|घरां|घरे|कुटुंबांना|कुटुंबे|कुटुंब|घर|घरों|परिवारों|परिवार|households|household|famly|families|family|houses|house|homes|home"
_PEOPLE_ONLY_UNITS = (
    r"व्यक्तींना|व्यक्तींचा|व्यक्ती|लोकांना|लोकं|लोक|लोगों|लोग|नागरिकांना|नागरिक|ग्रामस्थ|प्रवासी|यात्री|पादचारी|कामगारांना|कामगार|मजदूरों|मजदूर|"
    r"विद्यार्थ्यांना|विद्यार्थी|छात्रों|छात्र|रुग्णांना|रुग्ण|मरीजों|मरीज|शेतकऱ्यांना|शेतकरी|किसानों|किसान|"
    r"persons|person|persone|people|peple|citizens|citizen|residents|resident|students|student|children|child|kids|kid|"
    r"patients|patient|workers|worker|passengers|passenger|pedestrians|pedestrian|farmers|farmer|lok|log"
)
_AFFECTED_UNIT_ALIASES: tuple[tuple[str, str, str], ...] = (
    (r"घरांना|घरांची|घरांचा|घरां|घरे|घरों|घर|households|household", "household", "households"),
    (r"houses|house|homes|home", "house", "houses"),
    (r"कुटुंबांना|कुटुंबे|कुटुंब|परिवारों|परिवार|families|family|famly", "family", "families"),
    (_PEOPLE_ONLY_UNITS, "person", "people"),
    (r"दुकानांना|दुकाने|दुकानों|दुकान|shops|shop", "shop", "shops"),
)
_AFFECTED_UNIT_PATTERN = "|".join(p for p, _, _ in _AFFECTED_UNIT_ALIASES)
_HOUSEHOLDS_RE = re.compile(
    rf"(?:^|[\s,.;:।()\-])(?P<num>\d+|{_NUM_PATTERN})\s+(?P<unit>{_AFFECTED_UNIT_PATTERN})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_PEOPLE_RANGE_RE = re.compile(
    rf"(?:(?P<approx>{_APPROX_MARKER_PAT})\s+)?(?P<min>\d+|{_NUM_PATTERN})\s*(?:to|ते|से|[-–—])\s*(?P<max>\d+|{_NUM_PATTERN})\s+(?P<unit>{_PEOPLE_ONLY_UNITS})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_PEOPLE_MORE_THAN_RE = re.compile(
    rf"(?:more\s+than|over|above|at\s+least|(?P<num_pre>\d+|{_NUM_PATTERN})\s*(?:पेक्षा\s+जास्त|से\s+ज्यादा|से\s+अधिक|\+))\s*(?:(?P<num>\d+|{_NUM_PATTERN})\s+)?(?P<unit>{_PEOPLE_ONLY_UNITS})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_PEOPLE_EXACT_RE = re.compile(
    rf"(?:(?P<approx>{_APPROX_MARKER_PAT})\s+)?(?P<num>\d+|{_NUM_PATTERN})\s+(?P<unit>{_PEOPLE_ONLY_UNITS})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_HOUSEHOLD_COUNT_RE = re.compile(
    rf"(?:^|[\s,.;:।()\-])(?P<num>\d+|{_NUM_PATTERN})\s+(?P<unit>{_HOUSEHOLD_ONLY_UNITS})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_ONLY_ME_RE = re.compile(
    r"(?:\bonly\s+(?:i|me)\b|just\s+me|फक्त\s+(?:मला|मी)|केवळ\s+(?:मला|मी)|सिर्फ\s+(?:मुझे|मैं)|केवल\s+(?:मुझे|मैं))",
    re.IGNORECASE,
)
_DONT_KNOW_RE = re.compile(
    r"(?:i\s+don'?t\s+know|not\s+sure|unknown|माहित\s+नाही|माहिती\s+नाही|पता\s+नहीं|मालूम\s+नहीं)",
    re.IGNORECASE,
)
_SCOPE_QUANTIFIER_PAT = r"complete|entire|whole|full|all(?:\s+the)?|every|total|संपूर्ण|पूर्ण|सगळी|सगळे|आखी|पूरी|पूरा|सारे|सभी|पुरे|संपुर्ण"
_WIDE_SCOPE_MAP: tuple[tuple[str, str], ...] = (
    (r"colou?a?ny|colny|कॉलनी|कॉलोनी", "colony"),
    (r"mohalla|मोहल्ला", "mohalla"),
    (r"vill?age|villages|गाव|गाँव", "village"),
    (r"ward|wards|वॉर्ड|वार्ड", "ward"),
    (r"locality|परिसर|भाग", "locality"),
    (r"area|क्षेत्र", "area"),
    (r"town|नगर|शहर|city", "town"),
    (r"taluka|तालुका", "taluka"),
    (r"district|जिल्हा|जिला", "district"),
    (r"society|सोसायटी", "society"),
    (r"sector|सेक्टर", "sector"),
    (r"market|बाजार|मार्केट", "market"),
    (r"campus|परिसर", "campus"),
    (r"basti|बस्ती", "basti"),
    (r"residents|citizens|villagers|people|लोक|नागरिक|लोग|ग्रामस्थ", "residents"),
    (r"families|households|houses|कुटुंबे|घरे|परिवार|घर", "households"),
)
_INST_SCOPE_MAP: tuple[tuple[str, str], ...] = (
    (r"school[es]?|स्कूल|शाळा", "school"),
    (r"college|महाविद्यालय|कॉलेज", "college"),
    (r"hospital|हॉस्पिटल|अस्पताल|रुग्णालय", "hospital"),
    (r"clinic|दवाखाना|क्लिनिक", "clinic"),
    (r"hostel|वसतिगृह|हॉस्टेल", "hostel"),
    (r"apartment|अपार्टमेंट", "apartment"),
    (r"building|बिल्डिंग|इमारत", "building"),
    (r"complex|कॉम्प्लेक्स", "complex"),
    (r"lane|street|road|galli|गल्ली|गली|रस्ता|सड़क", "street"),
    (r"block|ब्लॉक", "block"),
    (r"office|कार्यालय|ऑफिस", "office"),
    (r"station|स्टेशन", "station"),
    (r"temple|मंदिर", "temple"),
    (r"masjid|mosque|मस्जिद|मशीद", "mosque"),
    (r"students|विद्यार्थी|छात्र", "students"),
)
_WIDE_NOUN_PAT = "|".join(p for p, _ in _WIDE_SCOPE_MAP)
_INST_NOUN_PAT = "|".join(p for p, _ in _INST_SCOPE_MAP)
_AFFECTED_SCOPE_WIDE_RE = re.compile(
    rf"(?:^|[\s,.;:।()\-])(?P<q>{_SCOPE_QUANTIFIER_PAT})\s+(?P<n>{_WIDE_NOUN_PAT})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)
_AFFECTED_SCOPE_INST_RE = re.compile(
    rf"(?:^|[\s,.;:।()\-])(?P<q>{_SCOPE_QUANTIFIER_PAT})\s+(?P<n>{_INST_NOUN_PAT})(?:$|[\s,.;:।()\-])",
    re.IGNORECASE,
)

_TALUKA_ALIASES: dict[str, str] = {
    "nanded": "Nanded",
    "नांदेड": "Nanded",
    "ardhapur": "Ardhapur",
    "अर्धापूर": "Ardhapur",
    "mudkhed": "Mudkhed",
    "मुदखेड": "Mudkhed",
    "bhokar": "Bhokar",
    "भोकर": "Bhokar",
    "biloli": "Biloli",
    "बिलोली": "Biloli",
    "degloor": "Degloor",
    "deglur": "Degloor",
    "देगलूर": "Degloor",
    "देगलुर": "Degloor",
    "kandhar": "Kandhar",
    "कंधार": "Kandhar",
    "loha": "Loha",
    "लोहा": "Loha",
    "naigaon": "Naigaon",
    "naigaon khairgaon": "Naigaon",
    "नायगाव": "Naigaon",
    "hadgaon": "Hadgaon",
    "हदगाव": "Hadgaon",
    "kinwat": "Kinwat",
    "किनवट": "Kinwat",
    "mahur": "Mahur",
    "माहूर": "Mahur",
    "dharmabad": "Dharmabad",
    "धर्माबाद": "Dharmabad",
    "umri": "Umri",
    "उमरी": "Umri",
    "himayatnagar": "Himayatnagar",
    "हिमायतनगर": "Himayatnagar",
    "mukhed": "Mukhed",
    "मुखेड": "Mukhed",
    "मुखेड़": "Mukhed",
}

_DEV_CASE_SUFFIX_PATTERN = (
    r"(?:मध्ये|मधून|तून|तील|येथील|येथे|जवळच्या|जवळ|च्या|चा|ची|चे|ने|वर|ला|स|त|हून)?"
)
_LOCALITY_PHRASE_RE = re.compile(
    r"(?<![A-Za-z0-9_])([A-Za-z][A-Za-z0-9\-']*(?:\s+[A-Za-z0-9\-']+){0,3}\s+(?:town|nagar|colony|road|marg|lane|chowk|bazaar|market|village|gram|sector|ward|gate|society|camp|peth|wadi|pada|stop))(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
_DEV_LOCALITY_SUFFIX_GROUP = r"(?:नगर|कॉलनी|रोड|चौक|गाव|मार्ग|परिसर)"
_DEV_LOCALITY_PHRASE_RE = re.compile(
    rf"(?<![A-Za-z0-9_\u0900-\u097F])(?P<phrase>[\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){{0,2}}\s*{_DEV_LOCALITY_SUFFIX_GROUP}){_DEV_CASE_SUFFIX_PATTERN}(?![A-Za-z0-9_\u0900-\u097F])"
)
_QUALIFIER_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")

_SENSITIVE_HINT_KEYWORDS: tuple[str, ...] = (
    "harassment", "harass", "ragging", "abuse", "assault", "stalking", "molest",
    "threat", "threaten", "violence", "child", "minor", "women safety", "domestic",
    "bribe", "corruption", "live wire", "exposed wire", "electrocution", "confidential",
    "electric pole", "fallen wire", "तार तुटून", "उघडी तार", "वीज धोका", "current",
    "छळ", "छळवणूक", "धमकी", "बाल", "महिला", "उत्पीड़न", "बच्चों",
)

_ELECTRICAL_CURRENT_RE = re.compile(
    r"\b(?:electric(?:al)?\s+current|current\s+(?:shock|leak|flow|wire|pole)|(?:wire|pole|shock|transformer|वीज|तार|खांब).{0,25}\bcurrent\b)",
    re.IGNORECASE,
)


def normalize_locality_alias(name: str) -> str:
    """Normalize known Nanded locality variants (e.g. Wazirabad -> Vazirabad, सिडको -> CIDCO)."""
    clean = (name or "").strip()
    if not clean:
        return ""
    return _NANDED_LOCALITY_ALIASES.get(clean.lower(), clean)


def _slug_id(value: str) -> str:
    """Create a stable uppercase slug for composite LOC-* IDs."""
    base = _QUALIFIER_PAREN_RE.sub("", (value or "").strip())
    if not base:
        return "UNKNOWN"
    ascii_slug = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_").upper()
    if ascii_slug:
        return ascii_slug[:48]
    digest = hashlib.sha1(base.casefold().encode("utf-8")).hexdigest()[:8].upper()
    return f"U_{digest}"


def _contains_term(text_lower: str, term_lower: str) -> bool:
    """Unicode-aware boundary check avoiding Python Devanagari \\b and bare substring bugs."""
    if not text_lower or not term_lower:
        return False
    if term_lower.isascii():
        pat = rf"(?<![A-Za-z0-9_]){re.escape(term_lower)}(?![A-Za-z0-9_])"
    else:
        pat = (
            rf"(?<![A-Za-z0-9_\u0900-\u097F]){re.escape(term_lower)}"
            rf"{_DEV_CASE_SUFFIX_PATTERN}(?![A-Za-z0-9_\u0900-\u097F])"
        )
    return re.search(pat, text_lower) is not None


@lru_cache(maxsize=1)
def load_taluka_centroids() -> dict[str, dict[str, Any]]:
    """Load the 16 Nanded taluka centroids from app/core/places.json (precision='taluka')."""
    places_path = Path(__file__).with_name("places.json")
    centroids: dict[str, dict[str, Any]] = {}
    try:
        rows = json.loads(places_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return centroids
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        raw_name = str(row[0] or "").strip()
        if not raw_name:
            continue
        canonical = _TALUKA_ALIASES.get(raw_name.lower(), raw_name)
        centroids[canonical] = {
            "lat": float(row[1]),
            "lng": float(row[2]),
            "precision": "taluka",
            "source": "places.json",
            "is_exact_gps": False,
        }
    return centroids


def invalidate_gazetteer_cache() -> None:
    """Clear the TTL-cached DB gazetteer entries."""
    with _gazetteer_cache_lock:
        _gazetteer_cache.clear()


def _load_db_gazetteer(db: Session) -> dict[str, Any]:
    """Load TTL-cached gazetteer from places.json, aliases, active Departments, and GrievanceHistory."""
    bind = db.mongo_db
    cache_key = f"{getattr(bind, 'name', 'default')}:{id(getattr(bind, 'client', bind))}"
    now = time.monotonic()

    with _gazetteer_cache_lock:
        cached = _gazetteer_cache.get(cache_key)
        if cached is not None:
            expires_at, bind_ref, payload = cached
            if now < expires_at and (bind is None or bind_ref() is getattr(bind, "client", bind)):
                return payload

    centroids = load_taluka_centroids()
    taluka_map: dict[str, str] = dict(_TALUKA_ALIASES)
    for canonical in centroids:
        taluka_map.setdefault(canonical.lower(), canonical)

    depts = (
        db.query(Department.jurisdictions_json)
        .filter(Department.is_active.is_(True))
        .all()
    )
    for (jlist,) in depts:
        for item in jlist or []:
            clean = str(item or "").strip()
            if clean:
                canonical = _TALUKA_ALIASES.get(clean.lower(), clean)
                taluka_map.setdefault(clean.lower(), canonical)
                taluka_map.setdefault(canonical.lower(), canonical)

    locality_to_talukas: dict[str, set[str]] = {
        loc_key: set(parents) for loc_key, parents in _LOCALITY_PARENT_TALUKA_SEED.items()
    }
    known_localities: dict[str, str] = {}
    history_pairs = (
        db.query(
            GrievanceHistory.broad_location_taluka,
            GrievanceHistory.broad_location_locality,
        )
        .distinct()
        .all()
    )
    for raw_t, raw_l in history_pairs:
        clean_l = str(raw_l or "").strip()
        if not clean_l:
            continue
        clean_t = _TALUKA_ALIASES.get(str(raw_t or "").strip().lower(), str(raw_t or "").strip())
        canonical_l = normalize_locality_alias(clean_l)
        if not is_valid_locality_name(canonical_l, clean_t):
            continue
        loc_key = canonical_l.lower()
        known_localities.setdefault(loc_key, canonical_l)
        if clean_t and loc_key not in _LOCALITY_PARENT_TALUKA_SEED:
            locality_to_talukas.setdefault(loc_key, set()).add(clean_t)

    payload = {
        "centroids": centroids,
        "taluka_map": taluka_map,
        "known_localities": sorted(known_localities.values(), key=len, reverse=True),
        "locality_to_talukas": {k: frozenset(v) for k, v in locality_to_talukas.items()},
    }

    if bind is not None:
        with _gazetteer_cache_lock:
            if len(_gazetteer_cache) >= 32:
                expired = [k for k, (exp, _, _) in _gazetteer_cache.items() if now >= exp]
                for k in expired:
                    _gazetteer_cache.pop(k, None)
                if len(_gazetteer_cache) >= 32:
                    _gazetteer_cache.pop(next(iter(_gazetteer_cache)), None)
            _gazetteer_cache[cache_key] = (
                now + _GAZETTEER_TTL_SECONDS,
                weakref.ref(getattr(bind, "client", bind)),
                payload,
            )

    return payload


def is_valid_locality_name(name: str, taluka: str = "") -> bool:
    """Reject bare generic locality terms and stopword-only phrases."""
    clean = (name or "").strip(" ,.-")
    if not clean or len(clean) < 4:
        return False
    if taluka and clean.lower() == taluka.lower():
        return False
    if clean.lower() in _NANDED_LOCALITY_ALIASES:
        return True
    if not clean.isascii():
        dev_tokens = clean.split()
        if not dev_tokens:
            return False
        if len(dev_tokens) == 1 and dev_tokens[0] in _DEV_GENERIC_LOCALITY_WORDS:
            return False
        head = dev_tokens[:-1] if dev_tokens[-1] in _DEV_GENERIC_LOCALITY_WORDS else dev_tokens
        if not head or all(t in _DEV_GENERIC_LOCALITY_WORDS or t in _DEV_STOPWORDS for t in head):
            return False
        return True
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9\-']+", clean)]
    if not tokens:
        return False
    if len(tokens) == 1 and tokens[0] in _GENERIC_LOCALITY_WORDS:
        return False
    if all(t in _GENERIC_LOCALITY_WORDS or t in _LOCALITY_STOPWORDS for t in tokens):
        return False
    head_tokens = tokens[:-1] if tokens[-1] in _GENERIC_LOCALITY_WORDS else tokens
    if not head_tokens or all(t in _GENERIC_LOCALITY_WORDS or t in _LOCALITY_STOPWORDS for t in head_tokens):
        return False
    return True


def _parse_numeric_token(token: str) -> int | None:
    norm = (token or "").strip().lower()
    if not norm:
        return None
    if norm in _WORD_NUMBERS:
        return _WORD_NUMBERS[norm]
    if norm.isdigit():
        val = int(norm)
        return val if val > 0 else None
    return None


def _canonical_unit_label(raw_unit: str, count: int) -> str:
    unit_low = (raw_unit or "").strip().lower()
    for pat, singular, plural in _AFFECTED_UNIT_ALIASES:
        if re.fullmatch(pat, unit_low, flags=re.IGNORECASE):
            return singular if count == 1 else plural
    return "household" if count == 1 else "households"


def _canonical_quantifier_label(raw_q: str) -> str:
    q = " ".join((raw_q or "").strip().lower().split())
    if q in {"entire", "full"}:
        return "Entire"
    if q in {"whole", "आखी"}:
        return "Whole"
    if q.startswith("all") or q in {"every", "सगळी", "सगळे", "सारे", "सभी"}:
        return "All"
    return "Complete"


def _canonical_scope_noun(raw_n: str, table: tuple[tuple[str, str], ...]) -> str:
    n_low = (raw_n or "").strip().lower()
    for pat, canonical in table:
        if re.fullmatch(pat, n_low, flags=re.IGNORECASE):
            return canonical
    return n_low


def _strip_negated_segments(text: str) -> str:
    """Remove negated old values during corrections (e.g. 'three days नाही, one week')."""
    cleaned = _NEGATED_SEGMENT_RE.sub(" ", text or "")
    # Also handle English/Marathi/Hindi "actually X not Y" style where X is affirmative.
    return " ".join(cleaned.split()).strip()


def _format_duration_display(value: int | float | None, unit: str | None, is_approx: bool, fallback: str | None = None) -> str | None:
    if value is None or not unit:
        return fallback
    n = int(value) if float(value).is_integer() else value
    u = unit
    if u == "days" and n == 1:
        u = "day"
    elif u == "hours" and n == 1:
        u = "hour"
    base = f"{n} {u}"
    return f"Approximately {base}" if is_approx else base


def extract_issue_duration(
    text: str,
    *,
    reference_dt: datetime | None = None,
) -> dict[str, Any] | None:
    """Extract normalized citizen-reported issue_duration (never SLA or ticket age)."""
    raw = (text or "").translate(_DEVANAGARI_DIGITS).strip()
    if not raw:
        return None
    active = _strip_negated_segments(raw) or raw
    now_ist = (reference_dt or datetime.now(timezone.utc)).astimezone(_IST_TZ)

    # 1. Exact start date (ISO YYYY-MM-DD, DD/MM/YYYY, or "20 Dec 2026" / "Dec 20")
    for pat in (_ISO_DATE_RE, _DMY_SLASH_RE, _DMY_NAME_RE, _MDY_NAME_RE):
        m = pat.search(active)
        if not m:
            continue
        gd = m.groupdict()
        try:
            day_i = int(gd["d"])
            mon_raw = gd.get("mon")
            mon_i = _MONTH_NAMES.get(mon_raw.lower()) if mon_raw else int(gd["m"])
            if not mon_i:
                continue
            year_i = int(gd["y"]) if gd.get("y") else now_ist.year
            start_dt = datetime(year_i, mon_i, day_i, tzinfo=_IST_TZ)
            elapsed_days = (now_ist.date() - start_dt.date()).days
            if 0 <= elapsed_days <= 3650:
                if elapsed_days == 0:
                    return {
                        "original_text": m.group(0).strip(),
                        "value": None,
                        "unit": None,
                        "normalized_days": None,
                        "is_approximate": True,
                        "display": "Since today",
                        "source": "citizen_reported",
                    }
                return {
                    "original_text": m.group(0).strip(),
                    "value": elapsed_days,
                    "unit": "days",
                    "normalized_days": elapsed_days,
                    "is_approximate": False,
                    "display": _format_duration_display(elapsed_days, "days", False),
                    "source": "citizen_reported",
                }
        except ValueError:
            continue

    # 2. Half-unit Marathi/Hindi/English expressions ("दीड महिन्यापासून" -> ~45 days)
    m_hm = _HALF_MONTH_RE.search(active)
    if m_hm:
        return {
            "original_text": m_hm.group(0).strip(),
            "value": 45,
            "unit": "days",
            "normalized_days": 45,
            "is_approximate": True,
            "display": "Approximately 45 days",
            "source": "citizen_reported",
        }
    m_hy = _HALF_YEAR_RE.search(active)
    if m_hy:
        return {
            "original_text": m_hy.group(0).strip(),
            "value": 548,
            "unit": "days",
            "normalized_days": 548,
            "is_approximate": True,
            "display": "Approximately 548 days",
            "source": "citizen_reported",
        }

    # 3. Yesterday & this morning
    m_y = _YESTERDAY_RE.search(active)
    if m_y:
        return {
            "original_text": m_y.group(0).strip(),
            "value": 1,
            "unit": "days",
            "normalized_days": 1,
            "is_approximate": False,
            "display": "1 day",
            "source": "citizen_reported",
        }
    m_tm = _THIS_MORNING_RE.search(active)
    if m_tm:
        return {
            "original_text": m_tm.group(0).strip(),
            "value": None,
            "unit": None,
            "normalized_days": None,
            "is_approximate": True,
            "display": "Since this morning",
            "source": "citizen_reported",
        }

    # 4. Quantitative relative durations (hours, days, weeks, months, years)
    for pat, singular in _DURATION_RES:
        m = pat.search(active)
        if not m:
            continue
        num = _parse_numeric_token(m.group("num"))
        if not num or num <= 0:
            continue
        orig = m.group(0).strip(" ,.;:।()-")
        if singular == "hour":
            return {
                "original_text": orig,
                "value": num,
                "unit": "hours",
                "normalized_days": round(num / 24.0, 2),
                "is_approximate": False,
                "display": _format_duration_display(num, "hours", False),
                "source": "citizen_reported",
            }
        if singular == "day":
            return {
                "original_text": orig,
                "value": num,
                "unit": "days",
                "normalized_days": num,
                "is_approximate": False,
                "display": _format_duration_display(num, "days", False),
                "source": "citizen_reported",
            }
        if singular == "week":
            days = num * 7
            return {
                "original_text": orig,
                "value": days,
                "unit": "days",
                "normalized_days": days,
                "is_approximate": False,
                "display": _format_duration_display(days, "days", False),
                "source": "citizen_reported",
            }
        if singular == "month":
            days = num * 30
            return {
                "original_text": orig,
                "value": days,
                "unit": "days",
                "normalized_days": days,
                "is_approximate": True,
                "display": _format_duration_display(days, "days", True),
                "source": "citizen_reported",
            }
        if singular == "year":
            days = num * 365
            return {
                "original_text": orig,
                "value": days,
                "unit": "days",
                "normalized_days": days,
                "is_approximate": True,
                "display": _format_duration_display(days, "days", True),
                "source": "citizen_reported",
            }

    # 5. Vague statements ("खूप दिवसांपासून") MUST NOT invent precise numbers!
    if _VAGUE_DURATION_RE.search(active):
        return None
    return None


def format_affected_people(obj: dict[str, Any] | None) -> str | None:
    if not isinstance(obj, dict):
        return None
    if obj.get("display"):
        return str(obj["display"]).strip()
    count = obj.get("count")
    mn = obj.get("minimum")
    mx = obj.get("maximum")
    approx = bool(obj.get("is_approximate"))
    qual = str(obj.get("qualifier") or "").lower()
    if qual == "more_than" and isinstance(mn, int) and mn > 0:
        return f"More than {mn} people"
    if isinstance(mn, int) and isinstance(mx, int) and mn > 0 and mx >= mn:
        prefix = "Approximately " if approx else ""
        return f"{prefix}{mn}–{mx} people"
    if isinstance(count, int) and count > 0:
        noun = "person" if count == 1 else "people"
        prefix = "Approximately " if approx else ""
        return f"{prefix}{count} {noun}"
    return None


def extract_people_and_households(text: str) -> dict[str, Any]:
    """Strictly separate individual People Affected from Households/Families/Houses."""
    raw = (text or "").translate(_DEVANAGARI_DIGITS).strip()
    if not raw or _DONT_KNOW_RE.search(raw):
        return {
            "affected_people": None,
            "affected_households": None,
            "affected_households_unit": None,
            "affected_scope": None,
            "affected_scope_tier": None,
        }
    active = _strip_negated_segments(raw) or raw

    affected_people: dict[str, Any] | None = None
    affected_households: int | None = None
    affected_households_unit: str | None = None
    affected_scope: str | None = None
    affected_scope_tier: str | None = None

    # A. Individuals — range ("around 20 to 30 people" / "around 50 to 70 people")
    m_rng = _PEOPLE_RANGE_RE.search(active)
    if m_rng:
        mn = _parse_numeric_token(m_rng.group("min"))
        mx = _parse_numeric_token(m_rng.group("max"))
        if mn and mx and mn > 0 and mx >= mn:
            approx = bool(m_rng.group("approx")) or bool(re.search(_APPROX_MARKER_PAT, active, re.IGNORECASE))
            affected_people = {
                "count": None,
                "minimum": mn,
                "maximum": mx,
                "is_approximate": approx or True,
                "qualifier": "range",
                "original_text": m_rng.group(0).strip(),
                "source": "citizen_reported",
            }
            affected_people["display"] = format_affected_people(affected_people)

    # B. Individuals — "More than 100 people"
    if affected_people is None:
        m_gt = _PEOPLE_MORE_THAN_RE.search(active)
        if m_gt:
            num_tok = m_gt.group("num") or m_gt.group("num_pre")
            mn = _parse_numeric_token(num_tok) if num_tok else None
            if mn and mn > 0:
                affected_people = {
                    "count": None,
                    "minimum": mn,
                    "maximum": None,
                    "is_approximate": True,
                    "qualifier": "more_than",
                    "original_text": m_gt.group(0).strip(),
                    "source": "citizen_reported",
                }
                affected_people["display"] = format_affected_people(affected_people)

    # C. Individuals — exact or approximate ("30 people", "जवळपास 50 लोकांना", "150 students", "15 patients")
    if affected_people is None:
        m_pe = _PEOPLE_EXACT_RE.search(active)
        if m_pe:
            num = _parse_numeric_token(m_pe.group("num"))
            if num and num > 0:
                pre_window = active[max(0, m_pe.start() - 25):m_pe.start()]
                approx = bool(m_pe.group("approx")) or bool(re.search(_APPROX_MARKER_PAT, pre_window, re.IGNORECASE))
                affected_people = {
                    "count": num,
                    "minimum": None,
                    "maximum": None,
                    "is_approximate": approx,
                    "qualifier": None,
                    "original_text": m_pe.group(0).strip(),
                    "source": "citizen_reported",
                }
                affected_people["display"] = format_affected_people(affected_people)

    # D. Self-only ("Only I am affected")
    if affected_people is None and _ONLY_ME_RE.search(active):
        m_me = _ONLY_ME_RE.search(active)
        affected_people = {
            "count": 1,
            "minimum": None,
            "maximum": None,
            "is_approximate": False,
            "qualifier": None,
            "original_text": m_me.group(0).strip() if m_me else "Only I am affected",
            "source": "citizen_reported",
        }
        affected_people["display"] = "1 person"

    # E. Households / families / houses (STRICTLY SEPARATE — never converted to people!)
    m_hh = _HOUSEHOLD_COUNT_RE.search(active)
    if m_hh:
        num = _parse_numeric_token(m_hh.group("num"))
        if num and num > 0:
            affected_households = num
            affected_households_unit = _canonical_unit_label(m_hh.group("unit"), num)
            affected_scope = f"{num} {affected_households_unit}"

    # F. Collective/institutional text scope ("Complete colony", "Complete school", "Entire village")
    if affected_people is None and affected_scope is None:
        m_wide = _AFFECTED_SCOPE_WIDE_RE.search(active)
        if m_wide:
            q_lbl = _canonical_quantifier_label(m_wide.group("q"))
            n_lbl = _canonical_scope_noun(m_wide.group("n"), _WIDE_SCOPE_MAP)
            affected_scope = f"{q_lbl} {n_lbl}"
            affected_scope_tier = "wide"
        else:
            m_inst = _AFFECTED_SCOPE_INST_RE.search(active)
            if m_inst:
                q_lbl = _canonical_quantifier_label(m_inst.group("q"))
                n_lbl = _canonical_scope_noun(m_inst.group("n"), _INST_SCOPE_MAP)
                affected_scope = f"{q_lbl} {n_lbl}"
                affected_scope_tier = "institutional"

    return {
        "affected_people": affected_people,
        "affected_households": affected_households,
        "affected_households_unit": affected_households_unit,
        "affected_scope": affected_scope,
        "affected_scope_tier": affected_scope_tier,
    }


def parse_affected_input(value: int | str | None) -> dict[str, Any]:
    """Parse manual Affected input (number OR descriptive text) without conflating households and people."""
    if value is None or isinstance(value, bool):
        return {
            "affected_people": None,
            "affected_households": None,
            "affected_households_unit": None,
            "affected_scope": None,
            "affected_scope_tier": None,
        }
    if isinstance(value, int):
        if value <= 0:
            return {
                "affected_people": None,
                "affected_households": None,
                "affected_households_unit": None,
                "affected_scope": None,
                "affected_scope_tier": None,
            }
        # Bare integer passed via legacy household API remains household count unless unit specified.
        label = f"{value} {'household' if value == 1 else 'households'}"
        return {
            "affected_people": None,
            "affected_households": value,
            "affected_households_unit": "household" if value == 1 else "households",
            "affected_scope": label,
            "affected_scope_tier": None,
        }
    raw = str(value).translate(_DEVANAGARI_DIGITS).strip()
    if not raw or _DONT_KNOW_RE.search(raw):
        return {
            "affected_people": None,
            "affected_households": None,
            "affected_households_unit": None,
            "affected_scope": None,
            "affected_scope_tier": None,
        }
    if raw.isdigit():
        num = int(raw)
        if num > 0:
            return {
                "affected_people": None,
                "affected_households": num,
                "affected_households_unit": "household" if num == 1 else "households",
                "affected_scope": f"{num} {'household' if num == 1 else 'households'}",
                "affected_scope_tier": None,
            }
        return {
            "affected_people": None,
            "affected_households": None,
            "affected_households_unit": None,
            "affected_scope": None,
            "affected_scope_tier": None,
        }
    parsed = extract_people_and_households(raw)
    if parsed.get("affected_people") or parsed.get("affected_households") is not None or parsed.get("affected_scope"):
        return parsed
    clean_scope = " ".join(raw.split()).strip(" .,;:।")[:120]
    if not clean_scope:
        return parsed
    return {
        "affected_people": None,
        "affected_households": None,
        "affected_households_unit": None,
        "affected_scope": clean_scope,
        "affected_scope_tier": "custom",
    }


def extract_duration_and_households(text: str) -> dict[str, Any]:
    """Backward-compatible extractor returning issue_duration, affected_people, and affected_households."""
    raw = (text or "").translate(_DEVANAGARI_DIGITS).strip()
    if not raw:
        return {
            "duration_text": None,
            "issue_duration": None,
            "affected_people": None,
            "affected_households": None,
            "affected_households_unit": None,
            "affected_scope": None,
            "affected_scope_tier": None,
        }
    dur = extract_issue_duration(raw)
    aff = extract_people_and_households(raw)
    return {
        "duration_text": dur.get("display") if dur else None,
        "issue_duration": dur,
        **aff,
    }


def detect_language(text: str, hint: str | None = None) -> str:
    """Detect mr / hi / en reliably for Marathi, Hindi, Hinglish, and English inputs."""
    from app.core.multilingual import detect_spoken_language

    return detect_spoken_language(text, hint=hint)


def strip_prompt_injections(text: str) -> tuple[str, bool]:
    """Neutralize prompt-injection directives inside citizen text without touching genuine complaint text."""
    cleaned = text or ""
    flagged = False
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            flagged = True
            cleaned = pat.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or text, flagged


def normalize_to_english(text: str, *, source_lang: str = "auto", db: Session | None = None) -> str:
    """Translate MR/HI/mixed text dynamically to English via GoogleTranslator + cache."""
    if not text or not text.strip():
        return ""
    raw = text.strip()
    if source_lang == "en" and not _DEVANAGARI_RE.search(raw):
        return raw

    translated, _provider = translate_text(raw, source=source_lang, target="en", db=db)
    return (translated or raw).strip()


def _strip_dev_leading_stopwords(phrase: str) -> str:
    tokens = (phrase or "").strip().split()
    while tokens and tokens[0] in _DEV_STOPWORDS:
        tokens.pop(0)
    return " ".join(tokens).strip()


def resolve_structured_location(db: Session, text: str) -> dict[str, Any]:
    """Resolve structured location with composite LOC-* IDs, parent inference, and conflict detection.

    Taluka centroids from app/core/places.json are tagged precision='taluka' and
    is_exact_gps=False; exact GPS coordinates are never fabricated.
    """
    empty: dict[str, Any] = {
        "location": "",
        "taluka": "",
        "taluka_id": "",
        "locality": "",
        "locality_id": "",
        "location_id": "UNKNOWN",
        "location_source": "none",
        "location_precision": "unknown",
        "coordinates": None,
        "parent_conflict": False,
        "needs_clarification": False,
        "candidates": [],
    }
    raw = (text or "").strip()
    if not raw:
        return empty

    lower = raw.lower()
    gazetteer = _load_db_gazetteer(db)
    taluka_map: dict[str, str] = gazetteer["taluka_map"]
    centroids: dict[str, dict[str, Any]] = gazetteer["centroids"]
    known_localities: list[str] = gazetteer["known_localities"]
    locality_to_talukas: dict[str, frozenset[str]] = gazetteer["locality_to_talukas"]

    # 1. Extract stated taluka(s) using Unicode-aware boundaries.
    stated_talukas: list[str] = []
    for token_lower, canonical in sorted(taluka_map.items(), key=lambda kv: len(kv[0]), reverse=True):
        if canonical in stated_talukas:
            continue
        if _contains_term(lower, token_lower):
            stated_talukas.append(canonical)
    stated_taluka = stated_talukas[0] if stated_talukas else ""

    # 2. Match canonical locality aliases first, then TTL-cached GrievanceHistory, then guarded EN/DEV phrases.
    matched_locs: list[str] = []
    for alias, canonical in sorted(_NANDED_LOCALITY_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if _contains_term(lower, alias.lower()):
            matched_locs.append(canonical)
            break

    if not matched_locs:
        for cand in known_localities:
            if len(cand) < 4:
                continue
            if _contains_term(lower, cand.lower()):
                canonical = normalize_locality_alias(cand)
                if is_valid_locality_name(canonical, stated_taluka):
                    matched_locs.append(canonical)
                    break

    if not matched_locs:
        for m in _DEV_LOCALITY_PHRASE_RE.finditer(raw):
            phrase = _strip_dev_leading_stopwords(m.group("phrase"))
            phrase = normalize_locality_alias(phrase)
            if is_valid_locality_name(phrase, stated_taluka) and phrase not in matched_locs:
                matched_locs.append(phrase)
                break

    if not matched_locs:
        for m in _LOCALITY_PHRASE_RE.finditer(raw):
            candidate_phrase = re.split(
                r"\b(?:near|at|in|on|from|around|beside|opposite|behind|along|for|of|to|by)\s+",
                m.group(1).strip(),
                flags=re.IGNORECASE,
            )[-1].strip()
            phrase = re.sub(
                r"^(?:(?:the|a|an|our|my|this|that|raha|rahi|rahe|hai|hain|me|mein|se|ke|ki|ka)\s+)+",
                "",
                candidate_phrase,
                flags=re.IGNORECASE,
            ).strip()
            phrase = normalize_locality_alias(phrase)
            if is_valid_locality_name(phrase, stated_taluka) and phrase not in matched_locs:
                matched_locs.append(phrase)

    base_locality = matched_locs[0] if matched_locs else ""
    qualifiers = [m.group(0).strip() for m in _GATE_WARD_RE.finditer(raw)]
    if base_locality:
        locality = base_locality
        if qualifiers:
            extra_quals = [q for q in qualifiers if q.lower() not in locality.lower()]
            if extra_quals:
                locality = f"{locality} ({', '.join(dict.fromkeys(extra_quals))})"
    elif qualifiers:
        locality = ", ".join(dict.fromkeys(qualifiers))
        base_locality = locality
    else:
        locality = ""

    # 3. Parent taluka inference and conflict detection.
    known_parents = locality_to_talukas.get(base_locality.lower(), frozenset()) if base_locality else frozenset()
    parent_conflict = False
    needs_clarification = False
    candidates: list[dict[str, str]] = []
    taluka = stated_taluka
    location_source = "none"

    if base_locality and known_parents:
        if stated_taluka and stated_taluka not in known_parents:
            parent_conflict = True
            needs_clarification = True
            taluka = ""
            location_source = "conflict"
            loc_slug = _slug_id(base_locality)
            for p_taluka in sorted(known_parents):
                candidates.append({
                    "taluka": p_taluka,
                    "locality": base_locality,
                    "location_id": f"LOC-{_slug_id(p_taluka)}-{loc_slug}",
                    "reason": "known_parent",
                })
            candidates.append({
                "taluka": stated_taluka,
                "locality": "",
                "location_id": f"JURISDICTION-{_slug_id(stated_taluka)}",
                "reason": "stated_taluka",
            })
        elif not stated_taluka:
            if len(known_parents) == 1:
                taluka = next(iter(known_parents))
                location_source = "gazetteer_locality_inferred_taluka"
            else:
                needs_clarification = True
                location_source = "gazetteer_locality"
                loc_slug = _slug_id(base_locality)
                candidates = [
                    {
                        "taluka": p_taluka,
                        "locality": base_locality,
                        "location_id": f"LOC-{_slug_id(p_taluka)}-{loc_slug}",
                        "reason": "ambiguous_parent",
                    }
                    for p_taluka in sorted(known_parents)
                ]
        else:
            location_source = "gazetteer_taluka_and_locality"
    elif stated_taluka and locality:
        location_source = "gazetteer_taluka_and_locality"
    elif stated_taluka:
        location_source = "gazetteer_taluka"
    elif locality:
        location_source = "gazetteer_locality"

    # 4. Composite identifiers and non-fabricated taluka-centroid coordinates.
    taluka_id = f"JURISDICTION-{_slug_id(taluka)}" if (taluka and not parent_conflict) else ""
    locality_id = f"LOCALITY-{_slug_id(base_locality)}" if base_locality else ""
    if parent_conflict:
        location_id = "UNKNOWN"
        location_precision = "conflict"
        coordinates = None
        combined = f"{locality}, {stated_taluka}" if (locality and stated_taluka) else (locality or stated_taluka)
    elif taluka and locality:
        location_id = f"LOC-{_slug_id(taluka)}-{_slug_id(base_locality)}"
        location_precision = "locality"
        centroid = centroids.get(taluka)
        coordinates = dict(centroid) if centroid else None
        combined = locality if taluka.lower() in locality.lower() else f"{locality}, {taluka}"
    elif locality:
        location_id = f"LOC-UNKNOWN-{_slug_id(base_locality)}"
        location_precision = "locality"
        coordinates = None
        combined = locality
    elif taluka:
        location_id = taluka_id
        location_precision = "taluka"
        centroid = centroids.get(taluka)
        coordinates = dict(centroid) if centroid else None
        combined = taluka
    else:
        location_id = "UNKNOWN"
        location_precision = "unknown"
        coordinates = None
        combined = ""

    return {
        "location": combined,
        "taluka": taluka,
        "taluka_id": taluka_id,
        "locality": locality,
        "locality_id": locality_id,
        "location_id": location_id,
        "location_source": location_source,
        "location_precision": location_precision,
        "coordinates": coordinates,
        "parent_conflict": parent_conflict,
        "needs_clarification": needs_clarification,
        "candidates": candidates,
    }


def extract_taluka_and_locality(
    db: Session, text: str
) -> tuple[str, str, str, str, float | None, float | None]:
    """Extract grounded (combined_location, taluka, locality, location_id, lat, lng) from citizen text.

    Never emits taluka centroids as exact GPS coordinates (lat/lng remain None).
    """
    resolved = resolve_structured_location(db, text)
    return (
        resolved["location"],
        resolved["taluka"],
        resolved["locality"],
        resolved["location_id"],
        None,
        None,
    )


def extract_location(db: Session, text: str) -> tuple[str, str, float | None, float | None]:
    """Extract a stated locality/taluka/ward. Never manufacture coordinates."""
    combined, _, _, loc_id, lat, lng = extract_taluka_and_locality(db, text)
    return combined, loc_id, lat, lng


_CRITICAL_URGENCY_RE = re.compile(
    r"(?:\b(?:critical|emergency|life[\s-]?threatening|exposed\s+wire|live\s+wire|electric\s+shock|"
    r"fallen\s+wire|broken\s+pole|short\s+circuit|flood(?:ed|ing)?|collapsed|unconscious|fire|"
    r"assault|harassment|threat(?:en(?:ed|ing)?)?|child\s+(?:abuse|safety|harassment|exploitation|labour|labor)|"
    r"minor\s+(?:abuse|harassment|safety|exploitation))\b"
    r"|\bwire\b.{0,24}\b(?:fallen|broken|down|hanging)\b"
    r"|(?:तार|\bwire\b)\s*तुटून|उघडी\s*तार|वीज\s*धोका|शॉर्ट\s*सर्किट|करंट|अत्यंत\s*गंभीर|धोका|आग)",
    re.IGNORECASE,
)
_HIGH_URGENCY_RE = re.compile(
    r"(?:\b(?:urgent(?:ly)?|immediately|slipping|accident|heavy\s+leak|contaminated|"
    r"days\s+without\s+water|no\s+water\s+supply|bleeding|ill|illness|sick|fever|high\s+priority)\b"
    r"|\b(?:priority|urgency)\s*(?:is|:|=)\s*high\b"
    r"|तातडी|गढूळ|दुचाकी|तुरंत|अत्यावश्यक)",
    re.IGNORECASE,
)
_LOW_URGENCY_RE = re.compile(
    r"(?:\b(?:low\s+priority|minor\s+delay|routine|trim|paint|cosmetic)\b"
    r"|\b(?:priority|urgency)\s*(?:is|:|=)\s*low\b|कमी\s*तातडी)",
    re.IGNORECASE,
)
_NEGATED_HAZARD_RE = re.compile(
    r"(?:\b(?:no|without|not|neither|nor|zero)\s+(?:any\s+)?"
    r"(?:fire|electric\s+shock|live\s+wire|exposed\s+wire|short\s+circuit|emergency|flood(?:ing)?|"
    r"injury|injuries|assault|harassment|threat|bleeding|accident|danger|urgent|critical)\b"
    r"(?:\s+(?:or|and|nor)\s+(?:fire|electric\s+shock|live\s+wire|exposed\s+wire|short\s+circuit|emergency|injury|accident|danger|threat))*"
    r"|(?:आग|धोका|शॉक|करंट|अपघात|इजा|खतरा)\s*(?:नाही|नहीं|नको))",
    re.IGNORECASE,
)


def extract_urgency(text_en: str, text_orig: str) -> str:
    """Determine LOW / MEDIUM / HIGH / CRITICAL urgency with word boundaries and negation guards."""
    combined = f"{text_en} {text_orig}".lower()
    # Strip negated hazard phrases first so "no fire or electric shock" never escalates to CRITICAL.
    active = _NEGATED_HAZARD_RE.sub(" ", combined)
    if _CRITICAL_URGENCY_RE.search(active):
        return "CRITICAL"
    if _HIGH_URGENCY_RE.search(active):
        return "HIGH"
    if _LOW_URGENCY_RE.search(active):
        return "LOW"
    return "MEDIUM"


def compute_sentiment(text_en: str, text_orig: str, urgency: str = "") -> dict[str, Any]:
    """Compute decoupled citizen sentiment strictly from original citizen wording.

    Never couples issue urgency/priority to emotional attitude, and never treats
    factual civic nouns (e.g., "leak", "pothole", "live wire") as anger/distress.
    Returns {label, score, emotional_context, indicators, explanation, score_meaning,
    independent_of_priority, verified: False}.
    """
    del urgency  # Priority/urgency must never dictate citizen sentiment.
    raw = (text_orig or "").strip()
    en = (text_en or "").strip()
    primary = raw if raw else en
    combined = f"{raw} {en}".strip().lower()

    def _pack(
        label: str,
        score: float,
        emotional_context: str,
        indicators: list[str],
        explanation: str,
    ) -> dict[str, Any]:
        return {
            "label": label,
            "score": round(max(0.0, min(1.0, float(score))), 2),
            "emotional_context": emotional_context,
            "indicators": indicators,
            "explanation": explanation,
            "score_meaning": "confidence_estimate",
            "independent_of_priority": True,
            "verified": False,
        }

    # Incoherent, placeholder, or hesitant incomplete voice fragments -> UNKNOWN.
    meaningful_tokens = re.findall(r"[\w\u0900-\u097F]+", primary.lower())
    vague_filler = bool(
        re.search(
            r"(?:ते\s*\.\.\.|म्हणजे\s*\.\.\.|काहीतरी\s+problem|something\s+problem|unclear|inaudible|\.{3,}.*\.{3,})",
            combined,
        )
    )
    if not primary or len(meaningful_tokens) < 3 or (
        vague_filler and len(meaningful_tokens) <= 10
    ):
        return _pack(
            "UNKNOWN",
            0.0,
            "Insufficient information",
            [],
            "Input is too short, incomplete, or ambiguous to estimate citizen sentiment reliably.",
        )

    pos_cues = (
        "thank", "thanks", "resolved", "fixed", "satisfied", "appreciate",
        "good job", "great work", "धन्यवाद", "आभार", "resolve झाली", "दुरुस्त झाल",
        "चांगलं", "अच्छा हुआ", "बढ़िया", "ठीक हो गया", "समाधान हो गया",
    )
    strong_neg_cues = (
        "five times", "multiple times", "again and again", "many times",
        "nobody is taking action", "no one is taking action", "nobody cares",
        "pathetic", "useless", "worst", "disgusting", "fed up", "furious", "angry",
        "पांच बार", "पाच वेळा", "दहा वेळा", "वारंवार", "कोणीच", "कोई action नहीं",
        "कोई कार्रवाई नहीं", "हद हो गई", "संताप", "गुस्सा", "परेशान हो गया",
    )
    fear_cues = (
        "afraid", "scared", "fear", "threat", "threatening", "harass", "stalking",
        "भीती वाटते", "भीती", "धमकी", "डर", "परेशान करता", "सुरक्षित नाही",
    )
    neg_cues = (
        "nobody has repaired", "still not", "not repaired", "no action", "still waiting",
        "repeated complaint", "delayed", "ignored", "अजून कोणी", "कोणीही", "नाही आले",
        "आलेले नाही", "नहीं आया", "नहीं उठा", "नहीं सुनी", "अजून आहे", "बाकी आहे",
        "remains", "not resolved", "not fixed", "unsatisfied", "dissatisfied",
    )
    contrast_cues = ("but", "however", "पण", "परंतु", "लेकिन", "मगर", "अजून")

    has_pos = any(c in combined for c in pos_cues)
    has_strong_neg = any(c in combined for c in strong_neg_cues) or "!!" in primary
    has_fear = any(c in combined for c in fear_cues)
    has_neg = any(c in combined for c in neg_cues)
    has_contrast = any(c in combined for c in contrast_cues)

    if has_pos and (has_neg or has_strong_neg or has_contrast):
        return _pack(
            "MIXED",
            0.65,
            "Partial satisfaction",
            ["satisfaction", "dissatisfaction"],
            "Citizen expresses both satisfaction with part of the service and ongoing dissatisfaction.",
        )
    if has_pos and not has_fear:
        return _pack(
            "POSITIVE",
            0.78,
            "Citizen satisfaction",
            ["satisfaction"],
            "Citizen expresses appreciation or satisfaction with the resolution or service.",
        )
    if has_strong_neg:
        return _pack(
            "STRONGLY_NEGATIVE",
            0.88,
            "Frustration or anger",
            ["frustration", "anger"],
            "Citizen expresses strong frustration, anger, or repeated unresolved complaints.",
        )
    if has_fear:
        return _pack(
            "NEGATIVE",
            0.76,
            "Fear or distress",
            ["fear", "distress"],
            "Citizen expresses fear, threat, or emotional distress in the original message.",
        )
    if has_neg:
        return _pack(
            "NEGATIVE",
            0.70,
            "Dissatisfaction",
            ["dissatisfaction"],
            "Citizen expresses dissatisfaction about delay or lack of action.",
        )
    return _pack(
        "NEUTRAL",
        0.72,
        "Factual complaint",
        [],
        "Citizen reports the civic issue factually without explicit anger, distress, or praise.",
    )


def match_category_master(
    db: Session,
    text_en: str,
    text_orig: str,
    *,
    requested_category: str | None = None,
    requested_subcategory: str | None = None,
) -> tuple[CategoryMaster | None, float, str]:
    """Match complaint text against CategoryMaster rows in DB cleanly and deterministically."""
    rows = db.query(CategoryMaster).order_by(CategoryMaster.category_id.asc()).all()
    if not rows:
        return None, 0.0, "Category Master table is empty."

    # 1. Exact requested match if provided
    if requested_category and requested_subcategory:
        for r in rows:
            if (
                r.category.strip().lower() == requested_category.strip().lower()
                and r.subcategory.strip().lower() == requested_subcategory.strip().lower()
            ):
                return r, 0.94, f"Matched exact Category Master entry {r.category_id}."

    combined = f"{text_en} {text_orig}".lower()
    bridged = combined

    best_row: CategoryMaster | None = None
    best_score = 0.0
    matched_terms: list[str] = []

    for r in rows:
        score = 0.0
        hits: list[str] = []
        kws = _CATEGORY_KEYWORDS.get(r.category_id, ())
        for kw in kws:
            if kw in bridged:
                weight = 0.35 if " " in kw else 0.25
                score += weight
                hits.append(kw)

        # Dynamic token overlap with category & subcategory labels (handles Admin-added categories like C031!)
        label_tokens = [
            tok for tok in re.findall(r"[a-z0-9]+", f"{r.category} {r.subcategory}".lower()) if len(tok) >= 3
        ]
        for tok in label_tokens:
            if tok in bridged:
                score += 0.22
                hits.append(tok)

        if score > best_score:
            best_score = score
            best_row = r
            matched_terms = hits

    if best_row is None or best_score < 0.20:
        return None, 0.42, "No strong Category Master keyword match; flagged for human review (R-07)."

    confidence = min(0.95, round(0.62 + best_score * 0.35, 3))
    reason = f"Matched {best_row.category_id} ({best_row.category} > {best_row.subcategory}) via keywords: {', '.join(matched_terms[:4])}."
    return best_row, confidence, reason


def compute_missing_details(
    location: str,
    description_en: str,
    *,
    taluka: str = "",
    locality: str = "",
    has_photos: bool = False,
    photo_declined: bool = False,
) -> list[str]:
    """Determine missing details list (location is critical if missing; photo is optional)."""
    missing: list[str] = []
    has_loc = bool((location or "").strip() or (taluka or "").strip() or (locality or "").strip())
    if not has_loc:
        missing.append("location")
    if len((description_en or "").strip()) < 15:
        missing.append("more_description")
    if has_loc and not (taluka or "").strip() and not (locality or "").strip():
        pass
    elif has_loc and not _GATE_WARD_RE.search(location or "") and not (locality or "").strip():
        missing.append("landmark_or_ward")
    if not has_photos and not photo_declined:
        missing.append("photo_optional")
    return missing


def detect_possibly_sensitive(text_en: str, text_orig: str, master_row: CategoryMaster | None) -> bool:
    """Hint whether complaint text suggests sensitivity (Agent 2 still holds authority)."""
    if master_row and (master_row.sensitive or master_row.identity_hiding):
        return True
    combined = f"{text_en} {text_orig}".lower()
    for kw in _SENSITIVE_HINT_KEYWORDS:
        if kw == "current":
            if _ELECTRICAL_CURRENT_RE.search(combined):
                return True
        elif kw in combined:
            return True
    return False


def sanitize_free_text(text: str) -> str:
    """Scrub phones/emails/IDs from text shown to non-privileged callers."""
    scrubbed, _ = redact_text(text or "")
    return scrubbed
