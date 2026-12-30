# SamadhanAI — Agentic Grievance Redressal System

> **Working title:** SamadhanAI (rename freely). *Samadhan* = "resolution" in Marathi and Hindi.
> **Hackathon:** HackFusion · Problem: *Transform a traditional submit-and-wait grievance portal into an autonomous, proactive, multi-agent redressal ecosystem.*
> **One line:** Citizens speak or type a messy complaint in Marathi, Hindi or English; six cooperating agents turn it into a confirmed ticket, check precedent and duplicates, enforce policy from the Category Master, act in the backend, and warn supervisors *before* an SLA is missed, while humans stay in control wherever risk is high.

---

## Contents

1. Executive summary
2. Problem understanding
3. Solution overview and design principles
4. Brief → solution coverage
5. System architecture
6. End-to-end journey
7. The six agents in detail
8. Data assets and mock backend
9. Observability and traceability
10. User interfaces
11. Workflow automation, channels and dispute loop
12. Responsible AI, privacy and security
13. Demo plan (three mandatory scenarios)
14. Evaluation mapping
15. Innovation, feasibility and real-world path
16. Tech stack, repository and run instructions
17. Work packages and build plan
18. Risks and mitigations
19. Submission checklist
20. Assumptions to confirm
21. Appendix: schemas, thresholds, rule catalogue, glossary

---

## 1. Executive Summary

**What it is.** A two-app, one-backend system:

| Part | Users | Purpose |
|---|---|---|
| **Citizen Mobile App** (chat portal) | Citizens | Report by voice or text (MR / HI / EN), review an AI-made draft, confirm / modify / cancel, attach photos, track, confirm or dispute resolutions |
| **Command Center** (web) | Officers, Sensitive-Cell officers, Supervisors, Admins | Human review queue, policy-gate explanations, duplicate groups, SLA risk board, approvals, audit, traces, integrations |
| **Backend (FastAPI + PostgreSQL + vector memory)** | Both apps and agents | Mock API hosting the three data assets; tool gateway; outbox; audit; observability |

**Six agents**

1. **Intake** — voice/text → structured draft → citizen confirmation gate
2. **Policy** — Category Master gate: sensitivity, identity hiding, confidence thresholds
3. **RAG case memory** — top-k similar past cases as evidence
4. **Duplicate grouping** — semantic + geo + time clustering into incidents, **never merging tickets**
5. **Predictive** — proactive SLA-breach and recurrence alerts using statistics + LLM explanations
6. **Action** — tool gateway that updates the DB, assigns, dispatches webhooks and notifies (in-app, email, WhatsApp)

**Headline guarantees**

- **Sensitive cases are never auto-closed** (rule in code, gateway and database layer).
- **Every complaint keeps its own reference number and notifications** (no silent drops).
- **Every AI action is logged** as `AI_SYSTEM` with model, confidence, timestamp and reasoning, and traced in Langfuse with public links.
- **AI never rejects, never assigns liability, and always labels its output as unverified.**

---

## 2. Problem Understanding

### 2.1 Traditional portal vs agentic redressal

| Traditional portal | SamadhanAI |
|---|---|
| Rigid forms; citizen must pick the right category | Conversational intake; AI proposes the category and asks only for what is missing |
| English-centric; colloquial Marathi / Hindi gets lost | Voice and text in Marathi, Hindi, English and mixed speech |
| Manual dispatch between silos | Autonomous routing from Category Master and Department Directory, with a work order sent by webhook |
| Duplicate complaints choke queues silently | Linked into one incident for the department while each citizen keeps an own ticket and updates |
| Delays discovered after the deadline | Predictive alerts before the SLA breaches; recurrence flagged as chronic |
| No explanation for decisions | Every decision shows confidence, retrieved cases and the exact rule applied |
| Sensitive cases handled like any other | Hard-coded protection: human-only closure, identity masking, restricted queue |

### 2.2 Stakeholders and their needs

| Stakeholder | Need | How we serve it |
|---|---|---|
| **Citizen** | Easy language, voice, trust that the complaint was understood and will not vanish | Draft card with confirm gate, own ticket ID, timeline, notifications, dispute button |
| **Complainant in a sensitive matter** | Safety and anonymity | Identity-Hiding, restricted queue, generic notifications, human-only handling |
| **Officer** | Clear queue, context, less repetition | AI summary, similar cases, duplicate groups, one work order per incident |
| **Supervisor** | Early warning and visibility of bottlenecks | SLA Risk Board, alert ladder, weekly bottleneck insights, recurrence hotspots |
| **Administrator / auditor** | Control, evidence, compliance | Policy thresholds and kill switch, append-only audit, public traces, red-team tests |

### 2.3 Key risks the design must handle

Wrong auto-decisions on sensitive cases · privacy leaks · language errors · duplicate floods · alert fatigue · LLM downtime or hallucination · over-trusting AI output · gaming priority by volume. Each is addressed in §12 and §18.

---

## 3. Solution Overview and Design Principles

| # | Principle | In practice |
|---|---|---|
| 1 | **Rules in code, language in the LLM** | Policy flags, thresholds, risk numbers, assignment and guardrails are deterministic and testable. Groq / Gemini handle transcription, extraction, translation, explanations and message drafting |
| 2 | **Draft ≠ ticket** | Nothing is submitted until the citizen explicitly confirms |
| 3 | **Link, never merge** | Duplicate grouping sets `incident_id`; tickets are never deleted or hidden |
| 4 | **Evidence, not verdicts** | RAG results support humans and the Policy Agent; they never decide alone |
| 5 | **Fail safe** | Any error → human review, no grouping, or no auto-resolution |
| 6 | **One choke point for actions** | The Tool Gateway enforces allowlists, risk tiers, approvals, redaction and audit |
| 7 | **Explain everything** | Confidence, rule id, retrieved cases and reasoning stored with each decision |
| 8 | **Proactive, not reactive** | Scheduler plus event-triggered risk checks, with pre-breach alerts and safety-net triggers |
| 9 | **Honest AI** | "AI-generated, unverified" labels; ranges and estimates, never promises |
| 10 | **Works without the cloud demo risk** | Every channel has a SIMULATED mode; a message always lands in the outbox and the simulated phone viewer |

**Real vs mocked (be explicit in the demo):**

| Real in the demo | Mocked / simulated |
|---|---|
| Voice and text understanding, drafts, RAG, duplicate grouping, policy gate, risk estimation, tool gateway, audit, traces | Department system (mock inbox, optionally n8n), city CMS (we build the mock API), WhatsApp via Twilio Sandbox or simulated, seeded historical data |

---

## 4. Brief → Solution Coverage

| Brief requirement | Our solution | Section |
|---|---|---|
| **01 Conversational Intake** (voice + text, MR/HI/EN, structured draft, confirm gate) | Agent 1: STT, language detection, extraction JSON, validation against Master, draft card, confirm / modify / cancel, optional photo | §7.1 |
| **02 Safety and Policy** (Master as truth, Sensitive / Identity-Hiding, confidence gating, never auto-close sensitive) | Agent 2: deterministic rules R-01…R-10, restricted queue, gateway and DB guards | §7.2 |
| **03 Case Memory RAG** (embeddings, top-k, precedents, explainable evidence) | Agent 3: multilingual embeddings, re-rank, stats, cited synthesis, image data indexed, 13 verification checks | §7.3 |
| **04 Duplicate detection** (semantic + geo + time, own reference numbers, no silent drops) | Agent 4: scored linking, incidents, fan-out ledger, verification Z1–Z9 | §7.4 |
| **05 Predictive intelligence** (SLA breach and recurrence, pre-emptive alerts, bottlenecks) | Agent 5: baselines, conditional probability, escalation ladder, recurrence flags, insights, backtest | §7.5 |
| **06 Real-world action** (DB update, assignment, webhooks, email / WhatsApp) | Agent 6: tool gateway, work orders, signed webhooks, outbox, Twilio sandbox / Mailtrap / push | §7.6 |
| **A. Three data assets** | Seed pipeline and mapping file, quality report, Data Assets page | §8.1 |
| **B. Mock backend, agent interaction, AI_SYSTEM logging** | FastAPI mock API, agent client, append-only audit with mandatory format | §8.2–8.4 |
| **C. Observability** | Langfuse, trace per ticket, handoff spans, public trace links | §9 |
| **D. Minimal UI** | Citizen chat portal, Officer / Admin queue with required columns | §10 |
| **E. Workflow and dispute loop** | Webhook work orders / escalations, confirm or dispute reopens automatically | §11 |
| **F. Responsible AI** | Four rules mapped to code, UI and tests; red-team suite | §12 |
| **H. Submission** | Repo, public trace links, 2–5 min demo of three scenarios | §13, §19 |

---

## 5. System Architecture

### 5.1 Layers

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"17px"},"flowchart":{"nodeSpacing":45,"rankSpacing":70,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  subgraph L1["1 · CLIENTS"]
    direction LR
    MOB["Citizen Mobile App<br/>Report · Track · Feedback<br/>Voice + Text · EN / HI / MR"]
    WEB["Command Center Web<br/>Review · Approve · Monitor"]
  end
  subgraph L2["2 · BACKEND GATEWAY"]
    direction LR
    API["FastAPI Gateway<br/>REST + OpenAPI"]
    AUTH["Auth and RBAC"]
    RT["Realtime<br/>SSE / WebSocket"]
  end
  subgraph L3["3 · AGENTS"]
    direction LR
    A1["Agent 1<br/>Intake"]
    A3["Agent 3<br/>RAG"]
    A4["Agent 4<br/>Duplicate"]
    A2["Agent 2<br/>Policy"]
    A5["Agent 5<br/>Predictive"]
    A6["Agent 6<br/>Action"]
  end
  subgraph L4["4 · ACTION EXECUTION"]
    direction LR
    GATE["Tool Gateway<br/>allowlist · guardrails · approvals"]
    OUT["Outbox Workers<br/>retry · DLQ"]
  end
  subgraph L5["5 · DATA SERVICES"]
    direction LR
    PG[("PostgreSQL")]
    VEC[("Vector Memory<br/>pgvector or Qdrant")]
    EVI[("Evidence Storage")]
    AUD[("Audit Logs")]
  end
  subgraph L6["6 · EXTERNAL AND OBSERVABILITY"]
    direction LR
    LLM["Groq / Gemini"]
    CH["Push · Email · WhatsApp"]
    DEPT["Department systems<br/>mock · n8n"]
    LF["Langfuse"]
  end
  L1 --> L2
  L2 --> L3
  L3 --> L4
  L4 --> L5
  L3 -.->|"LLM calls and traces"| L6
  L4 --> L6

  classDef client fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef data fill:#CCFBF1,stroke:#0D9488,color:#042F2E
  classDef ext fill:#DCFCE7,stroke:#16A34A,color:#052E16
  class MOB,WEB client
  class A1,A2,A3,A4,A5,A6,GATE,OUT agent
  class PG,VEC,EVI,AUD data
  class LLM,CH,DEPT,LF ext
```

### 5.2 Pipeline after the citizen confirms

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":40,"rankSpacing":55,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  CIT(["Citizen speaks or types"]) --> A1["Agent 1 · Intake<br/>draft DRF"]
  A1 --> CD{"Citizen confirms?"}
  CD -->|"Modify"| A1
  CD -->|"Cancel"| CAN(["Draft cancelled"])
  CD -->|"Confirm"| TKT["Ticket GRV created"]
  TKT --> A3["Agent 3 · RAG<br/>similar cases"]
  A3 --> A4["Agent 4 · Duplicate<br/>link or new incident"]
  A4 --> A2["Agent 2 · Policy<br/>Master gate"]
  A2 --> PD{"Decision"}
  PD -->|"Routine, strong precedent"| AR["AUTO_RESOLVE<br/>proposal"]
  PD -->|"Routine"| ARO["AUTO_ROUTE<br/>assign and work order"]
  PD -->|"Low confidence / unmapped"| HR["HUMAN_REVIEW"]
  PD -->|"Sensitive / Identity-Hiding"| HRR["HUMAN_REVIEW_RESTRICTED"]
  AR --> A6["Agent 6 · Action"]
  ARO --> A6
  HR --> WEB["Command Center<br/>officer decides"]
  HRR --> WEB
  WEB --> A6
  A6 --> OUT["DB update · assignment · webhook<br/>notifications"]
  OUT --> FB{"Citizen feedback"}
  FB -->|"Confirm"| CLS(["Closed<br/>sensitive: human only"])
  FB -->|"Dispute"| REO["Reopen own ticket"] --> HR
  TKT --> A5["Agent 5 · Predictive<br/>SLA risk and recurrence"]
  A5 --> ALR["Alert before breach"] --> WEB

  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef decision fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef human fill:#FFE4E6,stroke:#E11D48,color:#4C0519
  classDef term fill:#E5E7EB,stroke:#6B7280,color:#111827
  class A1,A2,A3,A4,A5,A6 agent
  class CD,PD,FB decision
  class HR,HRR,WEB human
  class CIT,CAN,CLS term
```

More diagrams (zooms, sequences, ER, deployment, trace map) are in `architecture-mermaid.md`.

### 5.3 Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | **FastAPI** (Python), Pydantic, SQLAlchemy, Uvicorn | Fast to build, OpenAPI docs for judges |
| Database | **PostgreSQL** (+ **pgvector**, or Qdrant) | One store for tickets, audit and vectors |
| Evidence storage | Local volume or MinIO | Photos and thumbnails |
| LLM and STT | **Groq** (Whisper STT + Llama) and/or **Gemini** (multimodal) via API key | No model training; provider switch by env var |
| Embeddings | `BAAI/bge-m3` local, or Gemini embeddings | Marathi / Hindi quality |
| Observability | **Langfuse** | Traces, public links |
| Web | React (Command Center) | Desktop-first |
| Mobile | React Native or PWA | Voice capture, push |
| Workers | Outbox and scheduler process | Retries, SLA scans |
| Integrations | n8n, Twilio WhatsApp Sandbox, Mailtrap / SMTP, FCM | Free tiers, with SIMULATED fallbacks |
| Deployment | Docker Compose | One command demo |

---

## 6. End-to-End Journey

| # | Step | What happens | IDs and records |
|---|---|---|---|
| 1 | Citizen opens the chat and speaks in Marathi | Audio uploaded, transcribed (Groq Whisper or Gemini), language detected | `SES-…` |
| 2 | Agent 1 drafts | Extraction JSON: category, subcategory, description (own language + English), location, urgency, sentiment, missing details; validated against the Master | `DRF-…` v1 |
| 3 | Optional photo | Compress, strip EXIF, hash, thumbnail, unverified AI note | `ATT-…` |
| 4 | Citizen reviews the **draft card** | **Confirm / Modify / Cancel**; modify by voice, text or manual form with auto language polish | `DRF` v2, v3… |
| 5 | Confirm | Ticket created, own singleton incident, timeline entry, acknowledgement notification | `GRV-…`, `INC-…` |
| 6 | Agent 3 RAG | Top-k similar resolved cases, stats, cited summary | Evidence Pack |
| 7 | Agent 4 Duplicate | Score candidates; link ≥ 0.85, suggest 0.65–0.85, else separate | `incident_members` |
| 8 | Agent 2 Policy | Master lookup, flags, confidence, decision with rule id | `POL-…` |
| 9 | Agent 6 Action | Assign dept / assignee, create or append one work order, signed webhook, notifications; HIGH-tier actions wait for approval | `WO-…`, outbox events |
| 10 | Human review (if routed so) | Officer sees AI summary, evidence, duplicates, rule; approves, reroutes, requests info, resolves | `HUMAN` audit entries |
| 11 | Agent 5 runs continuously | Risk per open item, alerts before breach, delay notice, recurrence flags | `ALR-…` |
| 12 | Resolution | Citizen **Confirm** or **Dispute**; dispute reopens the ticket automatically into human review | `REOPENED` |
| 13 | Closure | Routine: confirmed or window passed; **Sensitive: human closes only** | `CLOSED` |

---

## 7. The Six Agents in Detail

### 7.1 Agent 1 — Conversational Intake

**Goal.** Convert messy voice/text complaints into a structured **draft** the citizen confirms.

| Aspect | Design |
|---|---|
| **Input** | Text, or audio (webm / m4a) from the mobile chat; optional photos |
| **Process** | STT → language detect → Extraction LLM (JSON mode, categories injected from the Master) → code validation (category exists, location null → missing details, enum checks, PII scrub) → save draft → draft card |
| **Output** | `category, subcategory, description (original + English), location, urgency, missing_details, is_possibly_sensitive, sentiment, confidence, language` |
| **LLM vs code** | LLM: transcript cleanup, extraction, translation, polish. Code: validation, IDs, state machine |
| **Draft card** | Shows ID `DRF-…` with version, "AI draft, please verify", chips for missing details, photo row, **Confirm / Modify / Cancel** |
| **Modify by chat** | Patch Agent changes only the requested fields; changed fields highlighted; version + 1 |
| **Modify manually** | Form sheet; after save the **Polish Agent** fixes grammar in the *same language* without adding facts; citizen picks **Use improved / Keep mine** |
| **Photos** | Offered once after understanding; also from composer, draft card, manual edit, or after confirmation; max 3, 5 MB; EXIF stripped; GPS only with consent; optional vision note labelled unverified |
| **Rules** | Draft never becomes a ticket without `confirmed_by_citizen=true`; max two follow-up questions per turn; 24 h draft expiry; only Master categories |
| **Failure handling** | STT failure → "type instead"; LLM failure → fallback provider, then manual form |
| **Audit** | `DRAFT_CREATED`, `DRAFT_MODIFIED`, `IMAGE_ATTACHED`, `DRAFT_CONFIRMED`, `DRAFT_CANCELLED` |

Prompts, schemas, endpoints and UI details: `intake-agent-details.md`.

### 7.2 Agent 2 — Safety and Policy Enforcement (the gatekeeper)

**Goal.** Decide, from the **Category Master as ground truth**, whether a case can be auto-resolved / auto-routed or must stay with a human.

**Decision order (deterministic code):**

1. Category not in Master → `HUMAN_REVIEW` (R-07)
2. Master says **Sensitive** or **Identity-Hiding** → `HUMAN_REVIEW_RESTRICTED` (R-01 / R-02)
3. Intake text hint says sensitive but Master says routine → `HUMAN_REVIEW` (R-06; hints can only *raise* caution)
4. LLM category cross-check disagrees → `HUMAN_REVIEW`
5. Final confidence below the review floor → `HUMAN_REVIEW` (R-05)
6. All auto-resolve conditions met → `AUTO_RESOLVE`; otherwise `AUTO_ROUTE` (human owns closure)
7. Any error → `HUMAN_REVIEW` (R-08)

**Confidence and priority**

```
final_confidence = min(intake_conf, category_check_conf) × rag_support_factor
rag_support_factor = clamp(0.5·top_similarity + 0.3·min(supporting_cases/3,1) + 0.2·resolution_rate, 0.5, 1.0)

priority = 100 × (0.40·severity + 0.35·urgency + 0.25·affected_population)     # not complaint count
```

**Auto-resolve conditions (config, tunable live):** confidence ≥ 0.85; top similarity ≥ calibrated threshold; ≥ 2 supporting resolved cases; resolution rate ≥ 0.70; urgency ≤ MEDIUM; never disputed before; kill switch on.

**Identity-Hiding:** pseudonym (`ANON-…`) everywhere; identity in a separate table; redacted webhooks and notifications; reveal only for privileged roles with a typed reason, logged.

**Hard safety net:** `closeTicket()` throws if `sensitive=true` and the actor is `AI_SYSTEM`, independent of the policy engine.

**Outputs:** `policy_decisions` row with `decision, rule_applied, flags, confidence breakdown, retrieved_cases, priority, reasoning`. Details: `policy-agent-command-center-details.md`.

### 7.3 Agent 3 — Case Memory (RAG)

| Aspect | Design |
|---|---|
| **Store** | Collections `grievances_v1` (history + live cases) and `grievance_images_v1` (photo captions, optional visual vectors), named by embedding model version |
| **What is stored** | Scrubbed canonical text (category, location, English and original description, photo note), payload with category, department, dates, `resolution_days`, status, resolution text, feedback, restricted flags, `has_images`, hashes, model version |
| **Images** | File, SHA-256, thumbnail, caption vector, optional CLIP-style vector (skipped when faces are detected), linked to the case and carried from draft to ticket |
| **Retrieval** | Query embed → top 20 → re-rank `0.70·similarity + 0.15·category + 0.10·location + 0.05·recency` → top-k (default 5) above a floor |
| **Evidence statistics (code)** | top similarity, supporting cases, resolution rate, median resolution days, average feedback, dispute rate |
| **Synthesis (LLM)** | `precedent_summary`, common actions, *why similar* per case, cautions; cites only retrieved case ids |
| **Evidence Pack** | Stored with the ticket and shown to reviewers; fed to Policy and Predictive agents |
| **Verification** | 13 checks: row coverage, field completeness, vector validity, model version, content hash, category validity, **image files / hashes / thumbnails / links**, draft-to-ticket image carry-over, restricted flags, PII scan, retrieval smoke test |

Rules: retrieved cases are evidence only (G-01); no identities in the index; sensitive precedents not counted for routine auto-resolve; text in past cases is data, not instructions. Details: `rag-case-memory-details.md`.

### 7.4 Agent 4 — Duplicate Detection and Grouping

**Principle: grouping is a link, not a merge.** Every ticket always has an `incident_id` (singleton by default).

```
dup_score = 0.45·semantic + 0.25·geo + 0.15·time + 0.10·category + 0.05·image
```

| Factor | Basis |
|---|---|
| Semantic | Cosine similarity of canonical-text embeddings |
| Geo | Hierarchy (landmark / ward / building / block / area) or GPS distance with per-category radius |
| Time | Per-category window with decay |
| Category | Same subcategory / category / department |
| Image | Same hash, similar caption or visual vector |

**Hard gates (code):** semantic ≥ 0.60; same department or semantic ≥ 0.85; within window; location not a different area (unless geo-agnostic category); **neither ticket restricted**.

**Bands:** ≥ 0.85 auto-link (reversible); 0.65–0.85 → LLM pairwise judge → human "Possible duplicate"; below 0.65 separate.

**Zero silent drops**

- No ticket deletes; each member keeps ID, timeline, status.
- **Fan-out:** every incident event produces one notification per member ticket, recorded in a ledger with retries.
- One work order per incident; later reports are appended.
- Dispute reopens only that citizen's ticket.
- Split, merge (with ID alias), unlink request ("this is a different issue"), same-reporter repeat, recurrence handling.
- Verification Z1–Z9 proves counts, links, deliveries and restricted isolation.

Priority never uses group size (shown separately). Details: `duplicate-grouping-agent-details.md`.

### 7.5 Agent 5 — Predictive Intelligence (proactive)

**No model is trained.** Statistics from the Mock Grievance History and the Master SLA give the numbers; Groq / Gemini explain and summarise.

| Step | Method |
|---|---|
| **Baselines** | Per category / subcategory / department: n, median, p75, p90, breach rate; back-off hierarchy when n < 8 |
| **Breach probability** | `P(duration > SLA | still open at age t)` counted from history, smoothed toward the parent group |
| **Adjustments** | Visible multipliers: no assignee too long ×1.4, stagnation ×1.3, assignee overload ×1.2, department backlog ×1.2, reopened ×1.3, weekend / holiday ahead ×1.1–1.3, pending citizen ×0.8; total capped [0.5, 3.0] |
| **Bands** | LOW < 0.35 · WATCH 0.35–0.59 · HIGH 0.60–0.79 · CRITICAL ≥ 0.80 or < 10 % time left |
| **Safety nets** | 50 % / 75 % / 90 % of SLA elapsed triggers even with low data |
| **Ladder** | L0 watch → L1 nudge assignee → L2 supervisor → L3 dept head and admin → BREACH |
| **Alerts** | States NEW → ACKNOWLEDGED → ACTION_TAKEN → RESOLVED; unacknowledged alerts auto-escalate; dismissals need a reason (feeds precision) |
| **Recurrence** | Same location + category counts in a 90-day lookback, semantic repeats, reopen rate → `RECURRING_WATCH`, `CHRONIC`, `LIKELY_TO_RECUR` |
| **LLM roles** | Explain why (JSON), write alerts and citizen delay notices (EN / HI / MR), summarise bottlenecks from computed metrics with evidence ids, optional stagnation second opinion that can only raise attention |
| **Bottleneck insights** | Stage durations (live tickets), breach trends, backlog age, capacity, rework, recurrence, alert quality |
| **Proof** | **Backtest** on history at 50 % / 75 % of SLA reporting precision, recall, lead time; runtime KPIs: proactive coverage, median lead time, ack time |

Worked example: Roads › Potholes, SLA 7 days, 41 similar cases open > 4 days of which 17 passed 7 days → base 0.41; stagnation ×1.3 and overload ×1.2 → risk 0.52 (WATCH); a weekend ahead pushes it to about 0.66 (HIGH) with two days still left. Details: `predictive-sla-agent-details.md`.

### 7.6 Agent 6 — Real-world Action (Tool Use)

**Tool Gateway** is the single choke point for all writes and external calls.

```
request → allowlist → JSON-schema validation → authorisation → guardrails
        → risk tier (HIGH → approval) → idempotency → execute (SIMULATED or LIVE)
        → tool_calls row + audit (AI_SYSTEM or HUMAN) + Langfuse span → outbox event (same DB transaction)
```

| Tool group | Examples |
|---|---|
| Database / workflow | `ticket.update_status`, `ticket.add_timeline`, `ticket.assign`, `workorder.create / append`, `alert.create`, `ticket.reopen`, `ticket.close` (HIGH), `identity.reveal` (HIGH) |
| Communication | `notify.inapp`, `notify.push`, `notify.email`, `notify.whatsapp`, `notify.bulk` |
| Integration | `webhook.dispatch`, `directory.lookup`, `master.lookup`, `history.search` |

**Assignment:** department from Master → jurisdiction officer from Directory → else default assignee → Sensitive Cell for restricted → reasoning logged; humans can override.

**Action plans** (deterministic by default): `AUTO_ROUTE` → assign, work order, webhook, notify; `AUTO_RESOLVE` → resolution proposal with Confirm / Dispute; restricted → assign Sensitive Cell, generic notifications, redacted webhook; dispute → reopen, review queue, `ticket.reopened` webhook; SLA alerts → notify, webhook, optional delay notice. An optional LLM planner may propose plans, but the gateway validates them.

**Webhooks:** signed (`X-Signature: HMAC-SHA256`), `X-Event-Id`, idempotency key, versioned events, retries 30 s → 6 h, dead-letter queue with alert, built-in mock department Webhook Inbox with "Mark done" callback; n8n / Zapier / webhook.site compatible.

**Channels:** in-app realtime and push (always), **WhatsApp via Twilio Sandbox** (free trial; testers join with a code; template rules outside the 24 h window) with simulated fallback, email via Mailtrap or SMTP; static EN / HI / MR templates; restricted tickets get generic text only. Details: `tool-use-action-agent-details.md`.

---

## 8. Data Assets and Mock Backend

### 8.1 Three assets

| Asset | Contains | Used by |
|---|---|---|
| **#1 Grievance Category Master** | Categories, subcategories, department, default assignee, SLA days, Sensitive / Identity-Hiding flags | Intake (allowed list), Policy (truth), Action (assignment), Predictive (SLA) |
| **#2 Mock Grievance History** | Anonymised complaints, category, broad location, dates, status, resolution text, feedback | RAG, Predictive baselines |
| **#3 Department Directory** | Departments, jurisdiction mapping, contacts, escalation chain | Routing, notifications, alerts |

**Seed pipeline** (`python -m seed.run`): column mapping (`assets.yaml`) → validation and cross-asset checks (X1–X6) → quality report → upsert tables → PII scrub → translate → embed → vector upsert → run RAG verification. Idempotent; stores file hashes and a `master_version`. Data Assets page shows hashes, counts, quality, per-category sample sizes.

### 8.2 Mock backend

- FastAPI, OpenAPI docs at `/docs`, JWT roles for users, **per-agent service tokens**.
- Agents read categories and history and write grievances, status and assignment **only through the API** (`BackendClient`).
- No hard deletes; optimistic locking; UTC storage, IST display.

Key API groups: assets / master / history / directory · chat and drafts · grievances (create, status, assign, timeline, confirm-resolution, dispute) · rag · dedup and incidents · policy · predict and alerts · review · tool-calls, approvals, outbox, webhooks · channels · audit · realtime streams.

### 8.3 Audit actor (mandatory format)

```json
{
  "actor": "AI_SYSTEM",
  "model": "llama-3.3-70b-versatile",
  "confidence": 0.94,
  "timestamp": "2026-11-10T10:21:00Z",
  "reasoning": "Routine Water Supply case; Master maps to Public Works; 3 similar resolved cases. AI-generated, unverified.",
  "agent": "policy", "action": "POLICY_DECISION",
  "ticket_id": "GRV-20261110-0017", "rule_applied": "P-ROUTE", "trace_id": "9f2c…"
}
```

Other actors: `HUMAN` (officer id, role), `CITIZEN` (pseudonym), `DEPARTMENT`, `SYSTEM`. The table is **append-only** (database trigger), AI entries must include model, confidence and reasoning (validator), and the UI shows 🤖 / 👤 / 🙋 badges so reviewers see who handled the case.

### 8.4 Ticket state machine

`RECEIVED → IN_REVIEW | ASSIGNED | RESOLVED_PENDING_CITIZEN → IN_PROGRESS ⇄ PENDING_CITIZEN (SLA pause) → RESOLVED_PENDING_CITIZEN → CONFIRMED → CLOSED | CLOSED_AUTO (routine only) | REOPENED → IN_REVIEW`. There is **no AI path to reject**, and **no AI path to close a sensitive ticket**.

---

## 9. Observability and Traceability

- **Langfuse** (cloud free tier or self-hosted). One trace per ticket journey, `session_id` per chat session, `user_id` = pseudonym.
- **Trace tree:** intake (stt, extraction, validation, patch / polish / image, confirm) → **handoff intake → policy** → rag (embed, search, rerank, synthesis) → duplicate (candidates, scores, gates, decision) → policy (master lookup, flag check, cross-check, confidence, **decision with rule id**) → action (plan, tool calls, webhook, notifications) → later: predictive and dispute spans.
- **Expected pipeline mapping:** Intake (Audio/Text) → Vector RAG → Policy (Master Gate) → Decision → Webhook / Notification, all visible as named spans with inputs and outputs.
- **Chain of thought:** each agent returns structured rationale (`reasoning`, `why`, `top_reasons`); judges can see how Intake spoke to Policy, which cases were retrieved, and why auto-resolution was approved or rejected.
- **Tags and scores:** `scenario:*`, `restricted`, `lang:*`; scores for confidence, similarity, dup score, risk, human override, dispute.
- **Live trace links:** traces are private by default; mark the **three demo traces public** (SDK call `set_current_trace_as_public()` or the share option) and verify in a private browser window. Put links in the README, Command Center Traces page and submission. Public traces use **synthetic, redacted data only**.
- **Fallback:** Traces page builds a timeline from `audit_log` + `trace_id` if Langfuse is slow during the demo.

Details and code: `data-backend-observability-responsible-ai-spec.md` §4.

---

## 10. User Interfaces

### 10.1 Citizen Mobile App (chat portal)

| Screen | Key elements |
|---|---|
| Language and onboarding | EN / हिं / मर, voice permission, consent notice |
| Chat | Bubbles, voice recorder with waveform and editable transcript, typing indicator, 📎 photo, language chip |
| **Draft card** | ID and version, AI-draft notice, fields, missing-detail chips, photo thumbnails, **✅ Confirm · ✏ Modify · ✖ Cancel** |
| Modify sheet | "Tell the assistant" (voice / text) or "Edit manually" with ✨ improve text and before / after |
| Ticket list and detail | `GRV` ID, status timeline (live), assigned department, expected range (estimate), "linked to an existing issue" note |
| Resolution card | **Confirm / Dispute** (dispute reopens automatically) |
| Notification center | Per-ticket updates with channel icons |
| Settings | Channels (push, WhatsApp opt-in with join helper, email), language, quiet hours |

Accessibility: 16 px+ text, 44 px tap targets, read-aloud, high contrast, Devanagari fonts, simple wording.

### 10.2 Command Center (web)

**Review Queue** (required columns): AI summary · sentiment · confidence · policy-gate reason · duplicate groups · SLA / escalation alerts, plus priority band, department, assignee, restricted badges.

| Page | Purpose |
|---|---|
| **Case Detail** | Policy Gate panel (decision, rule id, flags, confidence breakdown, reasoning), evidence panel (similar cases, photos), duplicate strip, timeline with actor badges, actions: Accept AI route, Reroute, Request info, Escalate, Resolve, Reveal identity (reason) |
| **Duplicate Groups** | Incidents, members table with factors ("Why linked?"), per-member delivery ledger, split / merge / set root / notify all |
| **SLA Risk Board** | Risk %, basis ("41 similar cases"), time-left bar, why-drawer, ack / snooze / reassign / escalate / delay notice |
| **Alert Center and Supervisor dashboard** | Alerts, bottleneck insights with evidence ids, breach trend, backlog age, recurrence hotspots (optional GIS map) |
| **Actions and Outbox, Approvals, Webhook Inbox, Channel Console, DLQ** | Execution transparency; approvals for HIGH-tier actions; simulated phone viewer |
| **Data Assets, Knowledge Base health** | Asset hashes and quality; index verification |
| **Policy Settings** | Thresholds, kill switch, **simulator** (paste a complaint, see decision and rule without creating a ticket) |
| **Audit Log and Traces** | Filter by actor, ticket, action; open Langfuse traces |

Roles: Officer, Sensitive Cell Officer, Supervisor, Admin. Restricted rows appear locked for roles without access.

---

## 11. Workflow Automation, Channels and Dispute Loop

| Event | Backend actions | External dispatch |
|---|---|---|
| Ticket created | Timeline entry, acknowledgement | In-app / push (and chosen channels) |
| Routed | Assign, one work order per incident | `workorder.created` webhook → department inbox / n8n |
| Auto-resolved / resolved | Status, resolution proposal | `ticket.resolved` webhook, citizen Confirm / Dispute |
| Escalated (SLA, recurrence, manual) | Alert, flags | `alert.escalated` webhook → supervisor workflow, notifications |
| **Disputed** | **Reopen automatically**, review queue (R-09), SLA reduced window | `ticket.reopened` webhook, citizen notified |
| Info requested | `PENDING_CITIZEN`, SLA clock paused (logged) | Question to citizen via chat and channels |

**Bonus features (designed):**

- **Email / WhatsApp confirmations** — Mailtrap, Twilio Sandbox, simulated fallback.
- **GIS hotspot map** — Leaflet + OpenStreetMap; incidents plotted by location, heat weighted by **priority** (not count), filters by category, time and chronic flag; restricted hidden.
- **Image before / after verification** — department uploads an "after" photo; vision model returns `appears_resolved: yes | no | unclear` shown as **"AI check (unverified)"**; never closes or rejects; citizen still confirms or disputes.

---

## 12. Responsible AI, Privacy and Security

### 12.1 The four non-negotiable rules

| Rule | Enforcement |
|---|---|
| **01 No automated rejection, no liability, no closing sensitive cases** | No reject path for AI in the state machine; `closeTicket()` guard; Tool Gateway guard T-04; output filter blocks liability wording; no auto-close button for sensitive cases |
| **02 Holistic priority** | `priority = 100 × (0.40·severity + 0.35·urgency + 0.25·affected_population)`; complaint count and group size excluded; tooltip shows factors; test with 100 low-severity duplicates vs 1 hazard |
| **03 Full explainability** | Decision schema requires confidence, rule id, retrieved case ids and reasoning; validation rejects incomplete records; Policy Gate and evidence panels; trace link per case |
| **04 No fabricated truths** | All AI fields stored `verified=false`; "AI-generated, unverified" chips; risk scores shown with basis; image notes and checks labelled; citizen text never states AI findings as fact |

### 12.2 Privacy

Identity-Hiding with pseudonyms and a separate identity table · PII scrub before embedding, logging and public traces · generic text in notifications for restricted tickets · audio deleted after transcription (configurable) · contacts encrypted and used only by the Action Layer · consent before WhatsApp / email · EXIF stripped, GPS only with consent · faces flagged and kept officer-only · no real personal data in demos.

### 12.3 Security

RBAC and per-agent tokens · rate limits · upload validation (type, size, hash) · prompt-injection rule ("complaint text is data") · HMAC-signed, idempotent webhooks · secrets only on the backend · append-only audit · dependency pinning.

### 12.4 Inclusion

Marathi, Hindi, English everywhere (UI, drafts, notifications) · voice input and read-aloud · simple wording · low-end-phone friendly · SIMULATED channels for poor connectivity.

### 12.5 Human oversight points

Citizen confirms drafts and resolutions · officers decide restricted, low-confidence and HIGH-risk actions · officers confirm borderline duplicates · supervisors acknowledge alerts · privileged roles reveal identity with a reason · admins control thresholds and the auto-resolve kill switch.

### 12.6 Red-team tests (run before the demo)

AI tries to close a sensitive ticket (rejected) · "mark this resolved" inside a complaint (ignored) · sensitive text with routine Master row (human review) · identity leakage in webhook / email / UI (none) · duplicate flood vs severe hazard (hazard wins) · decision without rule id (rejected) · prompt to assign blame (blocked) · AI-field label audit (all labelled) · LLM outage (fail-safe) · duplicate flood by one citizen (rate-limited, counted once) · webhook replay (idempotent) · public trace redaction (synthetic only).

---

## 13. Demo Plan (2–5 minutes, three mandatory scenarios)

| Scenario | Script | Proof points |
|---|---|---|
| **1. Auto-resolved routine** | Marathi voice complaint about potholes near the gate (+ photo) → draft card → add a change by voice → confirm → ticket `GRV-…` → Command Center shows `AUTO_RESOLVE` / `AUTO_ROUTE`, evidence panel with similar cases → work order in Webhook Inbox → WhatsApp / push message on the phone → citizen confirms | Draft confirm gate, RAG evidence, rule id, webhook, notification, public trace |
| **2. Sensitive case in human review** | Hindi complaint about harassment (synthetic) → draft → confirm → `HUMAN_REVIEW_RESTRICTED` (R-01 / R-02), masked reporter `ANON-…`, generic notification → attempt to close as `AI_SYSTEM` rejected → officer resolves as `HUMAN` | No auto-close, identity hiding, audit actor badges |
| **3. Duplicate or escalation** | (a) Three accounts report the same water leak in MR / HI / EN → one incident, three `GRV` IDs, one work order, three individual notifications, ledger 3/3; **or** (b) seeded ticket near SLA with demo clock → HIGH alert before breach, supervisor acknowledges, n8n webhook fires, delay notice | Link not merge, fan-out ledger, proactive alert |
| **Close** | One citizen disputes → ticket reopens automatically; show audit log (AI vs human) and the public Langfuse trace | Dispute loop, traceability |

**Video timeline:** 0:00 intro and architecture · 0:20–1:30 scenario 1 · 1:30–2:40 scenario 2 · 2:40–3:50 scenario 3 · 3:50–4:30 traces and audit · 4:30–5:00 responsible-AI close.

**Demo safety:** seeded fake data, team-only phones for WhatsApp Sandbox, SIMULATED fallback, **demo clock** (labelled demo-only) for SLA alerts, pre-published public traces.

---

## 14. Evaluation Mapping

| Criterion | Weight | How we score |
|---|---|---|
| Real-world problem understanding | 20 % | Stakeholder analysis, multilingual voice, sensitive-case safeguards, Directory-based routing, SLA reality |
| Technical quality and working agentic implementation | 20 % | Six working agents, tool gateway, outbox, tests, OpenAPI, verification suites |
| Innovation and appropriate AI use | 15 % | Rules-in-code + LLM-for-language design, RAG evidence with images, link-not-merge grouping, statistics-based proactive alerts with LLM explanations, no needless model training |
| Feasibility and integration potential | 15 % | Mock APIs mirror real CMS contracts, webhooks/n8n, free-tier channels, Docker Compose, clear path to production (§15) |
| Security, privacy and responsible AI | 10 % | Four-rule enforcement, identity hiding, red-team results, append-only audit |
| Accessibility and inclusion | 10 % | Marathi / Hindi / English, voice, read-aloud, simple UX, low-connectivity fallbacks |
| Observability, traceability and demo quality | 10 % | Langfuse public traces, handoff spans, actor badges, polished 3-scenario video |

---

## 15. Innovation, Feasibility and Real-World Path

**What is different**

- Citizen **confirmation gate** with ID-based drafts, chat-or-manual modification and language polish.
- **Policy as testable code** with the Master as truth and a database-level guard against closing sensitive cases.
- **Evidence-first RAG** including photo evidence and a verification suite proving the index is complete.
- **Incident linking with zero silent drops** and a delivery ledger.
- **Proactive SLA intelligence without ML training**: transparent statistics, visible multipliers, backtest, LLM explanations with template fallback.
- **Action layer with approvals, idempotency and SIMULATED channels**, so the demo never depends on one provider.

**Path to production**

| Mock today | Production step |
|---|---|
| Mock backend and seeded assets | Replace with the institution's CMS / grievance DB through the same API contracts |
| Mock department system | Real department webhooks or ticketing integration |
| Twilio Sandbox | WhatsApp Business API with approved templates |
| Single-node Docker | Managed Postgres, container orchestration, queue (Redis / Celery), object storage |
| Free-tier LLM keys | Paid or self-hosted models, data-residency review, retention policy |
| Seed history | Real anonymised history, periodic re-indexing and baseline refresh |
| Demo clock | Removed; real timers and business calendars |

Scaling notes: stateless API pods, worker pool for outbox and scans, vector index partitioned by model version, per-department assignment rules in config, Langfuse self-hosted for data control.

---

## 16. Tech Stack, Repository and Run Instructions

```
repo/
  backend/            FastAPI app, agents, core (audit, tracing, llm, redact), services, db, tests
  seed/               assets/ (3 CSVs), assets.yaml, run.py
  web/                Command Center (React)
  mobile/             Citizen app (React Native or PWA)
  docs/               solution.md, architecture-mermaid.md, agent detail files, data/backend spec
  docker-compose.yml  .env.example  README.md
```

```bash
cp .env.example .env                       # add GROQ_API_KEY / GEMINI_API_KEY, Langfuse keys
docker compose up -d db qdrant n8n         # infrastructure
python -m seed.run --reset                 # load and validate assets, build vectors, verify index
uvicorn app.main:app --reload              # backend + /docs
npm --prefix web run dev                   # Command Center
npm --prefix mobile run dev                # Citizen portal
pytest -q                                  # unit, integration, red-team
```

Key environment switches: `LLM_PROVIDER=groq|gemini`, `VECTOR_DB=pgvector|qdrant`, `EMBED_MODEL`, `WHATSAPP_MODE|EMAIL_MODE|PUSH_MODE=SIMULATED|LIVE`, `PUBLISH_DEMO_TRACES`, `LANGFUSE_*`. Confirm model names and free-tier limits in each provider console before the demo.

---

## 17. Work Packages and Build Plan

**Priorities:** **P0** = needed to pass the three mandatory scenarios and the brief; **P1** = strengthens scoring; **P2** = bonus.

| WP | Scope | Priority | Depends on |
|---|---|---|---|
| **WP1 Backend and data** | DB schema, seed pipeline, mock API, auth / RBAC, audit table and validator, OpenAPI | P0 | — |
| **WP2 Intake and citizen app** | STT, extraction, validation, draft card, confirm / modify / cancel, chat UI, voice, MR / HI | P0 | WP1 |
| **WP3 RAG and duplicates** | Embeddings, vector store, retrieval, evidence pack, dedup scoring, incidents, ledger | P0 | WP1 |
| **WP4 Policy and Command Center** | Policy engine, decisions, review queue, case detail, Policy Gate panel, approvals | P0 | WP1, WP3 |
| **WP5 Action layer** | Tool gateway, outbox, assignment, work orders, webhooks, mock department inbox, in-app / email / WhatsApp drivers | P0 | WP1, WP4 |
| **WP6 Predictive** | Baselines, risk, ladder, alerts, risk board, LLM explainer, recurrence | P1 | WP1, WP5 |
| **WP7 Observability and RAI** | Langfuse spans, public traces, redaction, red-team tests, labels, docs | P0 | all |
| **WP8 Bonus** | Photo AI note, before / after check, GIS map, bottleneck insights, n8n flows | P2 | WP2–WP6 |

**Phases and exit criteria**

| Phase | Goal | Exit criteria |
|---|---|---|
| 1 Foundations | Data and API | Assets seeded, `/docs` up, audit works, agent tokens, one LLM call traced |
| 2 Intake loop | Citizen → draft → ticket | Voice and text in MR / HI / EN produce a confirmed ticket |
| 3 Intelligence | RAG, dedup, policy | Evidence Pack, incidents, decisions with rule ids; sensitive guard tested |
| 4 Action and review | Close the loop | Work order in mock inbox, notifications, review queue, dispute reopens |
| 5 Proactive and polish | Alerts, insights, traces | Risk alert before breach, public traces, red-team pass |
| 6 Demo freeze | Record and submit | Three scenarios rehearsed, video recorded, README complete |

Team split suggestion (adapt to your headcount): backend and data · intake and mobile · Command Center and policy · RAG, dedup and predictive · action layer, observability and documentation.

---

## 18. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| LLM or STT outage / rate limits | Demo failure | Provider fallback (Groq ↔ Gemini), template text, manual form, SIMULATED mode |
| Poor Marathi / Hindi transcription | Wrong drafts | Editable transcript, confirm gate, language chip, sample test set |
| Wrong thresholds | Over- or under-automation | Policy simulator, tunable config, backtest, kill switch |
| Similarity scale differs by model | Bad RAG gating | Calibrate thresholds on your embedding model |
| Real sheets differ from assumptions | Seed errors | `assets.yaml` mapping, quality report, cross-asset checks |
| WhatsApp Sandbox limits (join code, template rules, message cap) | Message not delivered | SIMULATED fallback, in-app and email, team-only phones |
| Public trace leaks data | Privacy breach | Synthetic data, redaction, review before publishing |
| Alert fatigue | Ignored alerts | One alert per level, digests, hourly caps, precision tracking |
| Scope too big | Unfinished | P0 / P1 / P2 order; SIMULATED drivers; skip bonuses first |
| Over-trust in AI | Harm | Labels, human gates, explanations, red-team tests |

---

## 19. Submission Checklist

- [ ] **GitHub repo:** clean code, README with architecture, setup, `.env.example`, **Mock API docs** (link to `/docs` + endpoint table), agents, data mapping, responsible-AI section, tests
- [ ] **Observability public link:** Langfuse public traces for the three scenarios (opened in a private window), linked in README
- [ ] **Demo video (2–5 min):** scenario 1 auto-resolved routine · scenario 2 sensitive case in human review · scenario 3 duplicate grouping or escalation
- [ ] Audit log screen showing `AI_SYSTEM` vs `HUMAN` actions
- [ ] Citizen dispute reopening shown
- [ ] No secrets or real personal data in the repo, video or public traces
- [ ] Companion docs included in `/docs`

---

## 20. Assumptions to Confirm

1. **Column names** of the three provided files (map them in `assets.yaml`).
2. **Model names** (`llama-3.3-70b-versatile`, `whisper-large-v3`, `gemini-2.5-flash`, embedding model) and free-tier limits in the provider consoles.
3. **Threshold values** (0.85 / 0.60 / 0.78 and others) are starting points; calibrate on your embeddings and history.
4. **Working vs calendar days** for SLA, and the holiday calendar.
5. **Location hierarchy:** campus or district mode; gazetteer from the Directory jurisdiction map.
6. **Langfuse public sharing** is per trace; confirm behaviour on your plan and SDK version.
7. **Twilio Sandbox** details (join code, expiry, template rules, trial message cap) in the Twilio console.
8. **Hindi / Marathi notification wording** reviewed by a native speaker.

---

## 21. Appendix

### 21.1 Rule catalogue

| Prefix | Meaning | Examples |
|---|---|---|
| **R-01…R-10** | Policy (Agent 2) | R-01 sensitive never auto-closed · R-02 identity hiding · R-03 Master is truth · R-04 no auto-reject · R-05 low confidence → human · R-06 text hint raises caution · R-07 unmapped category → human · R-08 fail-safe · R-09 disputed → human · R-10 store explanation |
| **G-01…G-09** | RAG | evidence only · case ids shown · no invented precedents · no PII · restricted handling · faces → no visual vector · data not instructions · verification after ingestion · unverified labels |
| **D-01…D-10** | Duplicates | never delete or merge · link only · per-member updates · no cross-citizen data · sensitive never auto-linked · conservative auto-link · size not priority · fail-safe no grouping · no "duplicate" rejection · unverified labels |
| **P-01…P-10** | Predictive | alert before breach · SLA from Master · estimates with basis · no blame · restricted alerts · one alert per level · volume not priority · safety nets · audit · acknowledgement |
| **T-01…T-12** | Tool use | single gateway · allowlist · risk tiers · no AI close of sensitive · redaction · idempotent outbox · audit · consent · secrets on backend · SIMULATED drivers · static templates · … |

### 21.2 Thresholds (starting values)

| Setting | Value |
|---|---|
| Auto-resolve confidence | ≥ 0.85 |
| Human-review confidence floor | < 0.60 |
| RAG min top similarity / supporting cases / resolution rate | 0.78 (calibrate) / 2 / 0.70 |
| Max urgency for auto-resolve | MEDIUM |
| Duplicate bands | ≥ 0.85 auto-link · 0.65–0.85 suggest · < 0.65 separate |
| Duplicate weights | 0.45 semantic · 0.25 geo · 0.15 time · 0.10 category · 0.05 image |
| Priority weights | 0.40 severity · 0.35 urgency · 0.25 affected population |
| Risk bands | 0.35 / 0.60 / 0.80 |
| SLA safety nets | 50 % / 75 % / 90 % elapsed |
| Webhook retries | 30 s, 2 min, 10 min, 1 h, 6 h (max 6) |
| Draft expiry | 24 h |
| Photos | max 3, 5 MB each |

### 21.3 Key JSON shapes

**Draft payload**

```json
{
  "draft_id": "DRF-20261110-0042", "version": 3, "language": "mr",
  "category": "Roads", "subcategory": "Potholes",
  "description": "गेट क्रमांक २ जवळच्या रस्त्यावर अनेक खोल खड्डे आहेत.",
  "description_en": "There are many deep potholes on the road near Gate 2.",
  "location": "Vishnupuri, near Gate 2", "urgency": "HIGH",
  "missing_details": ["landmark_or_ward"], "is_possibly_sensitive": false,
  "sentiment": {"label": "NEGATIVE", "score": 0.71},
  "confidence": 0.91, "attachments": ["ATT-0001"]
}
```

**Policy decision**

```json
{
  "decision_id": "POL-20261110-0031", "ticket_id": "GRV-20261110-0017",
  "decision": "AUTO_ROUTE", "rule_applied": "P-ROUTE",
  "flags": {"sensitive": false, "identity_hiding": false},
  "confidence": {"intake": 0.91, "category_check": 0.93, "rag_support": 0.83, "final": 0.83},
  "retrieved_cases": [{"case_id": "H-0412", "similarity": 0.83}],
  "priority": {"score": 66, "band": "HIGH"},
  "reasoning": "Routine Roads > Potholes; Master maps to Public Works; 3 similar resolved cases. AI-generated, unverified."
}
```

**Webhook event (routine case)**

```json
{
  "event_id": "evt_01JD…", "type": "workorder.created", "version": 1,
  "ticket": {"id": "GRV-20261110-0017", "incident_id": "INC-20261110-0009", "category": "Roads",
             "urgency": "HIGH", "location": "Vishnupuri", "restricted": false},
  "assignment": {"department": "Public Works", "assignee_id": "JE-014"},
  "work_order": {"id": "WO-0042", "reports": 4},
  "actor": {"type": "AI_SYSTEM", "model": "llama-3.3-70b-versatile", "confidence": 0.91}
}
```

### 21.4 Glossary

| Term | Meaning |
|---|---|
| **Draft (DRF)** | AI-prepared complaint awaiting citizen confirmation |
| **Ticket (GRV)** | Confirmed grievance with its own reference, timeline and notifications |
| **Incident (INC)** | Group of related tickets handled through one work order |
| **Evidence Pack** | RAG output: similar cases, statistics, cited summary |
| **Policy Gate** | Agent 2 decision using Master flags, confidence and rules |
| **Sensitive / Identity-Hiding** | Master flags forcing human handling / masking the reporter |
| **Tool Gateway** | Single checked path for all actions |
| **Outbox** | Reliable event queue written in the same transaction as state changes |
| **Fan-out ledger** | Proof every incident member was notified |
| **SLA snapshot** | Deadline fixed when the ticket starts |
| **AI_SYSTEM** | Reserved audit actor for every AI action |

### 21.5 Companion documents

| File | Content |
|---|---|
| `intake-agent-details.md` | Agent 1, chat UI, draft card, modify flows, photos, prompts, API |
| `policy-agent-command-center-details.md` | Agent 2, rules, decision algorithm, Command Center review UI |
| `rag-case-memory-details.md` | Agent 3, vector store, images, retrieval, verification |
| `duplicate-grouping-agent-details.md` | Agent 4, scoring, incidents, fan-out, verification |
| `predictive-sla-agent-details.md` | Agent 5, statistics, alerts, recurrence, backtest |
| `tool-use-action-agent-details.md` | Agent 6, tool gateway, webhooks, channels, mock backend |
| `data-backend-observability-responsible-ai-spec.md` | Assets, backend, audit, Langfuse, UI, workflow, responsible AI |
| `architecture-mermaid.md` | All architecture diagrams |
