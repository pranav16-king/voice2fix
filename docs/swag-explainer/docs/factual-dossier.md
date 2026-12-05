# SWAG (SamadhanAI) — Master Technical & Domain Factual Dossier

> **Authoritative System Dossier & Source of Truth for HackFusion 2026**  
> **Prepared by:** Lead Domain & Technical Analyst  
> **Target Files:** `D:\hackfusion 4\swag-explainer\docs\factual-dossier.md` & `factual-dossier.json`  
> **Date:** November 10, 2026  

---

## 1. Executive Context & Identity

### 1.1 Product Naming & Working Titles
- **Official Product Name:** **SWAG** (Software & Web Applications Guild / Developer's Club).
- **Working Title in Technical Documents:** **SamadhanAI** (*"Samadhan"* = "resolution" or "redressal" in Marathi and Hindi). Both names refer to the exact same system across project documentation.
- **Problem Statement Mission:** *"Transform a traditional submit-and-wait grievance portal into an autonomous, proactive, multi-agent redressal ecosystem."*

### 1.2 HackFusion Event & Host Institution
- **Hackathon:** HackFusion 2026
- **Host Institution:** Shri Guru Gobind Singhji Institute of Engineering and Technology (SGGS IE&T), Vishnupuri, Nanded – 431 606, Maharashtra, India.
- **Organizing Community:** SWAG (Software & Web Applications Guild / Developer's Club at SGGS IE&T).
- **Official Portals:** [HackFusion Portal](https://www.hackfusion.in/) · [Problem Statement Details](https://www.hackfusion.in/problem-statement).

---

## 2. System Architecture & Interface Scope

### 2.1 The Two Authorized User Interfaces
The system architecture strictly defines **exactly two user-facing applications** backed by a unified API:

```
┌──────────────────────────────────────────────┐       ┌──────────────────────────────────────────────┐
│        1. Citizen Mobile Application         │       │     2. Officer Command Center Web App        │
│          (Chat Portal / Mobile-First)        │       │             (Desktop-First Portal)           │
├──────────────────────────────────────────────┤       ├──────────────────────────────────────────────┤
│ • Multimodal intake (Voice + Text)           │       │ • Triage Queue with AI explanation panels    │
│ • Marathi, Hindi, English & mixed speech     │       │ • Policy Gatekeeper inspection & overrides   │
│ • Structured Draft Card (Confirm/Modify/Exit)│       │ • RAG Case Memory evidence drill-down        │
│ • Photo evidence attachment & camera capture │       │ • Duplicate Incident Management & split/merge│
│ • Live tracking timeline & status updates    │       │ • SLA Risk Board & Escalation Ladder         │
│ • Resolution verification & Dispute Loop     │       │ • Append-only Audit Log with actor badges    │
│ • Channel preferences (Push, WhatsApp, Email)│       │ • Langfuse public trace deep-links           │
└──────────────────────┬───────────────────────┘       └──────────────────────┬───────────────────────┘
                       │                                                      │
                       └───────────────────────┬──────────────────────────────┘
                                               │ (REST / SSE / WebSockets)
                                               ▼
                              ┌──────────────────────────────────┐
                              │  FastAPI Mock Backend & Gateway  │
                              └──────────────────────────────────┘
```

### 2.2 Confirmation on External Departments & Admin Functions
> [!IMPORTANT]
> **External Departments are NOT a separate 3rd app:**
> External departments (such as Public Works, Electrical Maintenance, Jal Nigam / PHE) are **integration and webhook recipients only**. They receive structured, HMAC-SHA256 signed event payloads (`workorder.created`, `ticket.reopened`, `alert.escalated`) dispatched to external endpoints (n8n, Zapier, Webhook.site, or department ticketing endpoints). For demonstration and testing, a mock **Webhook Inbox** is built directly inside the Command Center Web Application to demonstrate two-way work-order status callbacks ("Mark done").
>
> **Admin Console is NOT a separate 4th app:**
> Administrative controls (Policy Settings, Threshold Sliders, Auto-Resolve Kill-Switch, Data Asset Ingestion, and Integrations) are role-gated pages/tabs within the Officer Command Center Web Application, accessible only to users with the `ADMIN` role.
>
> *Note on `swag-ui/architecture.mmd`:* An early illustrative diagram in `swag-ui/architecture.mmd` rendered boxes labeled "Department App" and "Admin Console" inside an `APPLICATIONS` cluster. The authoritative system specifications (`solution.md` §1 & §5.1, `architecture-mermaid.md` §1 & §2, and `data-backend-observability-responsible-ai-spec.md` §3.1) confirm that only two applications exist: the **Citizen Mobile App** and the **Officer Command Center Web App**.

---

## 3. Implementation Status Audit: Reality vs. Mockups

To prevent presenting simulated prototypes or concept illustrations as live deployed production features in explainer videos or technical evaluations, the table below provides an exact accounting of every screen and component.

| Screen / Component | File / Asset Location | Status | Implementation Nature |
|---|---|---|---|
| **Citizen App: 16-Screen Vertical Snap Flow** (Splash, Onboarding, Language, Login, Register, Home, Intake Chat, Draft Gate, Category Master, Success, Queue, Details, Dispute, Notifications, Profile, Command Preview) | `swag-ui/index.html` (Lines 1530–2460) | **Interactive Prototype** | Implemented in vanilla HTML/CSS/JS with phone chassis, Dynamic Island animation, client-side state transitions, Devanagari font rendering, and mock interactions. Operates with local dummy data. |
| **Figma Board Canvas View** (15 Phone Mockups + 9 Command Center Modules + Design Tokens) | `swag-ui/generate_ui.py` (Lines 930–2310) | **Interactive Prototype** | Standalone Python script generating a full Figma-style multi-screen canvas view with responsive zoom controls, interactive mobile simulator, and design token swatches. |
| **Agent 1: Conversational Intake Workflow Artboard** | `agent 1/Agent 1_ Conversational Intake Workflow.png` | **Illustrative Mockup** | High-resolution visual concept infographic showing 6 mobile steps, ID lifecycle, and data schemas. Visual design asset. |
| **Agent 1: Modify Draft v3 Image Evidence Workflow** | `agent 1/Modify Draft v3_ Image Evidence Workflow.png` | **Illustrative Mockup** | Visual concept infographic depicting draft modification, image upload/cropping, and version history. |
| **Agent 1: SWAG HackFusion Draft Modification Flow** | `agent 1/SWAG HackFusion Draft Modification Flow.png` | **Illustrative Mockup** | Visual concept infographic showing end-to-end patch and polish workflow. |
| **Agent 2: Safety & Policy Command Center Artboard** | `agent 2/Safety & Policy Command Center.png` | **Illustrative Mockup** | Visual design board illustrating the Policy Gate panel, review queue, category master lookup, and decision record JSON. |
| **Agent 3: Case Memory RAG Evidence Artboard** | `agent 3/Case Memory RAG Evidence Command Center.png` | **Illustrative Mockup** | Visual design board illustrating top-$k$ similarity bars, key stats, photo evidence captions, and index verification checks. |
| **Agent 4: Duplicate Detection Command Center Artboard** | `agent 4/Duplicate Detection Command Center Dashboard.png` | **Illustrative Mockup** | Visual design board illustrating multi-factor scoring weights, candidate linking, and incident cluster maps. |
| **Agent 5: Predictive Intelligence Dashboard Artboard** | `agent 5/Predictive Intelligence Command Center Dashboard.png` | **Illustrative Mockup** | Visual design board illustrating SLA risk gauges, escalation ladder, bottleneck insight bar charts, and recurrence flags. |
| **Agent 6: Action Command Center Artboard** | `agent 6/Agent 6 Action Command Center.png` | **Illustrative Mockup** | Visual design board illustrating Tool Registry, Outbox delivery queue, approval queue, and webhook integration cards. |
| **FastAPI Backend & Agent Code** | `architecture-mermaid.md`, `solution.md`, `data-backend-observability-responsible-ai-spec.md`, and compiled `.pyc` files in `agent 1/`, `agent 4/`, `agent 5/`, `agent 6/` `__pycache__` | **Documented Specification & Developed Modules** | Exhaustively specified REST/OpenAPI contracts, Pydantic models, SQLAlchemy schemas, and Python 3.11 agent scripts with unit/integration test artifacts. |

---

## 4. Multi-Agent Ecosystem: Exact Names & Execution Order

### 4.1 The Six Autonomous Agents
1. **Agent 1 — Conversational Intake Agent:** Multimodal (voice audio + text), multilingual (Marathi, Hindi, English), extracts structured drafts, computes confidence, extracts urgency and missing details, handles chat patches and text polishing, and manages the Citizen Confirmation Gate.
2. **Agent 2 — Safety & Policy Enforcement Agent:** Enforces Category Master as strict source of truth, evaluates sensitivity and identity-hiding flags, executes deterministic policy rules (R-01 to R-10), runs LLM category cross-checks, computes final confidence and priority score, and routes to one of 4 decision paths.
3. **Agent 3 — Case Memory (RAG) Agent:** Builds scrubbed canonical queries, manages vector embeddings across `grievances_v1` and `grievance_images_v1` collections, re-ranks retrieved past cases, computes mathematical evidence statistics (resolution rate, median days), runs LLM precedent synthesis, and executes 13 mandatory index verification checks (V1–V13).
4. **Agent 4 — Duplicate Detection & Grouping Agent:** Identifies open live ticket candidates, calculates 5-factor composite duplicate scores, enforces hard gating rules, auto-links tickets into incidents ($\ge 0.85$) or routes to human suggestion ($0.65 - 0.85$), manages incident fan-out ledgers, and guarantees zero silent drops (Z1–Z9). **Crucially preserves individual tickets:** every citizen keeps their own unique reference number (`GRV-...`), individual status timeline, and independent resolution/dispute rights; grouping is strictly an `incident_id` foreign key link, never a merge, delete, or silent drop.
5. **Agent 5 — Predictive Intelligence Agent:** Runs continuously in parallel, calculates empirical conditional breach probabilities without ML training, applies visible transparent multipliers, manages the L0–L3 escalation ladder, detects chronic spatial/category recurrence, generates supervisor bottleneck insights, and produces citizen delay notices.
6. **Agent 6 — Real-World Action (Tool Use) Agent:** Serves as the single Tool Gateway choke point, enforces parameter schemas, checks RBAC permissions, routes HIGH-tier actions to human approval, writes state changes atomically with transactional Outbox events, dispatches HMAC-signed webhooks, and transmits multi-channel notifications (In-app, Push, Email, WhatsApp Sandbox).

### 4.2 Exact Execution Sequence
The authoritative execution flow follows a strict linear pipeline with an asynchronous parallel predictive loop:

```mermaid
flowchart TD
    A["1. CITIZEN (Voice/Text Input: Marathi, Hindi, English)"] --> B["2. AGENT 1 (Conversational Intake Agent)"]
    B --> C["3. STRUCTURED DRAFT CARD (DRF-YYYYMMDD-NNNN)"]
    C --> D{"4. CITIZEN CONFIRMATION GATE"}
    D -->|"Modify (Chat / Manual)"| B
    D -->|"Cancel"| E["Draft Cancelled (Audit Preserved)"]
    D -->|"Confirm"| F["5. TICKET CREATION (GRV-YYYYMMDD-NNNN)"]
    F --> G["6. AGENT 3 (Case Memory RAG Retrieval)"]
    G --> H["7. AGENT 4 (Duplicate Detection & Grouping)"]
    H --> I["8. AGENT 2 (Safety & Policy Gatekeeper)"]
    I --> J{"4 Policy Decision Paths"}
    J -->|"AUTO_ROUTE"| K["9. AGENT 6 (Tool Gateway & Action Layer)"]
    J -->|"AUTO_RESOLVE"| K
    J -->|"HUMAN_REVIEW"| L["Command Center Officer Queue"]
    J -->|"HUMAN_REVIEW_RESTRICTED"| M["Command Center Sensitive Cell Queue"]
    L --> K
    M --> K
    K --> N["10. Action Execution (DB Update, Webhook, Notifications)"]
    
    F -.->|"Parallel Asynchronous Loop"| P["AGENT 5 (Predictive SLA Intelligence)"]
    P -.->|"Continuous Scan (15-min / Events)"| Q["SLA Risk Board & Supervisor Pre-Breach Alerts"]
    Q -.-> L
```

> [!CAUTION]
> **Reconciliation with `swag-ui/architecture.mmd`:**
> In `swag-ui/architecture.mmd`, the diagram showed: `Citizen Review -> Confirm -> Policy Agent -> Privacy Gate -> RAG -> Dup -> SLA -> Action -> Route -> Ticket Created`.
> That sequence was an early conceptual flowchart draft. In the authoritative specification (`solution.md` §5.2, `architecture-mermaid.md` §2 & §4, and all Agent detail files), **Ticket creation occurs immediately upon Citizen Confirmation**, RAG precedes Duplicate and Policy, and the exact sequence is:
> `CITIZEN -> AGENT 1 -> CITIZEN CONFIRMATION -> TICKET CREATION -> AGENT 3 -> AGENT 4 -> AGENT 2 -> AGENT 6`, with **AGENT 5 running continuously in parallel**.

---

## 5. Grievance Category Master (Source of Truth)

Directly extracted from `d:\hackfusion 4\agent 2\category_master.json` and `category_master.csv`, these 15 categories form the non-negotiable ground truth for all agents:

| Category ID | Category | Subcategory | Responsible Department | Default Assignee | SLA (Days) | Sensitive | Identity-Hiding | Severity Weight |
|---|---|---|---|---|---|:---:|:---:|:---:|
| `CAT-001` | Harassment | Ragging | Student Welfare & Anti-Ragging Cell | `proctor.ragging@college.edu` | 2 | **`true`** | **`true`** | 0.95 |
| `CAT-002` | Harassment | Sexual Harassment | Internal Complaints Committee (ICC) | `icc.chairperson@college.edu` | 2 | **`true`** | **`true`** | 1.00 |
| `CAT-003` | Corruption | Bribery / Extortion | Vigilance & Anti-Corruption Cell | `vigilance.officer@college.edu` | 3 | **`true`** | **`true`** | 0.90 |
| `CAT-004` | Discrimination | Caste Discrimination | Equal Opportunity Cell | `eoc.liaison@college.edu` | 2 | **`true`** | **`true`** | 0.95 |
| `CAT-005` | Discrimination | Gender Discrimination | Equal Opportunity Cell | `eoc.gender@college.edu` | 3 | **`true`** | **`true`** | 0.85 |
| `CAT-006` | Safety Threat | Physical Threat / Assault | Campus Security & Proctorial Board | `chief.security@college.edu` | 1 | **`true`** | **`true`** | 1.00 |
| `CAT-007` | Whistleblower | Financial Fraud / Exam Leak | Vigilance Office | `vigilance.officer@college.edu` | 5 | **`true`** | **`true`** | 0.90 |
| `CAT-014` | Roads | Potholes | Public Works | `je.roads@college.edu` | 7 | `false` | `false` | 0.40 |
| `CAT-015` | Roads | Streetlight Failure | Electrical Maintenance | `electric.maint@college.edu` | 3 | `false` | `false` | 0.45 |
| `CAT-020` | Water Supply | Pipe Leakage | Public Health Engineering | `water.supply@college.edu` | 2 | `false` | `false` | 0.40 |
| `CAT-021` | Water Supply | Contaminated Water | Public Health Engineering | `water.quality@college.edu` | 1 | `false` | `false` | 0.75 |
| `CAT-030` | Sanitation | Garbage Overflow | Sanitation & Waste Management | `sanitation.head@college.edu` | 2 | `false` | `false` | 0.45 |
| `CAT-040` | Hostel | Mess / Food Quality | Hostel Administration | `warden.mess@college.edu` | 4 | `false` | `false` | 0.55 |
| `CAT-050` | Academic | Transcript Delay | Academic Cell | `academic.office@college.edu` | 5 | `false` | `false` | 0.30 |
| `CAT-060` | Electricity | Power Outage | Electrical Maintenance | `power.control@college.edu` | 1 | `false` | `false` | 0.60 |

---

## 6. The Four Policy Decision Paths

Every ticket evaluated by Agent 2 is deterministically classified into one of four mutually exclusive decision paths:

```
                               ┌────────────────────────────────┐
                               │   Incoming Ticket Evaluation   │
                               └───────────────┬────────────────┘
                                               │
                                               ▼
                                 Master Flag Sensitive == true
                                  OR Identity-Hiding == true?
                                    /                     \
                             [YES] /                       \ [NO]
                                  ▼                         ▼
                  ┌───────────────────────────────┐   Confidence < 0.60,
                  │   HUMAN_REVIEW_RESTRICTED     │   Unmapped Category,
                  │  (Sensitive Cell Queue Only)  │   Disputed Reopen, or
                  └───────────────────────────────┘   Cross-Check Mismatch?
                                                            /       \
                                                     [YES] /         \ [NO]
                                                          ▼           ▼
                                          ┌────────────────────┐   Meets Auto-Resolve:
                                          │    HUMAN_REVIEW    │   Conf >= 0.85, Top Sim >= 0.78,
                                          │ (Gen. Review Queue)│   >= 2 Precedents, Urgency <= MED,
                                          └────────────────────┘   Kill Switch Enabled?
                                                                         /       \
                                                                  [YES] /         \ [NO]
                                                                       ▼           ▼
                                                       ┌──────────────────┐  ┌──────────────────┐
                                                       │   AUTO_RESOLVE   │  │    AUTO_ROUTE    │
                                                       │ (Citizen Confirm)│  │ (Assigned to PWD)│
                                                       └──────────────────┘  └──────────────────┘
```

### Path 1: `AUTO_ROUTE`
- **Criteria:** Routine category (`sensitive = false`), final confidence $\ge 0.60$, not eligible for auto-resolve.
- **System Actions:** Assigns department and default assignee from Category Master/Directory; updates status to `ASSIGNED`; dispatches signed `workorder.created` webhook to department; sends citizen notification with expected SLA timeframe. Human officer oversees progression and owns final closure.

### Path 2: `AUTO_RESOLVE` (Proposal)
- **Criteria:** Routine category, final confidence $\ge 0.85$, top RAG similarity $\ge 0.78$, supporting resolved cases $\ge 2$, historical resolution rate $\ge 0.70$, urgency $\le \text{MEDIUM}$, ticket was never previously disputed, and `auto_resolve_enabled = true`.
- **System Actions:** Proposes resolution to citizen based on past precedent text; updates status to `RESOLVED_PENDING_CITIZEN`; citizen receives resolution notice with explicit **Confirm** and **Dispute** buttons. If citizen confirms or window passes without reply (routine only), closes as `CLOSED_AUTO`.
- **Absolute Rule:** Sensitive cases are hard-locked out of this path at code, gateway, and database trigger levels.

### Path 3: `HUMAN_REVIEW`
- **Criteria:** Final confidence $< 0.60$ (Rule R-05), category not in Master (Rule R-07), category cross-check LLM disagrees, intake hint `is_possibly_sensitive = true` while Master says routine (Rule R-06), ticket was reopened via dispute (Rule R-09), or an unhandled system error occurs (fail-safe Rule R-08).
- **System Actions:** Placed in the general Officer Review Queue with detailed policy explanation panel, confidence breakdown, and retrieved similar cases. Officers can accept AI proposal, reroute, request more info, or resolve.

### Path 4: `HUMAN_REVIEW_RESTRICTED`
- **Criteria:** Category marked `sensitive = true` or `identity_hiding = true` in Category Master (Rules R-01 & R-02; CAT-001 through CAT-007).
- **System Actions:** Routed strictly to Sensitive Cell Officers. Reporter identity replaced with pseudonyms (`ANON-xxxx`) across UI, notifications, webhooks, and logs. Real identity stored in isolated `reporter_identity` table, accessible only with privileged role and mandatory typed justification.
- **Safety Net:** `closeTicket()` throws an un-catchable exception if `sensitive = true` and `actor = "AI_SYSTEM"`.

---

## 7. Deep Technical Stack Specification

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                                 TECHNICAL STACK                                 │
├────────────────────┬────────────────────────────────────────────────────────────┤
│ Backend Framework  │ FastAPI (Python 3.11), Pydantic v2 schemas, SQLAlchemy ORM │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Primary Database   │ PostgreSQL 16 (optimistic locking, append-only trigger)    │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Vector Memory      │ pgvector or Qdrant (`grievances_v1` & `grievance_images_v1`)│
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Embedding Models   │ BAAI/bge-m3 (local multilingual) or Gemini Embeddings      │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Multimodal & LLMs  │ Groq (Whisper-large-v3 STT, Llama-3.3-70b-versatile JSON) │
│                    │ Google Gemini (gemini-2.5-flash for vision & reasoning)   │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Observability      │ Langfuse SDK (tracing, CoT explanation logging, public URL)│
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Execution Choke Pt │ Tool Gateway (allowlist, schema validation, 3 risk tiers)  │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Outbox & Workers   │ Transactional Outbox pattern, exponential backoff, DLQ     │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Webhooks           │ HMAC-SHA256 signature (`X-Signature`), idempotency key     │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Notifications      │ Multi-channel with SIMULATED and LIVE drivers:            │
│                    │ • In-App (SSE/WebSocket)                                   │
│                    │ • Push (FCM free tier)                                     │
│                    │ • WhatsApp (Twilio Sandbox / templates outside 24h window) │
│                    │ • Email (Mailtrap / SMTP)                                  │
├────────────────────┼────────────────────────────────────────────────────────────┤
│ Security & Privacy │ JWT + RBAC, PII regex scrubbing before vector embedding,   │
│                    │ EXIF stripping, faces flagged/blurred, pseudonym masking   │
└────────────────────┴────────────────────────────────────────────────────────────┘
```

---

## 8. Verified Metrics & Empirical Integrity Check

> [!CAUTION]
> **Zero Live Benchmark Statistics Exist in the Project:**
> - There are **NO real-world municipal or campus deployment metrics**, NO government agency partnerships, and NO production evaluation benchmark statistics.
> - Any numbers appearing in UI prototypes (such as `1,248 total grievances`, `92% resolution rate`, `6.2s latency`, `98.4% success rate` in `swag-ui/index.html` lines 1879–1888) are **purely illustrative frontend mock data**.
> - Performance claims in test scripts (such as "alerts caught 84% of historical breaches with 3.2 days median lead time" in `agent 5` §20) are **illustrative backtest scenarios on seeded mock CSV data**.
> - **Instruction for Videos and Explainer Materials:** All presenters and documentation must strictly frame metrics as *"simulated validation results on mock historical data"* or *"architectural design targets"*. Never claim live government deployments or verified production citizen usage.

---

## 9. Responsible AI, Actor Auditing & Dispute Loop

### 9.1 The Four Non-Negotiable Rules
1. **Rule 01 — No Automated Rejections or Liability:** The state machine has no transition path for an AI actor to reject a grievance, determine legal liability, or close a sensitive ticket.
2. **Rule 02 — Holistic Priority Scoring:**  
   $$\text{Priority} = 100 \times (0.40 \times \text{severity} + 0.35 \times \text{urgency} + 0.25 \times \text{affected\_population})$$  
   Complaint volume and duplicate group size are strictly excluded from priority scoring.
3. **Rule 03 — Full Explainability:** Every decision must record confidence breakdown, exact Category Master rule ID, retrieved case IDs, and natural language reasoning.
4. **Rule 04 — No Fabricated Truths:** All AI-generated fields (summaries, sentiment, photo notes, risk scores) are stored with `verified: false` and displayed with an "AI-generated, unverified" badge.

### 9.2 Audit Log Actors & Visible Badges
Every state change, evaluation, and tool execution is committed to an append-only `audit_log` table enforced by database trigger (`audit_immutable()`):

- 🤖 **`AI_SYSTEM`**: Mandatory format containing `actor`, `model`, `confidence`, `timestamp`, `reasoning`, `rule_applied`, `ticket_id`, and `trace_id`.
- 👤 **`HUMAN`**: Actions taken by officers, sensitive cell officers, supervisors, or admins, logging `officer_id`, `role`, and action notes.
- 🙋 **`CITIZEN`**: Actions taken by citizens (confirming drafts, attaching photos, confirming resolution, raising disputes) logged under pseudonyms.
- 🏢 **`DEPARTMENT`**: External webhook callbacks (e.g., work order completed).
- ⚙️ **`SYSTEM`**: Automated scheduler runs and background cron tasks.

### 9.3 Citizen Dispute Reopening Loop
1. When a grievance is resolved (either proposed auto-resolution or completed department work order), the citizen receives a resolution card with two clear options: **Confirm** or **Dispute**.
2. Tapping **Dispute** requires no officer permission; it automatically and immediately flips the ticket status to `REOPENED`.
3. The reopened ticket is routed directly into the Human Review Queue (enforcing Rule R-09).
4. An automated `ticket.reopened` signed webhook is dispatched to department systems.
5. The SLA clock restarts under a reduced reopen review ratio (default $0.5 \times \text{SLA}$).
6. In duplicate groups, **only the disputing citizen's ticket is reopened**; all other linked incident members remain intact and undisturbed.
