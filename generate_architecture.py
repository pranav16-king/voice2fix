import html
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
import re

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DRAWIO = os.path.join(SCRIPT_DIR, "final-architecture.drawio")
OUT_PNG = os.path.join(SCRIPT_DIR, "final-architecture.png")

FONT_FAMILY = "Times New Roman"
CANVAS_W = 4160
CANVAS_H = 1980

# Colors - Professional Enterprise Palette with WCAG AAA Contrast (Pure black text)
DARK_SLATE = "#0F172A"
DARK_BLUE = "#1E40AF"
DARK_VIOLET = "#4C1D95"
DARK_AMBER = "#92400E"
DARK_ROSE = "#9F1239"
DARK_TEAL = "#115E59"
DARK_GREEN = "#166534"
INK = "#000000"

EDGE_COLORS = {
    "default": DARK_SLATE,
    "web": "#1D4ED8",
    "pred": "#5B21B6",
    "human": "#9F1239",
    "teal": "#0F766E",
    "green": "#166534",
}

PALETTE = {
    "client":   ("#94C4FC", DARK_BLUE,   INK),  # Rich sky blue
    "agent":    ("#C4B5FD", DARK_VIOLET, INK),  # Rich violet
    "decision": ("#FDE047", DARK_AMBER,  INK),  # Rich amber gold
    "human":    ("#FDA4AF", DARK_ROSE,   INK),  # Rich coral rose
    "data":     ("#86EFAC", DARK_TEAL,   INK),  # Rich teal
    "ext":      ("#86EFAC", DARK_GREEN,  INK),  # Rich emerald green
    "term":     ("#CBD5E1", DARK_SLATE,  INK),  # Slate
    "neutral":  ("#FFFFFF", DARK_SLATE,  INK),  # Crisp white card for high contrast
    "danger":   ("#FCA5A5", DARK_ROSE,   INK),  # Red alert / cancel
    "success":  ("#86EFAC", DARK_GREEN,  INK),  # Green success
}

# Top Brackets + Category Group Containers (All in elegant light-theme)
# Top layer ends at y = 280. Lower categories start at y = 360, end at y = 1900.
# All nodes fit 100% inside their respective category swimlanes.
CONTAINERS = {
    # Top Row Layer Containers
    "APPL": {
        "label": "APPLICATION LAYER",
        "x": 320, "y": 35, "w": 1380, "h": 245,
        "header_fill": "#94C4FC", "body_fill": "#F0F6FE", "stroke": DARK_BLUE, "font": INK, "start": 44,
    },
    "BEL": {
        "label": "BACKEND AND OBSERVABILITY",
        "x": 1730, "y": 35, "w": 820, "h": 245,
        "header_fill": "#BFCAD9", "body_fill": "#F1F5F9", "stroke": DARK_SLATE, "font": INK, "start": 44,
    },
    "DATA": {
        "label": "SHARED DATA SERVICES",
        "x": 2580, "y": 35, "w": 1460, "h": 245,
        "header_fill": "#7FD6CA", "body_fill": "#EBF9F7", "stroke": DARK_TEAL, "font": INK, "start": 44,
    },

    # Lower Operational Category Groups (Light Theme Backgrounds)
    "CAT_INTAKE": {
        "label": "CITIZEN INTAKE & TICKET LIFECYCLE",
        "x": 25, "y": 360, "w": 820, "h": 1540,
        "header_fill": "#BAE6FD", "body_fill": "#F6FAFE", "stroke": "#0284C7", "font": INK, "start": 40,
    },
    "CAT_AI": {
        "label": "AI INTELLIGENCE & INCIDENT DETECTION",
        "x": 865, "y": 360, "w": 930, "h": 1540,
        "header_fill": "#DDD6FE", "body_fill": "#FAF8FE", "stroke": "#7C3AED", "font": INK, "start": 40,
    },
    "CAT_GOV": {
        "label": "HUMAN REVIEW & POLICY ENGINE",
        "x": 1815, "y": 360, "w": 530, "h": 1540,
        "header_fill": "#FECDD3", "body_fill": "#FFF5F7", "stroke": "#E11D48", "font": INK, "start": 40,
    },
    "CAT_ACTION": {
        "label": "DECISION & ACTION ORCHESTRATION",
        "x": 2365, "y": 360, "w": 920, "h": 1540,
        "header_fill": "#FED7AA", "body_fill": "#FFF9F2", "stroke": "#EA580C", "font": INK, "start": 40,
    },
    "CAT_EXEC": {
        "label": "EXTERNAL EXECUTION & RESOLUTION",
        "x": 3305, "y": 360, "w": 750, "h": 1540,
        "header_fill": "#BBF7D0", "body_fill": "#F2FDF6", "stroke": "#16A34A", "font": INK, "start": 40,
    },
}

# NODES: (nid, label, x, y, w, h, kind, cls, parent)
# All nodes arranged neatly inside their category containers.
NODES = [
    # Top Row: Citizen Start Pill + Container Children
    ("CIT", "<b><font size=\"26\">Citizen</font></b><br/><font size=\"20\">Voice / Text Input</font>",
     40, 90, 260, 145, "pill", "client", None),
    ("MOB", "<b><font size=\"26\">Citizen Mobile App</font></b><br/><font size=\"20\">Report · Track · Multi-Lingual</font>",
     350, 95, 500, 160, "round", "client", "APPL"),
    ("WEB", "<b><font size=\"26\">Command Center Web</font></b><br/><font size=\"20\">Review · Approve · Triage Dashboard</font>",
     880, 95, 790, 160, "round", "client", "APPL"),
    ("GWY", "<b><font size=\"24\">FastAPI</font></b><br/><b><font size=\"24\">Gateway</font></b>",
     1760, 95, 245, 160, "round", "term", "BEL"),
    ("AUTH", "<b><font size=\"24\">Auth and</font></b><br/><b><font size=\"24\">RBAC</font></b>",
     2025, 95, 245, 160, "round", "term", "BEL"),
    ("LF", "<b><font size=\"24\">Langfuse</font></b><br/><b><font size=\"24\">Traces</font></b>",
     2290, 95, 240, 160, "round", "term", "BEL"),
    ("PG", "<b><font size=\"25\">PostgreSQL</font></b><br/><font size=\"19\">Relational State & Master Store</font>",
     2610, 85, 450, 180, "cyl", "data", "DATA"),
    ("EVI", "<b><font size=\"25\">Evidence Storage</font></b><br/><font size=\"19\">Encrypted Media & Attachments</font>",
     3085, 85, 450, 180, "cyl", "data", "DATA"),
    ("AUD", "<b><font size=\"25\">Audit Logs</font></b><br/><font size=\"19\">Immutable Tamper-Evident Ledger</font>",
     3560, 85, 450, 180, "cyl", "data", "DATA"),

    # Column 1: Citizen Intake & Ticket Lifecycle (CAT_INTAKE)
    ("A1", "<b><font size=\"26\">AGENT 1 · INTAKE</font></b><br/><font size=\"20\">Conversation & Draft Extraction</font>",
     360, 410, 440, 155, "round", "agent", None),
    ("DRAFT", "<b><font size=\"25\">Structured Grievance Draft</font></b><br/><font size=\"20\">Category & Location Extraction</font>",
     360, 635, 440, 160, "round", "neutral", None),
    ("CD", "<b><font size=\"24\">Citizen</font></b><br/><b><font size=\"24\">decision</font></b>",
     410, 865, 340, 195, "diamond", "decision", None),
    ("CAN", "<b><font size=\"24\">Draft</font></b><br/><b><font size=\"24\">cancelled</font></b>",
     35, 887.5, 220, 150, "pill", "danger", None),
    ("TKT", "<b><font size=\"25\">Create individual ticket</font></b><br/><font size=\"20\">Unique Reference & SLA Clock</font>",
     360, 1145, 440, 160, "round", "client", None),
    ("TL", "<b><font size=\"24\">Individual ticket</font></b><br/><b><font size=\"24\">timeline</font></b><br/><font size=\"19\">Milestone Tracking</font>",
     35, 1150, 290, 150, "round", "neutral", None),
    ("LINK", "<b><font size=\"24\">Link to incident</font></b><br/><font size=\"20\">keep separate tickets</font>",
     130, 1665, 460, 165, "round", "success", None),

    # Column 2: Predictive, RAG & Duplicate Detection (CAT_AI)
    ("RAL", "<b><font size=\"25\">Risk alerts / escalation</font></b><br/><font size=\"20\">Proactive Bottleneck Warning</font>",
     900, 410, 480, 155, "round", "human", None),
    ("OD", "<b><font size=\"24\">Officer</font></b><br/><b><font size=\"24\">decision</font></b>",
     1430, 410, 340, 195, "diamond", "decision", None),
    ("A5", "<b><font size=\"26\">AGENT 5 · PREDICTIVE</font></b><br/><font size=\"20\">SLA Risk · Delay · Recurrence</font>",
     900, 635, 480, 155, "round", "agent", None),
    ("A3", "<b><font size=\"26\">AGENT 3 · RAG</font></b><br/><font size=\"20\">Similar case retrieval</font>",
     900, 865, 480, 160, "round", "agent", None),
    ("VM", "<b><font size=\"24\">Vector Memory</font></b><br/><font size=\"19\">Semantic Case Precedents</font>",
     1420, 850, 350, 190, "cyl", "data", None),
    ("A4", "<b><font size=\"26\">AGENT 4 · DUPLICATE</font></b><br/><font size=\"20\">Incident detection</font>",
     900, 1100, 480, 160, "round", "agent", None),
    ("REL", "<b><font size=\"24\">Related</font></b><br/><b><font size=\"24\">incident?</font></b>",
     940, 1345, 390, 200, "diamond", "decision", None),
    ("SUG", "<b><font size=\"23\">Possible match</font></b><br/><font size=\"19\">human confirms in<br/>Command Center</font>",
     890, 1665, 390, 165, "round", "decision", None),
    ("NEWI", "<b><font size=\"24\">Create new</font></b><br/><b><font size=\"24\">incident</font></b>",
     1470, 1665, 310, 165, "round", "client", None),

    # Column 3: Human Review & Deterministic Policy (CAT_GOV)
    ("HR", "<b><font size=\"25\">Human review</font></b><br/><font size=\"20\">sensitive or low confidence</font>",
     1835, 750, 490, 165, "round", "human", None),
    ("OA", "<b><font size=\"25\">Officer approval</font></b><br/><font size=\"20\">high risk action</font>",
     1835, 1100, 490, 165, "round", "human", None),
    ("A2", "<b><font size=\"26\">AGENT 2 · POLICY</font></b><br/><font size=\"20\">Rules · Privacy · Confidence</font>",
     1835, 1665, 490, 165, "round", "agent", None),

    # Column 4: Policy Decision, Proposal & Action Gateway (CAT_ACTION)
    ("A6", "<b><font size=\"26\">AGENT 6 · ACTION</font></b><br/><font size=\"20\">Execute approved actions</font>",
     2560, 480, 490, 165, "round", "agent", None),
    ("RP", "<b><font size=\"24\">Resolution proposal</font></b><br/><font size=\"19\">Automated Recommendation</font>",
     2460, 1100, 460, 165, "round", "neutral", None),
    ("REO", "<b><font size=\"24\">Reopens individual</font></b><br/><b><font size=\"24\">ticket</font></b>",
     2860, 1365, 400, 165, "round", "human", None),
    ("PD", "<b><font size=\"24\">Policy</font></b><br/><b><font size=\"24\">decision</font></b>",
     2490, 1645, 400, 200, "diamond", "decision", None),

    # Column 5: External Execution & Feedback Loop (CAT_EXEC) - Fully arranged inside container
    ("WO", "<b><font size=\"24\">Work order and webhook</font></b><br/><font size=\"19\">API Dispatch</font>",
     3440, 480, 480, 165, "round", "ext", None),
    ("EXT", "<b><font size=\"24\">External department system</font></b><br/><font size=\"19\">Municipal CRM & Field Dispatch</font>",
     3430, 730, 500, 195, "cyl", "ext", None),
    ("WST", "<b><font size=\"24\">Work status / resolution</font></b><br/><font size=\"19\">Inspection & Completion Proof</font>",
     3440, 1000, 480, 165, "round", "ext", None),
    ("NS", "<b><font size=\"25\">Notification service</font></b><br/><font size=\"20\">push · email · WhatsApp</font>",
     3430, 1240, 500, 165, "round", "client", None),
    ("FB", "<b><font size=\"24\">Citizen</font></b><br/><b><font size=\"24\">feedback</font></b>",
     3490, 1450, 390, 195, "diamond", "decision", None),
    ("CLS", "<b><font size=\"25\">Ticket closed</font></b><br/><font size=\"20\">Resolution Verified · Complete</font>",
     3450, 1735, 480, 150, "pill", "success", None),
]

NODE_DICT = {n[0]: n for n in NODES}

# EDGES: (eid, src, dst, label, exit, enter, waypoints, kind, label_fraction, color_key)
# 2x text size labels with collision-free fraction coordinates
EDGES = [
    # e01: CIT -> MOB
    ("e01", "CIT", "MOB", "", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "default"),
    # e02: MOB -> A1 (Voice · Text · Language sits at y=312 in open corridor above lower container header)
    ("e02", "MOB", "A1", "Voice · Text · Language", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.38, "web"),
    # e03: A1 -> DRAFT
    ("e03", "A1", "DRAFT", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e04: DRAFT -> CD
    ("e04", "DRAFT", "CD", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e05: CD -> A1 (Edit sits in open horizontal gap between A1 and DRAFT)
    ("e05", "CD", "A1", "Edit", (1.0, 0.5), (1.0, 0.5), [(850, 962.5), (850, 487.5)], "orth", 0.74, "default"),
    # e06: CD -> CAN (Cancel in 155px open gap between CD and CAN)
    ("e06", "CD", "CAN", "Cancel", (0.0, 0.5), (1.0, 0.5), [], "orth", 0.50, "human"),
    # e07: CD -> TKT (Confirm in 85px open vertical gap between CD and TKT)
    ("e07", "CD", "TKT", "Confirm", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "green"),
    # e08: TKT -> TL
    ("e08", "TKT", "TL", "", (0.0, 0.5), (1.0, 0.5), [], "orth", 0.50, "default"),
    # e09: TKT -> A3
    ("e09", "TKT", "A3", "", (1.0, 0.35), (0.0, 0.8), [(850, 1201), (850, 993)], "orth", 0.50, "default"),
    # e10: A3 -> VM (Bidirectional)
    ("e10", "A3", "VM", "", (1.0, 0.5), (0.0, 0.5), [], "bidir", 0.50, "teal"),
    # e11: A3 -> A4
    ("e11", "A3", "A4", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e12: A4 -> REL
    ("e12", "A4", "REL", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e13: REL -> LINK (Yes)
    ("e13", "REL", "LINK", "Yes", (0.0, 0.5), (0.5, 0.0), [(360, 1445)], "orth", 0.35, "green"),
    # e14: REL -> SUG (Possible match in 120px vertical gap)
    ("e14", "REL", "SUG", "Possible match", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e15: REL -> NEWI (No)
    ("e15", "REL", "NEWI", "No", (1.0, 0.5), (0.5, 0.0), [(1625, 1445)], "orth", 0.40, "web"),
    # e16: SUG -> LINK (Confirm link)
    ("e16", "SUG", "LINK", "Confirm link", (0.0, 0.5), (1.0, 0.5), [], "orth", 0.50, "green"),
    # e17: SUG -> NEWI (Not the same in 190px gap)
    ("e17", "SUG", "NEWI", "Not the\nsame", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "default"),
    # e18: LINK -> A2
    ("e18", "LINK", "A2", "", (0.5, 1.0), (0.3, 1.0), [(360, 1890), (1982, 1890)], "orth", 0.50, "default"),
    # e19: NEWI -> A2
    ("e19", "NEWI", "A2", "", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "default"),
    # e20: A2 -> PD
    ("e20", "A2", "PD", "", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "default"),
    # e21: PD -> A6 (Auto route in wide open corridor at x=3200)
    ("e21", "PD", "A6", "Auto route", (1.0, 0.5), (0.5, 1.0), [(3200, 1745), (3200, 710), (2805, 710)], "orth", 0.63, "green"),
    # e22: PD -> RP (Proposed resolution in 380px vertical gap)
    ("e22", "PD", "RP", "Proposed\nresolution", (0.5, 0.0), (0.5, 1.0), [], "orth", 0.50, "default"),
    # e23: PD -> OA (High risk action in 380px vertical space at x=2420)
    ("e23", "PD", "OA", "High risk action", (0.0, 0.3), (0.5, 1.0), [(2420, 1705), (2420, 1310), (2080, 1310)], "orth", 0.45, "human"),
    # e24: PD -> HR (Sensitive / low confidence in 185px vertical gap between HR and OA)
    ("e24", "PD", "HR", "Sensitive / low\nconfidence", (0.0, 0.7), (0.5, 1.0), [(2370, 1785), (2370, 1000), (2080, 1000)], "orth", 0.78, "human"),
    # e25: RP -> A6
    ("e25", "RP", "A6", "", (0.5, 0.0), (0.25, 1.0), [(2690, 700), (2682.5, 700), (2682.5, 645)], "orth", 0.50, "default"),
    # e26: OA -> WEB (Enters WEB bottom at x=1350)
    ("e26", "OA", "WEB", "", (0.0, 0.5), (0.6, 1.0), [(1795, 1182.5), (1795, 300), (1350, 300), (1350, 255)], "orth", 0.50, "human"),
    # e27: HR -> WEB (Enters WEB bottom at x=1150)
    ("e27", "HR", "WEB", "", (0.0, 0.5), (0.35, 1.0), [(1775, 832.5), (1775, 290), (1150, 290), (1150, 255)], "orth", 0.50, "human"),
    # e28: WEB -> OD (Approve · reroute · resolve in open corridor at x=1600, y=304, lfrac=0.32 clears header)
    ("e28", "WEB", "OD", "Approve · reroute ·\nresolve", (0.91, 1.0), (0.5, 0.0), [(1600, 255), (1600, 410)], "orth", 0.32, "default"),
    # e29: OD -> A6
    ("e29", "OD", "A6", "", (1.0, 0.5), (0.0, 0.25), [(2500, 507.5), (2500, 521.25)], "orth", 0.50, "green"),
    # e30: A6 -> WO
    ("e30", "A6", "WO", "", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "green"),
    # e31: WO -> EXT (Direct connection inside CAT_EXEC)
    ("e31", "WO", "EXT", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "green"),
    # e32: EXT -> WST (Direct connection inside CAT_EXEC)
    ("e32", "EXT", "WST", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "green"),
    # e33: WST -> NS (Direct connection inside CAT_EXEC)
    ("e33", "WST", "NS", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e34: A6 -> NS
    ("e34", "A6", "NS", "", (0.8, 1.0), (0.0, 0.3), [(2952, 710), (3380, 710), (3380, 1289.5)], "orth", 0.50, "web"),
    # e35: NS -> MOB
    ("e35", "NS", "MOB", "", (1.0, 0.5), (0.5, 0.0), [(4060, 1322.5), (4060, 1930), (15, 1930), (15, 20), (600, 20)], "feedback", 0.50, "web"),
    # e36: NS -> TL
    ("e36", "NS", "TL", "", (1.0, 0.7), (0.0, 0.5), [(4045, 1355.5), (4045, 1910), (10, 1910), (10, 1225)], "feedback", 0.50, "web"),
    # e37: NS -> FB (Direct connection inside CAT_EXEC)
    ("e37", "NS", "FB", "", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "default"),
    # e38: FB -> CLS (Confirm in 90px open vertical gap between FB and CLS)
    ("e38", "FB", "CLS", "Confirm", (0.5, 1.0), (0.5, 0.0), [], "orth", 0.50, "green"),
    # e39: FB -> REO (Dispute in 230px open corridor between REO and FB)
    ("e39", "FB", "REO", "Dispute", (0.0, 0.5), (1.0, 0.5), [(3380, 1547.5), (3380, 1447.5)], "orth", 0.50, "human"),
    # e40: REO -> HR
    ("e40", "REO", "HR", "", (0.0, 0.5), (1.0, 0.5), [(2360, 1447.5), (2360, 832.5)], "feedback", 0.50, "human"),
    # e41: TKT -> A5
    ("e41", "TKT", "A5", "", (1.0, 0.2), (0.0, 0.5), [(850, 1177), (850, 712.5)], "dashed", 0.50, "pred"),
    # e42: A5 -> RAL
    ("e42", "A5", "RAL", "", (0.5, 0.0), (0.5, 1.0), [], "dashed", 0.50, "pred"),
    # e43: RAL -> WEB
    ("e43", "RAL", "WEB", "", (0.5, 0.0), (0.3, 1.0), [(1140, 310), (1117, 310)], "dashed", 0.50, "pred"),
    # e44: RAL -> A6 (Bypasses OD below at y=650)
    ("e44", "RAL", "A6", "", (1.0, 0.5), (0.0, 0.5), [(1400, 487.5), (1400, 650), (2560, 650), (2560, 562.5)], "dashed", 0.50, "pred"),
    # e45: APPL -> BEL
    ("e45", "APPL", "BEL", "", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "default"),
    # e46: BEL -> DATA
    ("e46", "BEL", "DATA", "", (1.0, 0.5), (0.0, 0.5), [], "orth", 0.50, "default"),
    # e47: A6 -> AUD (every action logged in open corridor at y=315)
    ("e47", "A6", "AUD", "every action logged", (0.7, 0.0), (0.5, 1.0), [(2903, 315), (3785, 315)], "orth", 0.50, "default"),
]

def strip_html_text(raw):
    raw = raw.replace("<br/>", "\n").replace("<br>", "\n")
    lines = raw.split("\n")
    out = []
    for l in lines:
        is_bold = "<b>" in l
        m_sz = re.search(r'size=["\']?(\d+)["\']?', l)
        fs = int(m_sz.group(1)) if m_sz else 20
        clean = re.sub(r'<[^>]+>', '', l).strip()
        if clean:
            out.append((is_bold, fs, clean))
    return out

def label_dims(lbl):
    if not lbl:
        return 0, 0, []
    clean_lbl = lbl.replace('\\n', '\n')
    parts = clean_lbl.split("\n")
    max_len = max(len(p) for p in parts)
    w = max(90, int(max_len * 18 + 26))
    h = int(len(parts) * 38 + 14)
    return w, h, parts

def get_entity_rect(eid):
    if eid in NODE_DICT:
        _, _, sx, sy, sw, sh, _, _, _ = NODE_DICT[eid]
        return sx, sy, sw, sh
    elif eid in CONTAINERS:
        c = CONTAINERS[eid]
        return c["x"], c["y"], c["w"], c["h"]
    raise KeyError(eid)

def orthogonal_polyline(src_id, dst_id, exit_pt, enter_pt, waypoints):
    sx, sy, sw, sh = get_entity_rect(src_id)
    dx, dy, dw, dh = get_entity_rect(dst_id)
    x0 = sx + sw * exit_pt[0]
    y0 = sy + sh * exit_pt[1]
    x1 = dx + dw * enter_pt[0]
    y1 = dy + dh * enter_pt[1]

    raw = [(x0, y0)] + list(waypoints) + [(x1, y1)]
    poly = [raw[0]]
    for i in range(1, len(raw)):
        px, py = poly[-1]
        cx, cy = raw[i]
        if abs(px - cx) > 0.01 and abs(py - cy) > 0.01:
            poly.append((cx, py))
        poly.append((cx, cy))

    merged = [poly[0]]
    for pt in poly[1:]:
        if abs(pt[0] - merged[-1][0]) < 0.01 and abs(pt[1] - merged[-1][1]) < 0.01:
            continue
        if len(merged) >= 2:
            p0 = merged[-2]
            p1 = merged[-1]
            p2 = pt
            if (abs(p0[0] - p1[0]) < 0.01 and abs(p1[0] - p2[0]) < 0.01) or \
               (abs(p0[1] - p1[1]) < 0.01 and abs(p1[1] - p2[1]) < 0.01):
                merged[-1] = p2
                continue
        merged.append(pt)
    return merged

def arc_point(poly, frac):
    lens = []
    tot = 0.0
    for i in range(len(poly) - 1):
        x0, y0 = poly[i]
        x1, y1 = poly[i+1]
        l = ((x1 - x0)**2 + (y1 - y0)**2)**0.5
        lens.append(l)
        tot += l
    if tot < 1e-6:
        return poly[0]
    target = tot * frac
    acc = 0.0
    for i, l in enumerate(lens):
        if acc + l >= target:
            rem = target - acc
            ratio = rem / l if l > 1e-6 else 0.0
            x0, y0 = poly[i]
            x1, y1 = poly[i+1]
            return (x0 + (x1 - x0) * ratio, y0 + (y1 - y0) * ratio)
        acc += l
    return poly[-1]

def verify_all_geometry():
    errors = []
    # 1. Node to node collisions
    items = []
    for n in NODES:
        nid, _, x, y, w, h, _, _, parent = n
        items.append((nid, x, y, w, h))

    for i in range(len(items)):
        id1, x1, y1, w1, h1 = items[i]
        for j in range(i + 1, len(items)):
            id2, x2, y2, w2, h2 = items[j]
            if (x1 < x2 + w2 and x1 + w1 > x2 and y1 < y2 + h2 and y1 + h1 > y2):
                errors.append(f"Overlap between nodes {id1} and {id2}")

    # 2. Text in box check
    for n in NODES:
        nid, lbl, x, y, w, h, kind, _, _ = n
        lines = strip_html_text(lbl)
        tot_text_h = sum(fs * 1.35 for _, fs, _ in lines)
        max_line_w = max(len(t) * (fs * 0.58) for _, fs, t in lines)
        usable_w = w * 0.7 if kind == "diamond" else (w - 24)
        usable_h = h * 0.7 if kind == "diamond" else (h - 20)
        if kind == "cyl":
            usable_h = h - 45
        if max_line_w > usable_w:
            errors.append(f"Text width overflow in {nid}: {max_line_w:.1f}px > usable {usable_w:.1f}px")
        if tot_text_h > usable_h:
            errors.append(f"Text height overflow in {nid}: {tot_text_h:.1f}px > usable {usable_h:.1f}px")

    # 3. Label on ANY node check (strict: zero overlap with source, target, or third-party node)
    lbl_rects = []
    for eid, src, dst, lbl, exit_pt, enter_pt, waypoints, kind, lfrac, col_key in EDGES:
        if not lbl:
            continue
        poly = orthogonal_polyline(src, dst, exit_pt, enter_pt, waypoints)
        lx, ly = arc_point(poly, lfrac)
        lw, lh, parts = label_dims(lbl)
        lrx = lx - lw / 2
        lry = ly - lh / 2
        lbl_rects.append((eid, lbl, lrx, lry, lw, lh))

        for n in NODES:
            nid, _, nx, ny, nw, nh, _, _, _ = n
            if (lrx + 4 < nx + nw and lrx + lw - 4 > nx and lry + 4 < ny + nh and lry + lh - 4 > ny):
                errors.append(f"Edge label '{lbl}' ({eid}) overlaps node {nid}")

    # 4. Label on Container Header
    for eid, lbl, rx, ry, lw, lh in lbl_rects:
        for cid, c in CONTAINERS.items():
            cx, cy, cw, ch = c["x"], c["y"], c["w"], c["h"]
            start_sz = c["start"]
            if (rx + 4 < cx + cw and rx + lw - 4 > cx and ry + 4 < cy + start_sz and ry + lh - 4 > cy):
                errors.append(f"Label '{lbl}' ({eid}) overlaps container header {cid}")

    # 5. Label on label check
    for i in range(len(lbl_rects)):
        e1, l1, x1, y1, w1, h1 = lbl_rects[i]
        for j in range(i + 1, len(lbl_rects)):
            e2, l2, x2, y2, w2, h2 = lbl_rects[j]
            if (x1 < x2 + w2 and x1 + w1 > x2 and y1 < y2 + h2 and y1 + h1 > y2):
                errors.append(f"Label collision between '{l1}' ({e1}) and '{l2}' ({e2})")

    return errors

def build_drawio_xml():
    root = ET.Element("mxfile", host="Electron", agent="Antigravity Enterprise Architect", type="device")
    diagram = ET.SubElement(root, "diagram", id="final-master-flow", name="Voice2Fix Master Architecture")
    mxg = ET.SubElement(diagram, "mxGraphModel", dx="0", dy="0", grid="1", gridSize="10", guides="1", tooltips="1",
                        connect="1", arrows="1", fold="1", page="1", pageScale="1",
                        pageWidth="4160", pageHeight="1980", math="0", shadow="0")
    mxc = ET.SubElement(mxg, "root")

    ET.SubElement(mxc, "mxCell", id="0")
    ET.SubElement(mxc, "mxCell", id="1", parent="0")

    # Containers (Swimlanes / Categories placed first to render in background)
    for cid, c in CONTAINERS.items():
        style = (
            f"swimlane;horizontal=1;startSize={c['start']};rounded=1;arcSize=4;collapsible=0;"
            f"fillColor={c['body_fill']};swimlaneFillColor={c['body_fill']};"
            f"swimlaneHeadFillColor={c['header_fill']};strokeColor={c['stroke']};strokeWidth=2.5;"
            f"fontFamily={FONT_FAMILY};fontSize=21;fontStyle=1;fontColor={INK};align=center;shadow=0;"
        )
        cell = ET.SubElement(mxc, "mxCell", id=cid, value=c["label"], style=style, parent="1", vertex="1")
        geo = ET.SubElement(cell, "mxGeometry", x=str(c["x"]), y=str(c["y"]), width=str(c["w"]), height=str(c["h"]))
        geo.set("as", "geometry")

    # Nodes
    for nid, lbl, x, y, w, h, kind, cls, parent in NODES:
        fill, stroke, fcol = PALETTE[cls]
        parent_id = "1"

        if kind == "pill":
            style = (
                f"rounded=1;arcSize=50;fillColor={fill};strokeColor={stroke};strokeWidth=3;"
                f"fontFamily={FONT_FAMILY};fontColor={fcol};align=center;verticalAlign=middle;"
                f"whiteSpace=wrap;html=1;shadow=1;"
            )
        elif kind == "diamond":
            style = (
                f"shape=rhombus;fillColor={fill};strokeColor={stroke};strokeWidth=3;"
                f"fontFamily={FONT_FAMILY};fontColor={fcol};align=center;verticalAlign=middle;"
                f"whiteSpace=wrap;html=1;shadow=1;"
            )
        elif kind == "cyl":
            style = (
                f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=18;fillColor={fill};"
                f"strokeColor={stroke};strokeWidth=3;fontFamily={FONT_FAMILY};fontColor={fcol};"
                f"align=center;verticalAlign=middle;whiteSpace=wrap;html=1;shadow=1;"
            )
        else: # round
            style = (
                f"rounded=1;arcSize=10;fillColor={fill};strokeColor={stroke};strokeWidth=3;"
                f"fontFamily={FONT_FAMILY};fontColor={fcol};align=center;verticalAlign=middle;"
                f"whiteSpace=wrap;html=1;shadow=1;"
            )

        cell = ET.SubElement(mxc, "mxCell", id=nid, value=lbl, style=style, parent=parent_id, vertex="1")
        geo = ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h))
        geo.set("as", "geometry")

    # Edges - Draw.io compliant with solid filled arrows (endArrow=classic;endFill=1;endSize=10)
    for eid, src, dst, lbl, exit_pt, enter_pt, waypoints, kind, lfrac, col_key in EDGES:
        stroke_col = EDGE_COLORS.get(col_key, DARK_SLATE)
        dashes = "1" if kind == "dashed" else "0"
        arrow_start = "classic;startFill=1;startSize=10;" if kind == "bidir" else "none;"

        style = (
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;html=1;"
            f"jumpStyle=arc;jumpSize=10;fontFamily={FONT_FAMILY};"
            f"fontSize=30;fontStyle=1;fontColor={INK};strokeColor={stroke_col};strokeWidth=2.5;"
            f"startArrow={arrow_start}endArrow=classic;endFill=1;endSize=10;"
            f"exitX={exit_pt[0]};exitY={exit_pt[1]};exitDx=0;exitDy=0;"
            f"entryX={enter_pt[0]};entryY={enter_pt[1]};entryDx=0;entryDy=0;"
            f"labelBackgroundColor=#FFFFFF;labelBorderColor={stroke_col};"
        )
        if dashes == "1":
            style += "dashed=1;dashPattern=8 8;"

        cell = ET.SubElement(mxc, "mxCell", id=eid, value=lbl.replace("\n", "<br/>") if lbl else "", style=style, parent="1", edge="1", source=src, target=dst)
        geo = ET.SubElement(cell, "mxGeometry", relative="1")
        geo.set("as", "geometry")

        # Set relative offset position along edge
        offset_x = (lfrac - 0.5) * 2
        offset_pt = ET.SubElement(geo, "mxPoint", x=f"{offset_x:.2f}", y="0")
        offset_pt.set("as", "offset")

        if waypoints:
            pts = ET.SubElement(geo, "Array")
            pts.set("as", "points")
            for wx, wy in waypoints:
                pt = ET.SubElement(pts, "mxPoint", x=str(wx), y=str(wy))

    return ET.tostring(root, encoding="utf-8")

def build_svg_preview():
    # Direct high-fidelity SVG renderer with bold, sharp, visible arrows
    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS_W} {CANVAS_H}" width="{CANVAS_W}" height="{CANVAS_H}">',
        '<defs>',
        '  <style>',
        f'    text {{ font-family: "{FONT_FAMILY}", serif; fill: #000000; }}',
        '    .edge-line {{ fill: none; stroke-linecap: round; stroke-linejoin: round; }}',
        '    .shadow {{ filter: drop-shadow(0px 8px 16px rgba(15, 23, 42, 0.08)); }}',
        '  </style>',
    ]

    # Crisp, solid arrow markers for all edge color keys
    for k, col in EDGE_COLORS.items():
        svg_lines.append(
            f'  <marker id="arr-{k}" markerWidth="9" markerHeight="9" refX="7.5" refY="4.5" orient="auto" markerUnits="strokeWidth">'
            f'<path d="M 0 1.5 L 7.5 4.5 L 0 7.5 z" fill="{col}"/></marker>'
        )
    # Reverse marker for bidirectional connections (A3 <-> VM)
    svg_lines.append(
        f'  <marker id="arr-teal-rev" markerWidth="9" markerHeight="9" refX="0" refY="4.5" orient="auto" markerUnits="strokeWidth">'
        f'<path d="M 7.5 1.5 L 0 4.5 L 7.5 7.5 z" fill="{EDGE_COLORS["teal"]}"/></marker>'
    )
    svg_lines.append('</defs>')

    # Clean White Background
    svg_lines.append(f'  <rect width="{CANVAS_W}" height="{CANVAS_H}" fill="#FFFFFF"/>')

    # 1. Draw Containers (Brackets / Categories in background)
    for cid, c in CONTAINERS.items():
        x, y, w, h = c["x"], c["y"], c["w"], c["h"]
        start_sz = c["start"]
        svg_lines.append(f'  <g id="{cid}">')
        svg_lines.append(f'    <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{c["body_fill"]}" stroke="{c["stroke"]}" stroke-width="2.5"/>')
        svg_lines.append(f'    <path d="M {x} {y+start_sz} L {x} {y+8} Q {x} {y} {x+8} {y} L {x+w-8} {y} Q {x+w} {y} {x+w} {y+8} L {x+w} {y+start_sz} Z" fill="{c["header_fill"]}" stroke="{c["stroke"]}" stroke-width="2.5"/>')
        svg_lines.append(f'    <line x1="{x}" y1="{y+start_sz}" x2="{x+w}" y2="{y+start_sz}" stroke="{c["stroke"]}" stroke-width="2.5"/>')
        svg_lines.append(f'    <text x="{x + w/2}" y="{y + start_sz - 12}" text-anchor="middle" font-size="21" font-weight="bold">{html.escape(c["label"])}</text>')
        svg_lines.append('  </g>')

    # 2. Draw Nodes BEFORE edges so that edges and arrowheads sit cleanly ON TOP of node borders
    for nid, lbl, x, y, w, h, kind, cls, parent in NODES:
        fill, stroke, _ = PALETTE[cls]
        svg_lines.append(f'  <g id="{nid}" class="shadow">')
        if kind == "pill":
            svg_lines.append(f'    <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>')
        elif kind == "diamond":
            cx, cy = x + w / 2, y + h / 2
            pts = f"{cx},{y} {x+w},{cy} {cx},{y+h} {x},{cy}"
            svg_lines.append(f'    <polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>')
        elif kind == "cyl":
            ry = 20
            svg_lines.append(f'    <path d="M {x} {y+ry} L {x} {y+h-ry} A {w/2} {ry} 0 0 0 {x+w} {y+h-ry} L {x+w} {y+ry} Z" fill="{fill}" stroke="{stroke}" stroke-width="3"/>')
            svg_lines.append(f'    <ellipse cx="{x+w/2}" cy="{y+h-ry}" rx="{w/2}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>')
            svg_lines.append(f'    <ellipse cx="{x+w/2}" cy="{y+ry}" rx="{w/2}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>')
        else: # round
            svg_lines.append(f'    <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="3"/>')

        # Node Text (Pure Black)
        lines = strip_html_text(lbl)
        tot_h = sum(fs * 1.35 for _, fs, _ in lines)
        start_y = y + (h - tot_h) / 2 + lines[0][1] * 0.95
        if kind == "cyl":
            start_y += 14 # offset below top ellipse

        cur_y = start_y
        for is_bold, fs, txt in lines:
            fw = "bold" if is_bold else "normal"
            svg_lines.append(f'    <text x="{x + w/2}" y="{cur_y}" text-anchor="middle" font-size="{fs}" font-weight="{fw}">{html.escape(txt)}</text>')
            cur_y += fs * 1.35
        svg_lines.append('  </g>')

    # 3. Draw Edges with prominent arrowheads ON TOP of nodes
    for eid, src, dst, lbl, exit_pt, enter_pt, waypoints, kind, lfrac, col_key in EDGES:
        poly = orthogonal_polyline(src, dst, exit_pt, enter_pt, waypoints)
        col = EDGE_COLORS.get(col_key, DARK_SLATE)
        marker_end = f"url(#arr-{col_key})"
        marker_start = "url(#arr-teal-rev)" if kind == "bidir" else "none"
        dash_attr = 'stroke-dasharray="8,8"' if kind == "dashed" else ''

        # SVG path
        d_str = f"M {poly[0][0]:.1f} {poly[0][1]:.1f}"
        for pt in poly[1:]:
            d_str += f" L {pt[0]:.1f} {pt[1]:.1f}"

        svg_lines.append(f'  <path d="{d_str}" fill="none" class="edge-line" stroke="{col}" stroke-width="2.5" {dash_attr} marker-end="{marker_end}" marker-start="{marker_start}"/>')

    # 4. Draw Edge Labels on TOP of edges
    for eid, src, dst, lbl, exit_pt, enter_pt, waypoints, kind, lfrac, col_key in EDGES:
        if not lbl:
            continue
        poly = orthogonal_polyline(src, dst, exit_pt, enter_pt, waypoints)
        col = EDGE_COLORS.get(col_key, DARK_SLATE)
        lx, ly = arc_point(poly, lfrac)
        lw, lh, parts = label_dims(lbl)
        rx = lx - lw / 2
        ry = ly - lh / 2
        svg_lines.append(f'  <g class="edge-label">')
        svg_lines.append(f'    <rect x="{rx}" y="{ry}" width="{lw}" height="{lh}" rx="6" fill="#FFFFFF" stroke="{col}" stroke-width="2"/>')
        line_y = ry + 29
        for p in parts:
            svg_lines.append(f'    <text x="{lx}" y="{line_y}" text-anchor="middle" font-size="30" font-weight="bold">{html.escape(p)}</text>')
            line_y += 38
        svg_lines.append('  </g>')

    svg_lines.append('</svg>')
    return "\n".join(svg_lines)

def audit_drawio_file(file_path):
    tree = ET.parse(file_path)
    root = tree.getroot()
    edges = root.findall('.//mxCell[@edge="1"]')
    nodes = root.findall('.//mxCell[@vertex="1"]')
    node_ids = {n.attrib.get('id') for n in nodes}

    audit_errors = []
    if len(edges) != len(EDGES):
        audit_errors.append(f"Expected {len(EDGES)} edges, found {len(edges)}")

    for e in edges:
        eid = e.attrib.get('id')
        src = e.attrib.get('source')
        tgt = e.attrib.get('target')
        style = e.attrib.get('style', '')

        if src not in node_ids:
            audit_errors.append(f"Edge {eid} has invalid source '{src}'")
        if tgt not in node_ids:
            audit_errors.append(f"Edge {eid} has invalid target '{tgt}'")
        if "endArrow=classic" not in style:
            audit_errors.append(f"Edge {eid} missing endArrow=classic")
        if "endFill=1" not in style:
            audit_errors.append(f"Edge {eid} missing endFill=1")

    return audit_errors

def main():
    errors = verify_all_geometry()
    print("=== GEOMETRY & COLLISION AUDIT ===")
    if errors:
        print(f"Found {len(errors)} issues:")
        for e in errors:
            print(" -", e)
    else:
        print("PERFECT: 0 overlaps, 0 text overflows, 0 label collisions!")

    # Generate Draw.io
    xml_data = build_drawio_xml()
    with open(OUT_DRAWIO, "wb") as f:
        f.write(xml_data)
    print(f"Wrote Draw.io to: {OUT_DRAWIO}")

    # Synchronize to other drawio files so whichever file user opens, arrangement is identical and fixed
    for alt_drawio in ["master-end-to-end-flow-improved.drawio", "master-end-to-end-flow.drawio"]:
        dest = os.path.join(SCRIPT_DIR, alt_drawio)
        shutil.copy2(OUT_DRAWIO, dest)
        print(f"Synchronized fixed arrangement to: {dest}")

    # Audit Draw.io file directly
    drawio_errors = audit_drawio_file(OUT_DRAWIO)
    print("=== DRAW.IO ARROW & CONNECTION AUDIT ===")
    if drawio_errors:
        print(f"Found {len(drawio_errors)} Draw.io issues:")
        for de in drawio_errors:
            print(" -", de)
    else:
        print(f"PERFECT: All {len(EDGES)} Draw.io connections verified with proper endFill=1 solid arrows!")

    # Render PNG using a temporary scratch file (NO html created in workspace root)
    temp_dir = os.path.join(os.environ.get("USERPROFILE", ""), ".gemini", "antigravity", "brain", "71be84e6-4561-466f-945d-2d7d22cf2dd3", "scratch")
    if not os.path.exists(temp_dir):
        temp_dir = SCRIPT_DIR
    temp_html = os.path.join(temp_dir, "_temp_render_preview.html")

    svg_data = build_svg_preview()
    html_content = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<title>Voice2Fix Enterprise Architecture</title>
<style>
  body {{ margin: 0; padding: 0; background: #FFFFFF; display: flex; justify-content: center; align-items: center; }}
  svg {{ display: block; width: {CANVAS_W}px; height: {CANVAS_H}px; }}
</style>
</head>
<body>
{svg_data}
</body>
</html>
"""
    with open(temp_html, "w", encoding="utf-8") as f:
        f.write(html_content)

    render_script = os.path.join(SCRIPT_DIR, "render_png.mjs")
    if os.path.exists(render_script):
        print(f"Rendering high-resolution PNG ({CANVAS_W}x{CANVAS_H})...")
        cmd = ["node", render_script, f"file:///{temp_html.replace(os.sep, '/')}", OUT_PNG, str(CANVAS_W), str(CANVAS_H), "opaque"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print(f"Successfully generated PNG: {OUT_PNG}")
        else:
            print(f"PNG rendering error: {res.stderr}")

    # Safely clean up temp HTML
    if os.path.exists(temp_html):
        try:
            os.remove(temp_html)
        except Exception:
            pass

    # Ensure no html left in project root
    stray_html = os.path.join(SCRIPT_DIR, "final-architecture.html")
    if os.path.exists(stray_html):
        try:
            os.remove(stray_html)
        except Exception:
            pass

if __name__ == "__main__":
    main()
