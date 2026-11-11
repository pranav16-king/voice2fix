import os
import sys
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import inch, cm, mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, KeepTogether, PageBreak, HRFlowable
)
from reportlab.pdfgen import canvas
from PIL import Image as PILImage

class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to dynamically compute and stamp total page count (Page X of Y)
    and running headers and footers.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        if self._pageNumber == 1:
            return  # Suppress headers/footers on cover page
        
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        
        # Running Top Header
        self.drawString(40, 805, "SWAG Redressal Ecosystem — System Architecture & In-Depth Workflow Solutions")
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(40, 798, 555, 798)
        
        # Running Bottom Footer
        self.line(40, 45, 555, 45)
        self.drawString(40, 32, "HackFusion 2026 Directives · SGGS IE&T Nanded · SWAG Guild")
        page_text = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(555, 32, page_text)
        self.restoreState()

def create_specification_pdf(output_filename):
    doc = SimpleDocTemplate(
        output_filename,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=50,
        bottomMargin=50
    )

    styles = getSampleStyleSheet()
    
    # Custom readable typography styles
    style_cover_title = ParagraphStyle(
        'CoverTitle',
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor=colors.HexColor('#0F172A'),
        spaceAfter=8
    )
    
    style_cover_sub = ParagraphStyle(
        'CoverSub',
        fontName='Helvetica',
        fontSize=12,
        leading=16,
        textColor=colors.HexColor('#475569'),
        spaceAfter=14
    )

    style_h1 = ParagraphStyle(
        'Heading1_Custom',
        fontName='Helvetica-Bold',
        fontSize=15,
        leading=19,
        textColor=colors.HexColor('#0F172A'),
        spaceBefore=14,
        spaceAfter=8,
        keepWithNext=True
    )

    style_h2 = ParagraphStyle(
        'Heading2_Custom',
        fontName='Helvetica-Bold',
        fontSize=11.5,
        leading=15,
        textColor=colors.HexColor('#1E293B'),
        spaceBefore=10,
        spaceAfter=5,
        keepWithNext=True
    )

    style_h3 = ParagraphStyle(
        'Heading3_Custom',
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=13.5,
        textColor=colors.HexColor('#334155'),
        spaceBefore=7,
        spaceAfter=3,
        keepWithNext=True
    )

    style_body = ParagraphStyle(
        'Body_Custom',
        fontName='Helvetica',
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor('#1E293B'),
        spaceAfter=6
    )

    style_bullet = ParagraphStyle(
        'Bullet_Custom',
        fontName='Helvetica',
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor('#1E293B'),
        leftIndent=14,
        spaceAfter=4
    )

    style_caption = ParagraphStyle(
        'Caption_Custom',
        fontName='Helvetica-Oblique',
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#64748B'),
        alignment=1,
        spaceBefore=3,
        spaceAfter=6
    )

    style_th = ParagraphStyle(
        'TH_Custom',
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor('#FFFFFF')
    )

    style_td = ParagraphStyle(
        'TD_Custom',
        fontName='Helvetica',
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor('#1E293B')
    )

    style_td_bold = ParagraphStyle(
        'TDBold_Custom',
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor('#0F172A')
    )

    style_mono = ParagraphStyle(
        'Mono_Custom',
        fontName='Courier',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#0F172A')
    )

    style_callout = ParagraphStyle(
        'Callout_Custom',
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#0F172A')
    )

    story = []

    def make_callout(text, bg="#F1F5F9", border="#CBD5E1"):
        p = Paragraph(text, style_callout)
        t = Table([[p]], colWidths=[515])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor(bg)),
            ('BOX', (0,0), (-1,-1), 0.75, colors.HexColor(border)),
            ('TOPPADDING', (0,0), (-1,-1), 6),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
            ('RIGHTPADDING', (0,0), (-1,-1), 10),
        ]))
        return t

    def add_scaled_image(path, max_w=500, max_h=300):
        if not os.path.exists(path):
            return Paragraph(f"<i>[Image file not found: {path}]</i>", style_caption)
        try:
            with PILImage.open(path) as img:
                w, h = img.size
                ratio = min(max_w / float(w), max_h / float(h), 1.0)
                final_w = w * ratio
                final_h = h * ratio
                return Image(path, width=final_w, height=final_h)
        except Exception as e:
            return Paragraph(f"<i>[Image error: {str(e)}]</i>", style_caption)

    # =========================================================================
    # PAGE 1: COVER & EXECUTIVE OVERVIEW
    # =========================================================================
    story.append(Paragraph("SWAG REDRESSAL ECOSYSTEM", style_cover_title))
    story.append(Paragraph("Transforming Traditional Submit-and-Wait Portals into an Autonomous, Proactive, Multi-Agent Redressal Architecture", style_cover_sub))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#0F172A'), spaceAfter=14))

    meta_data = [
        [Paragraph("Challenge Directive", style_td_bold), Paragraph("HackFusion 2026 · SGGS Institute of Engineering & Technology, Nanded", style_td)],
        [Paragraph("System Paradigm", style_td_bold), Paragraph("Autonomous Multi-Agent Cognitive Orchestration with Deterministic Policy Gates", style_td)],
        [Paragraph("Language Intake", style_td_bold), Paragraph("Multimodal Voice & Text in Marathi, Hindi & English (Code-mixed colloquial)", style_td)],
        [Paragraph("Core Innovations", style_td_bold), Paragraph("Vector RAG Precedents · Spatio-Temporal Clustering · Predictive SLA Breach Alerting", style_td)],
        [Paragraph("Governance & Ethics", style_td_bold), Paragraph("Category Master Ground Truth · Sensitive Non-Auto-Close · Whistleblower Masking", style_td)],
        [Paragraph("Traceability & Logs", style_td_bold), Paragraph("Langfuse Full Chain-of-Thought Tracing · Mandatory AI_SYSTEM Audit Logging", style_td)],
    ]
    t_meta = Table(meta_data, colWidths=[130, 385])
    t_meta.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F8FAFC')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(t_meta)
    story.append(Spacer(1, 14))

    story.append(Paragraph("The Paradigm Shift: Traditional Portals vs. SWAG Ecosystem", style_h2))
    paradigm_data = [
        [Paragraph("Traditional Submit-and-Wait Portals", style_th), Paragraph("SWAG Agentic Redressal Ecosystem", style_th)],
        [
            Paragraph("• <b>Rigid Form Intake:</b> Rigid drop-downs fail to capture colloquial context, location nuances, and urgency.", style_td),
            Paragraph("• <b>Multilingual Voice/Text:</b> Natural intake in Marathi, Hindi, English; extracts structured payload before confirmation.", style_td)
        ],
        [
            Paragraph("• <b>Silent Duplicates:</b> Identical civic complaints choke department queues without cross-correlation.", style_td),
            Paragraph("• <b>Zero-Silent-Drop Incident Clustering:</b> Semantic + geo + time clustering links complaints into 1 work order with unique citizen IDs.", style_td)
        ],
        [
            Paragraph("• <b>Reactive Triage:</b> Overdue tickets only trigger attention days after SLA breaches have occurred.", style_td),
            Paragraph("• <b>Proactive Predictive Intelligence:</b> Flags high-risk breach probability before deadline expiration, alerting supervisors.", style_td)
        ],
        [
            Paragraph("• <b>Opaque Bureaucracy:</b> Citizens cannot dispute false closures; no auditable AI reasoning logs.", style_td),
            Paragraph("• <b>Closed-Loop Accountability:</b> Citizen dispute auto-reopens tickets; Langfuse traces every agent decision under AI_SYSTEM.", style_td)
        ]
    ]
    t_paradigm = Table(paradigm_data, colWidths=[255, 260])
    t_paradigm.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_paradigm)
    story.append(Spacer(1, 14))

    story.append(make_callout(
        "<b>Core Architecture Invariant:</b> The SWAG system separates generative cognitive parsing from institutional policy enforcement. Generative models (Gemini / Groq) parse human language and synthesize rationale, while deterministic policy engines strictly enforce Category Master rules, sensitive flags, and SLA configurations without risk of prompt injection."
    ))

    # =========================================================================
    # PAGE 2: LAYERED ARCHITECTURE SPECIFICATION
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("System Architecture & Tiered Execution Pipeline", style_h1))
    story.append(Paragraph("The platform is engineered as a decoupled, multi-tier agentic architecture operating across six discrete functional layers:", style_body))

    arch_layers = [
        [Paragraph("Pipeline Layer", style_th), Paragraph("Primary Architectural Components & Protocols", style_th)],
        [
            Paragraph("1. Interaction Tier", style_td_bold),
            Paragraph("Citizen Mobile PWA (16 screens, vertical scroll-snap, voice recorder) & Officer Web Command Center.", style_td)
        ],
        [
            Paragraph("2. Intake & Normalization", style_td_bold),
            Paragraph("Whisper STT, Devanagari normalizer, LLM schema extractor, Draft Card generator (DRF-YYYYMMDD-NNNN).", style_td)
        ],
        [
            Paragraph("3. Memory & RAG Tier", style_td_bold),
            Paragraph("Dense vector embeddings (ChromaDB / pgvector), hybrid BM25 + dense search, historical precedent synthesizer.", style_td)
        ],
        [
            Paragraph("4. Policy & Safety Perimeter", style_td_bold),
            Paragraph("Deterministic Category Master rule engine. Hard safety barriers: Sensitive Non-Auto-Close & Whistleblower Masking.", style_td)
        ],
        [
            Paragraph("5. Predictive Intelligence", style_td_bold),
            Paragraph("Historical duration baseline (P50/P75/P90), empirical hazard model P(Breach), proactive supervisor escalation alerts.", style_td)
        ],
        [
            Paragraph("6. Action & Observability", style_td_bold),
            Paragraph("Tool Gateway (allowlisted execution, idempotency, transactional outbox), mock backend, and Langfuse tracing.", style_td)
        ]
    ]
    t_layers = Table(arch_layers, colWidths=[130, 385])
    t_layers.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_layers)
    story.append(Spacer(1, 10))

    img_arch = r"D:\hackfusion 4\swag-explainer\public\assets\screenshots\architecture-diagram.png"
    story.append(add_scaled_image(img_arch, max_w=480, max_h=280))
    story.append(Paragraph("Figure 1.1: Comprehensive End-to-End SWAG Multi-Agent Orchestration Architecture", style_caption))

    # =========================================================================
    # PAGE 3: MASTER FLOW DIAGRAM
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Master Execution Sequence Flow", style_h1))
    story.append(Paragraph("Detailed lifecycle sequence tracing an inbound complaint from initial colloquial voice recording through multi-agent arbitration, deterministic policy gating, backend work order dispatch, and citizen closed-loop resolution:", style_body))
    
    img_mermaid = r"D:\hackfusion 4\swag-ui\mermaid-diagram (2).png"
    story.append(add_scaled_image(img_mermaid, max_w=470, max_h=630))
    story.append(Paragraph("Figure 1.2: End-to-End Grievance Redressal Event-Driven Sequence Architecture", style_caption))

    # =========================================================================
    # PAGE 4: AGENT 1 DETAILED ARCHITECTURE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Agent 01: Conversational Intake Agent (Voice + Text)", style_h1))
    story.append(Paragraph("<b>Primary Mission:</b> Accepts messy, unstructured, colloquial voice or text complaints in Marathi, Hindi, and English (including code-mixed Hinglish and colloquial Devanagari slang), translates/normalizes the input, extracts a structured payload, and forces a citizen confirmation gate before ticket creation.", style_body))

    img_agent1 = r"D:\hackfusion 4\agent 1\Agent 1_ Conversational Intake Workflow.png"
    story.append(add_scaled_image(img_agent1, max_w=480, max_h=230))
    story.append(Paragraph("Figure 2.1: Agent 1 Conversational Intake Pipeline & Citizen Confirmation Interface", style_caption))

    story.append(Paragraph("Technical Pipeline & Architectural Specifications:", style_h2))
    story.append(Paragraph("• <b>Audio Ingestion & Whisper STT:</b> Ingests live browser/app audio (.ogg/.wav), runs acoustic analysis, and produces verbatim transcript with word-level confidence.", style_bullet))
    story.append(Paragraph("• <b>Devanagari Normalizer:</b> Handles transliteration (Romanized Marathi/Hindi to native Devanagari) and slang mapping (e.g., 'khadde', 'kachra', 'g घाण वास').", style_bullet))
    story.append(Paragraph("• <b>LLM Schema Extraction:</b> Zero-shot extraction using Gemini 2.5 Flash / Groq LLaMA-3.3-70B. Extracts: Category, Subcategory, Location/Landmark, Urgency (Low/Med/High/Emergency), and Missing Details.", style_bullet))
    story.append(Paragraph("• <b>Citizen Confirmation Gate:</b> Output is strictly a <i>Draft Card</i> (<code>DRF-YYYYMMDD-NNNN</code>). Nothing becomes a ticket (<code>GRV-...</code>) until the citizen taps <b>Confirm</b>. Modifications loop iteratively (v1 → v2).", style_bullet))

    story.append(Paragraph("Intake Structured Output Contract (JSON):", style_h3))
    json_intake = "{\n  \"draft_id\": \"DRF-20261110-0042\", \"language\": \"mr\", \"confidence\": 0.94,\n  \"category\": \"Roads & Traffic\", \"subcategory\": \"Potholes & Damage\",\n  \"location\": \"Vishnupuri, near Gate No. 2, Ward 4\", \"urgency\": \"HIGH\",\n  \"description\": \"Deep potholes causing two-wheelers to slip at night.\",\n  \"missing_details\": [\"Exact house/pole number near Gate 2\"],\n  \"status\": \"AWAITING_CITIZEN_CONFIRMATION\"\n}"
    story.append(Paragraph(f"<pre>{json_intake}</pre>", style_mono))

    # =========================================================================
    # PAGE 5: AGENT 2 DETAILED ARCHITECTURE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Agent 02: Safety & Policy Enforcement Gatekeeper", style_h1))
    story.append(Paragraph("<b>Primary Mission:</b> Serves as the institutional compliance gatekeeper. Enforces the provided <b>Grievance Category Master Sheet</b> as absolute ground truth. Evaluates policy flags (Sensitive, Identity-Hiding) and confidence thresholds to determine triage pathways.", style_body))

    img_agent2 = r"D:\hackfusion 4\agent 2\Safety & Policy Command Center.png"
    story.append(add_scaled_image(img_agent2, max_w=480, max_h=230))
    story.append(Paragraph("Figure 2.2: Agent 2 Policy Engine Command Center & Human Review Queue", style_caption))

    story.append(Paragraph("Deterministic Policy Rule Engine (Hard-Coded Invariants):", style_h2))
    policy_rules = [
        [Paragraph("Rule ID", style_th), Paragraph("Invariant Condition", style_th), Paragraph("Enforced System Behavior", style_th)],
        [
            Paragraph("R-01", style_td_bold),
            Paragraph("Sensitive == TRUE", style_td_bold),
            Paragraph("<b>CRITICAL HARD STOP:</b> Ticket can NEVER be auto-closed. Permanently locked to Human Review Queue. AI auto-resolution disabled.", style_td)
        ],
        [
            Paragraph("R-02", style_td_bold),
            Paragraph("Identity_Hiding == TRUE", style_td_bold),
            Paragraph("Citizen PII (name, phone, IP) scrubbed and replaced with anonymous vault hash (<code>ANON-CITIZEN-XXXX</code>). Hidden in all public logs.", style_td)
        ],
        [
            Paragraph("R-03", style_td_bold),
            Paragraph("Category Master Authority", style_td),
            Paragraph("Department, SLA, and default assignee are strictly derived from Master Sheet. LLM cannot modify or override.", style_td)
        ],
        [
            Paragraph("R-04", style_td_bold),
            Paragraph("No Automated Rejections", style_td),
            Paragraph("AI is strictly forbidden from rejecting complaints or determining legal liability. Only human officers hold rejection authority.", style_td)
        ],
        [
            Paragraph("R-05", style_td_bold),
            Paragraph("Confidence < 0.70", style_td),
            Paragraph("Low-confidence tickets automatically route to Supervisor Disambiguation Queue.", style_td)
        ]
    ]
    t_policy = Table(policy_rules, colWidths=[55, 140, 320])
    t_policy.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_policy)
    story.append(Spacer(1, 8))

    story.append(make_callout(
        "<b>Fail-Safe Protocol:</b> If the LLM service experiences a timeout or malformed JSON output, the policy engine fails safe to <code>HUMAN_REVIEW</code>, preventing unrouted or improperly resolved tickets."
    ))

    # =========================================================================
    # PAGE 6: AGENT 3 DETAILED ARCHITECTURE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Agent 03: Case Memory (RAG) Vector Retrieval Agent", style_h1))
    story.append(Paragraph("<b>Primary Mission:</b> Maintains long-term episodic memory by indexing the Mock Grievance History and newly resolved tickets into a dense vector store. Retrieves top-$k$ relevant precedents as supporting evidence, not autonomous decisions.", style_body))

    img_agent3 = r"D:\hackfusion 4\agent 3\Case Memory RAG Evidence Command Center.png"
    story.append(add_scaled_image(img_agent3, max_w=480, max_h=230))
    story.append(Paragraph("Figure 2.3: Agent 3 Vector Case Memory Retrieval & Precedent Evidence Dossier", style_caption))

    story.append(Paragraph("Vector Architecture & Retrieval Pipeline:", style_h2))
    story.append(Paragraph("• <b>Dense Semantic Embeddings:</b> Ingests grievance text, strips PII, and generates 1536-dim vector embeddings (text-embedding-3-small / bge-large-en).", style_bullet))
    story.append(Paragraph("• <b>Multimodal Evidence Indexing:</b> User-uploaded damage photos are processed via multimodal captioning to extract physical severity features before vector storage.", style_bullet))
    story.append(Paragraph("• <b>Hybrid Retrieval Engine:</b> Combines Cosine Similarity Search in ChromaDB/pgvector with BM25 keyword matching (filtering by Ward, Department, and Subcategory).", style_bullet))
    story.append(Paragraph("• <b>Explainable Evidence Rationale:</b> Formulates structured precedent briefs showing matched Case IDs, past resolution duration, citizen feedback score, and recommended field actions.", style_bullet))

    story.append(Paragraph("Precedent Evidence Payload Contract (JSON):", style_h3))
    json_rag = "{\n  \"ticket_id\": \"GRV-20261110-0118\", \"top_k\": 2,\n  \"precedents\": [\n    {\"case_id\": \"HIST-0891\", \"similarity\": 0.894, \"sla_days\": 4, \"resolution\": \"Cold-mix asphalt patch by PWD Unit 3\"},\n    {\"case_id\": \"HIST-0312\", \"similarity\": 0.852, \"sla_days\": 6, \"resolution\": \"Bitumen topping laid after WBM compaction\"}\n  ],\n  \"avg_resolution_days\": 5.0, \"disclaimer\": \"EVIDENCE ONLY: Supporting context for human/policy review.\"\n}"
    story.append(Paragraph(f"<pre>{json_rag}</pre>", style_mono))

    # =========================================================================
    # PAGE 7: AGENT 4 DETAILED ARCHITECTURE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Agent 04: Duplicate Detection & Incident Clustering", style_h1))
    story.append(Paragraph("<b>Primary Mission:</b> Eliminates queue congestion during localized civic failures (burst water main, power blackout, sewer blockage). Consolidates related reports into single Master Incidents (<code>INC-...</code>) without merging or dropping tickets.", style_body))

    img_agent4 = r"D:\hackfusion 4\agent 4\Duplicate Detection Command Center Dashboard.png"
    story.append(add_scaled_image(img_agent4, max_w=480, max_h=230))
    story.append(Paragraph("Figure 2.4: Agent 4 Duplicate Incident Clustering Command Center & Fan-Out Ledger", style_caption))

    story.append(Paragraph("Multi-Factor Spatio-Temporal-Semantic Mathematical Model:", style_h2))
    story.append(Paragraph("Clustering affinity is determined by the composite similarity function: <br/>"
                           "<b>S<sub>composite</sub> = (w<sub>sem</sub> · S<sub>sem</sub>) + (w<sub>geo</sub> · S<sub>geo</sub>) + (w<sub>temp</sub> · S<sub>temp</sub>)</b>", style_body))
    story.append(Paragraph("• <b>Semantic Similarity (w<sub>sem</sub> = 0.50):</b> Cosine similarity between inbound vector and active incident root vector.", style_bullet))
    story.append(Paragraph("• <b>Spatial Proximity (w<sub>geo</sub> = 0.35):</b> Haversine distance decay function: <code>exp(-d_meters / 500)</code>.", style_bullet))
    story.append(Paragraph("• <b>Temporal Proximity (w<sub>temp</sub> = 0.15):</b> Time window exponential decay: <code>exp(-delta_hours / 48)</code>.", style_bullet))
    story.append(Paragraph("• <b>Clustering Threshold:</b> If <code>S_composite >= 0.82</code>, ticket is linked to the existing Incident.", style_bullet))

    story.append(Paragraph("The Non-Negotiable Zero-Silent-Drops Invariant:", style_h2))
    story.append(make_callout(
        "<b>Rule D-01 (Never Merge, Never Delete):</b> In SWAG, duplicate detection creates a <i>linkage</i>, not a merge. Each citizen maintains their own distinct tracking ID (<code>GRV-...</code>), their own independent status timeline, and receives individual push/SMS updates via the fan-out notification engine. If a work order resolves the incident, all linked tickets update simultaneously."
    ))

    # =========================================================================
    # PAGE 8: AGENT 5 DETAILED ARCHITECTURE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Agent 05: Predictive SLA & Recurrence Escalation Engine", style_h1))
    story.append(Paragraph("<b>Primary Mission:</b> Operates as an autonomous early-warning radar. Evaluates historical resolution distributions against configured SLAs to forecast SLA breaches and chronic recurrence, issuing pre-emptive escalations before deadlines expire.", style_body))

    img_agent5 = r"D:\hackfusion 4\agent 5\Predictive Intelligence Command Center Dashboard.png"
    story.append(add_scaled_image(img_agent5, max_w=480, max_h=230))
    story.append(Paragraph("Figure 2.5: Agent 5 Predictive Intelligence SLA Risk Matrix & Early Warning Dashboard", style_caption))

    story.append(Paragraph("Empirical Hazard Forecasting & Alert Triggers:", style_h2))
    story.append(Paragraph("• <b>Division of Labor:</b> Deterministic Python/SQL computes the statistical baseline (median, P75, P90, breach rate). The LLM synthesizes natural-language bottleneck explanations without altering statistical figures.", style_bullet))
    story.append(Paragraph("• <b>Hazard Probability Formula:</b> Evaluates elapsed time ratio, active ward queue congestion, and weather/monsoon severity multipliers to compute <code>P(Breach)</code>.", style_bullet))

    sla_stages = [
        [Paragraph("Escalation Tier", style_th), Paragraph("Risk Threshold", style_th), Paragraph("Autonomous Escalation Action", style_th)],
        [
            Paragraph("Stage 1: Warning", style_td_bold),
            Paragraph("P(Breach) ≥ 0.65 & Elapsed ≥ 50%", style_td),
            Paragraph("Flagged yellow in Command Center. Automated notice to Department Assignee to expedite materials.", style_td)
        ],
        [
            Paragraph("Stage 2: Critical", style_td_bold),
            Paragraph("P(Breach) ≥ 0.80 & Elapsed ≥ 70%", style_td_bold),
            Paragraph("Red Alert dispatched to Executive Engineer. Pre-emptive resource reallocation recommendation generated.", style_td)
        ],
        [
            Paragraph("Chronic Recurrence", style_td_bold),
            Paragraph("≥ 3 reports in 200m zone within 30 days", style_td),
            Paragraph("Tagged as <code>CHRONIC_SYSTEMIC_FAILURE</code>. Escalated to Municipal Commissioner oversight.", style_td)
        ]
    ]
    t_sla = Table(sla_stages, colWidths=[110, 145, 260])
    t_sla.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_sla)

    # =========================================================================
    # PAGE 9: AGENT 6 DETAILED ARCHITECTURE
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Agent 06: Autonomous Action & Tool Execution Gateway", style_h1))
    story.append(Paragraph("<b>Primary Mission:</b> Executes real-world backend mutations, departmental work orders, external webhook dispatches, and omnichannel citizen communications through a secured Tool Execution Gateway with transactional outbox guarantees.", style_body))

    img_agent6 = r"D:\hackfusion 4\agent 6\Agent 6 Action Command Center.png"
    story.append(add_scaled_image(img_agent6, max_w=480, max_h=230))
    story.append(Paragraph("Figure 2.6: Agent 6 Tool Execution Gateway & Automated Webhook/Notification Dispatcher", style_caption))

    story.append(Paragraph("Tool Execution Perimeter & Registry Architecture:", style_h2))
    story.append(Paragraph("• <b>Single Choke Point:</b> Agents cannot make raw SQL queries or direct HTTP requests. All mutations pass through the validated <code>ToolGateway</code> class.", style_bullet))
    story.append(Paragraph("• <b>Allowlisted Tool Schemas:</b> Strict Pydantic parameter validation for: <code>update_ticket_status</code>, <code>assign_department_officer</code>, <code>dispatch_webhook</code>, <code>send_citizen_notification</code>, and <code>create_work_order</code>.", style_bullet))
    story.append(Paragraph("• <b>Transactional Outbox Pattern:</b> Webhook and SMS events are written atomically to an outbox table in PostgreSQL. Background workers dispatch with exponential backoff and Dead-Letter Queue (DLQ) recovery.", style_bullet))
    story.append(Paragraph("• <b>Mandatory AI_SYSTEM Logging:</b> Every mutation records model name, confidence score, timestamp, and natural-language reasoning.", style_bullet))

    story.append(Paragraph("Mandatory AI_SYSTEM Audit Actor Specification:", style_h3))
    json_audit = "{\n  \"actor\": \"AI_SYSTEM\",\n  \"model\": \"gemini-2.5-flash\",\n  \"confidence\": 0.942,\n  \"timestamp\": \"2026-11-10T08:30:17.840Z\",\n  \"tool_executed\": \"assign_department_officer\",\n  \"reasoning\": \"CAT-014 non-sensitive pothole verified. Auto-routed to PWD Ward 4 field dispatch.\"\n}"
    story.append(Paragraph(f"<pre>{json_audit}</pre>", style_mono))

    # =========================================================================
    # PAGE 10: DATA ASSETS & BACKEND SPECIFICATIONS
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Data Assets & Mock Backend Architecture", style_h1))
    story.append(Paragraph("Because no external CMS is provided, SWAG bundles a high-performance FastAPI mock backend serving the three core datasets specified in the HackFusion directive:", style_body))

    data_assets = [
        [Paragraph("Data Asset", style_th), Paragraph("Entity Schema & Attributes", style_th), Paragraph("Operational Role in Pipeline", style_th)],
        [
            Paragraph("Asset #1:<br/>Grievance Category Master", style_td_bold),
            Paragraph("<code>category_id, category_name, subcategory, department_id, default_assignee, sla_days, is_sensitive, is_identity_hiding</code>", style_mono),
            Paragraph("<b>Ground Truth Gate:</b> Dictates routing, SLA duration, and safety barriers. Sensitive rows permanently block auto-closure.", style_td)
        ],
        [
            Paragraph("Asset #2:<br/>Mock Grievance History", style_td_bold),
            Paragraph("<code>history_id, raw_complaint, category, ward, submitted_at, resolved_at, duration_days, resolution_text, citizen_rating</code>", style_mono),
            Paragraph("<b>RAG & Statistics:</b> Dense vector search for precedent evidence (Agent 3) + duration baseline distribution for breach prediction (Agent 5).", style_td)
        ],
        [
            Paragraph("Asset #3:<br/>Department Directory", style_td_bold),
            Paragraph("<code>department_id, name, ward_jurisdiction, nodal_officer, webhook_endpoint, notification_channels, active_crew_count</code>", style_mono),
            Paragraph("<b>Dispatch & Webhooks:</b> Governs work order dispatch, officer contact routing, and external webhook integrations.", style_td)
        ]
    ]
    t_data = Table(data_assets, colWidths=[110, 225, 180])
    t_data.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4.5),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_data)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Mock Backend REST API Endpoints (FastAPI):", style_h2))
    api_data = [
        [Paragraph("Method & Endpoint", style_th), Paragraph("Payload / Parameters", style_th), Paragraph("Description & Actor Audit", style_th)],
        [Paragraph("GET /api/v1/categories", style_mono), Paragraph("None (Cached in memory)", style_td), Paragraph("Returns full Category Master ground truth sheet.", style_td)],
        [Paragraph("POST /api/v1/grievances/draft", style_mono), Paragraph("Transcript, Audio URL, Lang", style_td), Paragraph("Agent 1 creates preliminary Draft Card (DRF-...).", style_td)],
        [Paragraph("POST /api/v1/grievances/confirm", style_mono), Paragraph("draft_id, citizen_modifications", style_td), Paragraph("Citizen confirmation gate; creates permanent GRV ticket.", style_td)],
        [Paragraph("POST /api/v1/grievances/dispute", style_mono), Paragraph("ticket_id, reason, counter_photo", style_td), Paragraph("Citizen dispute loop; reopens ticket, bumps priority.", style_td)],
        [Paragraph("GET /api/v1/predictive/risks", style_mono), Paragraph("ward_id, threshold=0.65", style_td), Paragraph("Returns all active tickets at risk of SLA breach.", style_td)]
    ]
    t_api = Table(api_data, colWidths=[150, 160, 205])
    t_api.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_api)

    # =========================================================================
    # PAGE 11: OBSERVABILITY, AI_SYSTEM LOGGING & RESPONSIBLE AI
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Observability & Responsible AI Directives", style_h1))
    story.append(Paragraph("Under HackFusion directives, <i>traceability is non-negotiable</i>. Every autonomous step, inter-agent communication, and policy evaluation is instrumented via Langfuse telemetry and logged under the reserved <code>AI_SYSTEM</code> actor.", style_body))

    story.append(Paragraph("Langfuse Trace Pipeline & Chain-of-Thought Spans:", style_h2))
    traces = [
        [Paragraph("Span Name", style_th), Paragraph("Input Data", style_th), Paragraph("Output & Reasoning", style_th), Paragraph("Confidence", style_th)],
        [
            Paragraph("span.intake.stt_normalize", style_mono),
            Paragraph("Raw audio ogg stream (MR)", style_td),
            Paragraph("Verbatim transcript + Devanagari translation.", style_td),
            Paragraph("0.94", style_td_bold)
        ],
        [
            Paragraph("span.memory.rag_retrieve", style_mono),
            Paragraph("Clean complaint text vector", style_td),
            Paragraph("Retrieved 3 historical precedents from ChromaDB.", style_td),
            Paragraph("0.89", style_td_bold)
        ],
        [
            Paragraph("span.policy.master_gate", style_mono),
            Paragraph("Ticket GRV-0118 + CAT-014", style_td),
            Paragraph("Sensitive=0, Identity=0. Decision: AUTO_ROUTE.", style_td),
            Paragraph("0.95", style_td_bold)
        ],
        [
            Paragraph("span.action.dispatch_workorder", style_mono),
            Paragraph("Assignee OFF-PWD-042", style_td),
            Paragraph("Webhook dispatched to PWD portal; SMS sent.", style_td),
            Paragraph("1.00", style_td_bold)
        ]
    ]
    t_traces = Table(traces, colWidths=[140, 130, 195, 50])
    t_traces.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_traces)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Responsible AI Hard Directives (Ethical Guardrails):", style_h2))
    story.append(Paragraph("• <b>Critical Rule 01 (No Automated Rejections):</b> AI cannot reject a grievance, close a sensitive case, or decide legal liability. Only human officers have rejection authority.", style_bullet))
    story.append(Paragraph("• <b>Critical Rule 02 (Sensitive Cases Never Auto-Closed):</b> Even if confidence is 1.0, sensitive cases must undergo human verification before closure.", style_bullet))
    story.append(Paragraph("• <b>Critical Rule 03 (Unverified AI Output Labeling):</b> All AI drafts and synthesized summaries are explicitly marked as <i>'Draft by AI — Verify details'</i>.", style_bullet))
    story.append(Paragraph("• <b>Critical Rule 04 (Equitable Priority Invariant):</b> Complaint cluster size is displayed for context but NEVER used to deprioritize isolated individual complaints from rural or marginalized wards.", style_bullet))

    # =========================================================================
    # PAGE 12: WORKFLOW EXAMPLE 1 (WATER CONTAMINATION)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Workflow Solution Example 1: Multilingual Colloquial Intake to Resolution", style_h1))
    story.append(Paragraph("<b>Scenario:</b> A resident of Ward 12 (Shivajinagar, Nanded) discovers tap water flowing with yellow tint and bad odor, sickening children. The citizen submits a voice note in colloquial Marathi.", style_body))

    story.append(Paragraph("Step-by-Step System Execution Sequence:", style_h2))
    wf1_steps = [
        [Paragraph("Step & Agent", style_th), Paragraph("Operational Action & Telemetry", style_th), Paragraph("Data Output / State Mutation", style_th)],
        [
            Paragraph("1. Citizen Voice Intake<br/>(Agent 01)", style_td_bold),
            Paragraph("Whisper STT transcribes Marathi audio: <i>'आमच्या नळाला गढूळ आणि पिवळं पाणी येतंय, घाण वास येतोय. दोन मुलं आजारी पडली आहेत.'</i>", style_td),
            Paragraph("Transcript generated. Translation: <i>'Muddy, yellow water with foul smell. Two children fell sick.'</i>", style_td)
        ],
        [
            Paragraph("2. Draft Synthesis & Confirmation Gate", style_td_bold),
            Paragraph("Agent 1 extracts Category: <i>Water Supply > Contamination</i>, Urgency: <i>HIGH</i>. Draft Card generated.", style_td),
            Paragraph("Draft <code>DRF-20261110-0077</code> displayed. Citizen clicks <b>[Confirm]</b>. Converted to <code>GRV-20261110-0231</code>.", style_td)
        ],
        [
            Paragraph("3. Vector RAG Retrieval<br/>(Agent 03)", style_td_bold),
            Paragraph("ChromaDB vector search retrieves 2 past cases of pipe corrosion in Shivajinagar (HIST-0112, HIST-0541).", style_td),
            Paragraph("Precedent synthesis: Average resolution 3 days via valve chamber flushing and PVC line repair.", style_td)
        ],
        [
            Paragraph("4. Duplicate Clustering<br/>(Agent 04)", style_td_bold),
            Paragraph("Composite score S<sub>comp</sub> = 0.921 against report submitted 45 mins earlier from Lane 4.", style_td),
            Paragraph("Links ticket to Incident <code>INC-20261110-0019</code>. Dispatches 1 combined repair crew; preserves citizen ID.", style_td)
        ],
        [
            Paragraph("5. Policy Gating<br/>(Agent 02)", style_td_bold),
            Paragraph("Category Master lookup CAT-041: Sensitive=0, Identity_Hiding=0. Confidence 0.952.", style_td),
            Paragraph("Decision: <b>AUTO_ROUTE</b> to Water Supply Dept (Assignee: Eng. Deshmukh).", style_td)
        ],
        [
            Paragraph("6. Action Dispatch<br/>(Agent 06)", style_td_bold),
            Paragraph("Tool Gateway updates DB to <code>ASSIGNED</code>, fires SCADA webhook, and sends Marathi WhatsApp alert.", style_td),
            Paragraph("WhatsApp delivered: <i>'आपली तक्रार नोंदवली आहे. पाणीपुरवठा विभाग घटनास्थळी पाठवला आहे.'</i>", style_td)
        ],
        [
            Paragraph("7. Field Resolution & Citizen Feedback", style_td_bold),
            Paragraph("Municipal crew flushes line. Citizen receives resolution prompt: <i>'Did this solve your problem?'</i>", style_td),
            Paragraph("Citizen clicks <b>[Confirm Resolution: 5 Stars]</b>. Ticket closed successfully.", style_td)
        ]
    ]
    t_wf1 = Table(wf1_steps, colWidths=[115, 220, 180])
    t_wf1.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_wf1)

    # =========================================================================
    # PAGE 13: WORKFLOW EXAMPLE 2 (SENSITIVE HARASSMENT)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Workflow Solution Example 2: Sensitive & Whistleblower Identity Protection", style_h1))
    story.append(Paragraph("<b>Scenario:</b> A first-year college student experiences verbal intimidation and physical ragging in the campus hostel block. Terrified of reprisal, the student lodges a complaint requesting absolute anonymity.", style_body))

    story.append(Paragraph("Step-by-Step System Execution Sequence:", style_h2))
    wf2_steps = [
        [Paragraph("Step & Agent", style_th), Paragraph("Operational Action & Telemetry", style_th), Paragraph("Data Output / State Mutation", style_th)],
        [
            Paragraph("1. Sensitive Intake<br/>(Agent 01)", style_td_bold),
            Paragraph("Student inputs text: <i>'Hostel B madhe ratri 3rd year che mul ragging kartat. Nav konalach deu naka.'</i>", style_td),
            Paragraph("Agent 1 flags <code>is_possibly_sensitive: true</code>. Draft displays prominent Identity Protection Badge.", style_td)
        ],
        [
            Paragraph("2. Citizen Confirmation Gate", style_td_bold),
            Paragraph("Student reviews Draft Card. Reads: <i>'Your contact details will be permanently masked from public boards.'</i>", style_td),
            Paragraph("Student taps <b>[Confirm Draft]</b>. Ticket generated: <code>GRV-20261110-0304</code>.", style_td)
        ],
        [
            Paragraph("3. Policy Guard Hard Gate<br/>(Agent 02)", style_td_bold),
            Paragraph("Matches Category Master CAT-001 (Ragging / Harassment). Flags: <b>Sensitive=TRUE, Identity_Hiding=TRUE</b>.", style_td),
            Paragraph("<b>CRITICAL HARD RULE R-01 TRIGGERED:</b> Auto-resolve is permanently forbidden. AI closure locked out.", style_td)
        ],
        [
            Paragraph("4. Whistleblower PII Scrubbing", style_td_bold),
            Paragraph("Rule R-02 executes: Student name replaced with <code>ANON-STUDENT-9912</code>. Contact details encrypted in vault.", style_td),
            Paragraph("GPS coordinates coarsened to generic campus perimeter; precise hostel room hidden.", style_td)
        ],
        [
            Paragraph("5. Restricted Queue Routing<br/>(Agent 02 & 06)", style_td_bold),
            Paragraph("Ticket completely hidden from standard staff dashboard. Routed strictly to Proctorial Safety Cell.", style_td),
            Paragraph("Decision: <b>HUMAN_REVIEW_RESTRICTED</b>. Encrypted alert sent to Proctorial Board.", style_td)
        ],
        [
            Paragraph("6. Audit Logging & Human Redressal", style_td_bold),
            Paragraph("Audit log records: <code>actor: 'AI_SYSTEM', model: 'gemini-2.5-flash', reasoning: 'CAT-001 sensitive flags enforced.'</code>", style_td),
            Paragraph("Proctorial Board conducts discreet hearing; disciplinary action taken. Case resolved manually.", style_td)
        ]
    ]
    t_wf2 = Table(wf2_steps, colWidths=[115, 220, 180])
    t_wf2.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_wf2)
    story.append(Spacer(1, 10))

    story.append(make_callout(
        "<b>Institutional Integrity Guarantee:</b> Under no circumstances will the system allow an AI prompt, API parameter, or administrative override to auto-close a ticket tagged Sensitive in the Category Master. This satisfies HackFusion Critical Directive F."
    ))

    # =========================================================================
    # PAGE 14: WORKFLOW EXAMPLE 3 (DUPLICATE CLUSTERING)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Workflow Solution Example 3: Duplicate Incident Clustering & Fan-Out", style_h1))
    story.append(Paragraph("<b>Scenario:</b> Severe monsoon winds snap an 11kV live electrical cable onto Main Road Sector 4 near a petrol pump. Within 45 minutes, four independent citizens report the emergency in English, Marathi, and Hindi.", style_body))

    story.append(Paragraph("Step-by-Step Multi-Citizen Incident Consolidation:", style_h2))
    wf3_steps = [
        [Paragraph("Time & Inbound Report", style_th), Paragraph("Clustering Affinity Evaluation", style_th), Paragraph("System Action & Zero-Silent-Drop Status", style_th)],
        [
            Paragraph("09:00 AM<br/>GRV-0401 (Citizen 1, EN)", style_td_bold),
            Paragraph("Initial report of live wire sparking on road.", style_td),
            Paragraph("Initializes Master Incident <code>INC-20261110-0088</code>. Dispatches MSEDCL Emergency Work Order.", style_td)
        ],
        [
            Paragraph("09:12 AM<br/>GRV-0402 (Citizen 2, MR)", style_td_bold),
            Paragraph("Marathi: <i>'विजेची तार तुटून पडली आहे'</i>.<br/>S<sub>composite</sub> = 0.931 (Passed threshold 0.82).", style_td),
            Paragraph("<b>Linked to INC-0088.</b> Citizen 2 receives unique ID and Marathi SMS confirmation.", style_td)
        ],
        [
            Paragraph("09:28 AM<br/>GRV-0403 (Citizen 3, HI)", style_td_bold),
            Paragraph("Hindi: <i>'पेट्रोल पंप के पास बिजली तार गिरा है'</i>.<br/>S<sub>composite</sub> = 0.915.", style_td),
            Paragraph("<b>Linked to INC-0088.</b> Zero silent drops: Citizen 3 tracked independently.", style_td)
        ],
        [
            Paragraph("09:41 AM<br/>GRV-0404 (Citizen 4, EN)", style_td_bold),
            Paragraph("English: <i>'Snapped live wire near fuel station'</i>.<br/>S<sub>composite</sub> = 0.962.", style_td),
            Paragraph("<b>Linked to INC-0088.</b> Total 4 linked tickets; exactly 1 field crew dispatched.", style_td)
        ],
        [
            Paragraph("10:15 AM<br/>Synchronized Fan-Out", style_td_bold),
            Paragraph("MSEDCL squad isolates feeder circuit and begins restringing wire.", style_td),
            Paragraph("<b>Fan-Out Engine dispatches 4 synchronized updates</b> in EN, MR, and HI to all 4 citizens.", style_td)
        ]
    ]
    t_wf3 = Table(wf3_steps, colWidths=[115, 185, 215])
    t_wf3.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_wf3)

    # =========================================================================
    # PAGE 15: WORKFLOW EXAMPLES 4 & 5 (SLA ESCALATION & DISPUTE LOOP)
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("Workflow Solution Examples 4 & 5: Proactive SLA Alerts & Dispute Loop", style_h1))
    
    story.append(Paragraph("Workflow Example 4: Proactive SLA Breach Escalation (Underground Sewer Blockage)", style_h2))
    story.append(Paragraph("A commercial market association lodges complaint <code>GRV-0512</code> for an underground sewer overflow (SLA: 5 days / 120 hrs).", style_body))
    story.append(Paragraph("• <b>Hour 48 Background Evaluation:</b> Agent 5 scans active tickets. Finds historical median resolution in Ward 8 is 94 hours with a 64% monsoon delay rate.", style_bullet))
    story.append(Paragraph("• <b>Hazard Computation:</b> Evaluates queue congestion and machine downtime: <code>P(Breach) = 0.912 (91.2%)</code>.", style_bullet))
    story.append(Paragraph("• <b>Autonomous Stage 2 Escalation:</b> Because P(Breach) > 0.80 at 40% elapsed time, Agent 5 dispatches an automated escalation alert to the Executive Engineer 72 hours *before* deadline expiration.", style_bullet))
    story.append(Paragraph("• <b>Outcome:</b> Executive Engineer reallocates suction truck from Ward 2. Work finished at Hour 77 (43 hours before SLA breach), avoiding civic disruption.", style_bullet))

    story.append(Spacer(1, 10))
    story.append(Paragraph("Workflow Example 5: Citizen Dispute & Automated Reopen Closed-Loop Workflow", style_h2))
    story.append(Paragraph("A road repair contractor visits a pothole complaint site (<code>GRV-0619</code>), dumps uncompacted loose gravel, marks the ticket 'RESOLVED', and uploads a photo.", style_body))

    dispute_steps = [
        [Paragraph("Phase", style_th), Paragraph("Citizen Action & Trigger", style_th), Paragraph("Automated System Closed-Loop Reaction", style_th)],
        [
            Paragraph("1. Resolution Verification", style_td_bold),
            Paragraph("Citizen receives app prompt: <i>'Grievance marked resolved. Did this fix the issue?'</i>", style_td),
            Paragraph("Citizen inspects road, finds loose gravel causing bike skids, clicks <b>[Dispute Resolution]</b>.", style_td)
        ],
        [
            Paragraph("2. Closed-Loop Reopen Trigger", style_td_bold),
            Paragraph("Citizen uploads photo of loose gravel and enters reason: <i>'No asphalt laid, bikes slipping.'</i>", style_td),
            Paragraph("Agent 6 intercepts dispute webhook. <b>Hard Rule R-06 enforced: Disputed tickets cannot be auto-resolved.</b>", style_td)
        ],
        [
            Paragraph("3. Priority Escalation & Re-Audit", style_td_bold),
            Paragraph("Ticket status transitions to <code>REOPENED_DISPUTED</code>.", style_td),
            Paragraph("Priority escalated to <b>CRITICAL_LEVEL_2</b>. Reassigned to Senior Quality Inspection Auditor.", style_td)
        ],
        [
            Paragraph("4. Enforcement & Closure", style_td_bold),
            Paragraph("Auditor inspects site, fines contractor, and enforces 24-hr hot-mix asphalt compaction.", style_td),
            Paragraph("Citizen re-inspects completed asphalt and rates resolution 5 stars. Full trace logged in Langfuse.", style_td)
        ]
    ]
    t_dispute = Table(dispute_steps, colWidths=[110, 205, 200])
    t_dispute.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_dispute)

    # =========================================================================
    # PAGE 16: HACKFUSION EVALUATION RUBRIC & VERIFICATION MATRIX
    # =========================================================================
    story.append(PageBreak())
    story.append(Paragraph("HackFusion 2026 Evaluation Rubric & Submission Matrix", style_h1))
    story.append(Paragraph("The SWAG architecture directly addresses all criteria of the official HackFusion evaluation rubric (100% Total XP):", style_body))

    rubric_data = [
        [Paragraph("Evaluation Criterion", style_th), Paragraph("XP Weight", style_th), Paragraph("Architectural Proof & Implementation Invariant", style_th)],
        [
            Paragraph("01. Problem Understanding & User Experience", style_td_bold),
            Paragraph("20%", style_td_bold),
            Paragraph("Deeply resolves legacy delays, Devanagari language barriers, duplicate choking, and lack of citizen dispute mechanisms via 16-screen mobile interface.", style_td)
        ],
        [
            Paragraph("02. Technical Quality & Agentic Architecture", style_td_bold),
            Paragraph("20%", style_td_bold),
            Paragraph("Full 6-agent cooperative orchestration with deterministic fallback, transactional outbox, and FastAPI mock backend hosting all 3 data assets.", style_td)
        ],
        [
            Paragraph("03. Innovation and Appropriate AI Use", style_td_bold),
            Paragraph("15%", style_td_bold),
            Paragraph("Precedent Vector RAG, proactive SLA breach forecasting before deadline breach, and multi-factor spatio-temporal incident clustering.", style_td)
        ],
        [
            Paragraph("04. Feasibility and Integration Potential", style_td_bold),
            Paragraph("15%", style_td_bold),
            Paragraph("Mock webhook dispatch (n8n/Zapier), standard REST endpoints, and omnichannel citizen notifications (WhatsApp, SMS, Email).", style_td)
        ],
        [
            Paragraph("05. Security, Privacy & Responsible AI", style_td_bold),
            Paragraph("10%", style_td_bold),
            Paragraph("Whistleblower identity masking, strict non-auto-close rule for sensitive cases, equitable priority scoring independent of group size.", style_td)
        ],
        [
            Paragraph("06. Accessibility and Inclusion", style_td_bold),
            Paragraph("10%", style_td_bold),
            Paragraph("Conversational voice intake in Marathi, Hindi, and English; large tap targets, high-contrast mobile UI with Devanagari typography.", style_td)
        ],
        [
            Paragraph("07. Observability and Traceability", style_td_bold),
            Paragraph("10%", style_td_bold),
            Paragraph("Langfuse telemetry, step-by-step Chain-of-Thought logs, public trace dashboard links, and mandatory AI_SYSTEM actor logging.", style_td)
        ],
        [
            Paragraph("TOTAL SCORE", style_th),
            Paragraph("100% XP", style_th),
            Paragraph("Complete 100% End-to-End Brief Compliance", style_th)
        ]
    ]
    t_rubric = Table(rubric_data, colWidths=[130, 60, 325])
    t_rubric.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
        ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#0F172A')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#CBD5E1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#E2E8F0')),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(t_rubric)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Mandatory Demo Walkthrough Verification Scenarios:", style_h2))
    story.append(Paragraph("✔ <b>Scenario 1 (Routine Auto-Route):</b> Citizen reports road pothole in Marathi via voice → structured draft confirmed → Vector RAG retrieves 3 past cases → Category Master validates non-sensitive → auto-routed to PWD.", style_bullet))
    story.append(Paragraph("✔ <b>Scenario 2 (Sensitive Human Review):</b> Student reports hostel ragging → Policy Agent detects Sensitive & Identity-Hiding flags → AI auto-close permanently disabled → citizen PII redacted → routed to Proctorial Board.", style_bullet))
    story.append(Paragraph("✔ <b>Scenario 3 (Duplicate Clustering & SLA Escalation):</b> Multiple citizens report snapped 11kV wire → Agent 4 clusters into Root Incident without merging citizen IDs → Agent 5 flags velocity delay → proactive escalation sent to supervisor before breach.", style_bullet))
    story.append(Paragraph("✔ <b>Scenario 4 (Citizen Dispute Closed-Loop):</b> Citizen disputes incomplete contractor pothole fix → ticket reopens, priority bumped to Critical Level 2, reassigned to Senior Quality Auditor.", style_bullet))

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Master Specification PDF created successfully: {output_filename}")

if __name__ == '__main__':
    out_pdf = r"D:\hackfusion 4\SWAG_Agentic_Redressal_Architecture_Specification.pdf"
    create_specification_pdf(out_pdf)
