<div align="center">

# Voice2Fix

### Agentic AI Grievance Redressal and Governance Intelligence

**Speak the problem. See who owns it. Know when it is late.**

![HackFusion 4.0](https://img.shields.io/badge/HackFusion-4.0-6f42c1)
![Backend](https://img.shields.io/badge/Backend-FastAPI-009688)
![Database](https://img.shields.io/badge/Database-MongoDB-47A248)
![Web](https://img.shields.io/badge/Web-React%20%2B%20Vite-61DAFB)
![Mobile](https://img.shields.io/badge/Mobile-Flutter-02569B)
![Data](https://img.shields.io/badge/Demo%20data-Synthetic-orange)

**Six core agentic capabilities · Seven advanced extensions**

</div>

Built for [HackFusion 4.0](https://www.hackfusion.in/), hosted at SGGS IE&T, Nanded (29–31 December 2026). The problem statement this answers is kept in [PROBLEM_STATEMENT.md](reference/PROBLEM_STATEMENT.md).

> [!IMPORTANT]
> All bundled CSV data, emails, phone channels and webhook IDs are **synthetic mock data** for local development and prototyping. They are not the HackFusion evaluation dataset; judging uses fresh, unseen scenarios. Mock notifications must never be treated as real operational communication.

## Table of contents

- [1. The problem and our answer](#1-the-problem-and-our-answer)
- [2. What makes Voice2Fix different](#2-what-makes-voice2fix-different)
- [3. System architecture](#3-system-architecture)
- [4. The six core agentic capabilities](#4-the-six-core-agentic-capabilities)
- [5. Advanced Agentic Extensions — HackFusion 4.0](#5-advanced-agentic-extensions--hackfusion-40)
- [6. Technology stack](#6-technology-stack)
- [7. Data architecture and mock data](#7-data-architecture-and-mock-data)
- [8. Project folder structure](#8-project-folder-structure)
- [9. End-to-end user journeys](#9-end-to-end-user-journeys)
- [10. Security, safety and governance](#10-security-safety-and-governance)
- [11. Judge walkthrough](#11-judge-walkthrough)
- [12. Installation and execution](#12-installation-and-execution)
- [13. Testing and quality assurance](#13-testing-and-quality-assurance)
- [14. Implementation status and known gaps](#14-implementation-status-and-known-gaps)
- [15. Future roadmap](#15-future-roadmap)

**Status labels used throughout:** `Implemented` (code exists and is covered by automated tests) · `Partially Implemented` (works, with a named gap) · `In Progress` · `Planned`.

---

## 1. The problem and our answer

A traditional portal is *submit and wait*. The citizen fills a rigid form in an unfamiliar language, receives a number, and hears nothing. Departments hand the file back and forth, duplicates clog the queue, and delay is noticed only after the deadline has passed.

| Traditional portal | Voice2Fix |
|---|---|
| Rigid form | Conversation by voice or text in Marathi, Hindi or English |
| Citizen must know the right department | Category master decides the route; officers can correct it |
| One complaint, one desk | One grievance, one accountable Parent Department, several departmental tasks |
| Duplicates processed separately or silently merged | Grouped into an incident; every citizen keeps their own reference number |
| Delay discovered after the fact | Risk predicted beforehand; missed deadlines escalate automatically |
| "Resolved" because an officer said so | Evidence checked, a reviewer decides, the citizen can dispute |
| Nobody can say why a decision was made | Audit entries record actor, model, confidence, rule and reasoning |

**Why agents?** A single prompt cannot safely do this work. Understanding a messy complaint, applying policy, finding precedents, spotting duplicates, predicting delay and changing records need different inputs and different levels of trust. Each agent has a narrow job, and every state change passes through one permission-checked gateway.

## 2. What makes Voice2Fix different

| Design choice | What it means in practice |
|---|---|
| **The model proposes; code decides** | Sensitive-case closure, permissions, version ordering and escalation are deterministic code, not prompt instructions |
| **Unknown stays unknown** | Civic Impact Score marks missing factors `UNKNOWN` and shows evidence completeness instead of inventing numbers |
| **No combined "fraud score"** | Evidence findings are listed separately as matched, suspicious or uncertain, each with a reason |
| **History is appended, never rewritten** | Escalations, transfers, policy versions and evidence submissions keep every earlier value |
| **Exactly-once by database key** | A repeated dispute, deadline scan or offline retry cannot create a second event or grievance |
| **Silence is not consent** | An unanswered citizen is reminded and escalated to a person, never auto-closed |
| **Policy can change while running** | New departments, deadlines and questions apply without a code change or restart |
| **Reaches people without the app** | The same intake runs over WhatsApp |

---

## 3. System architecture

### Diagram 1 — Complete system architecture

```mermaid
flowchart TD
    subgraph Citizens
        M["Flutter mobile app"]
        W["WhatsApp via Green API"]
    end
    subgraph Staff
        CC["React command centre"]
        DP["React department portal"]
        OM["Flutter officer screens"]
    end
    API["FastAPI application"]
    subgraph Agents["Agent layer"]
        IN["Intake"] --> PO["Policy"] --> RG["Case memory"] --> DU["Duplicate"] --> PR["Predictive"] --> AC["Action gateway"]
    end
    subgraph Extensions["Extension services"]
        X["Policy versions, AI guard, tasks, evidence, reliability, hotspots, escalation"]
    end
    subgraph Stores
        DB[("MongoDB")]
        VS[("Qdrant vector store")]
        RD[("Redis, optional")]
    end
    OUT["Webhooks, email, WhatsApp, in-app notifications"]
    LF["Langfuse traces"]

    M --> API
    W --> API
    CC --> API
    DP --> API
    OM --> API
    API --> Agents
    API --> Extensions
    Agents --> DB
    Agents --> VS
    Extensions --> DB
    API --> RD
    AC --> OUT
    Agents --> LF
```

Citizens use the mobile app or WhatsApp. The web application is for staff only; its `/citizen` routes redirect to sign-in.

### Diagram 2 — Agent orchestration and control

```mermaid
flowchart LR
    T["Citizen text or speech"] --> G["AI guard: separate data from instructions"]
    G --> I["Intake agent: structured draft"]
    I --> C{"Citizen confirms?"}
    C -- No --> I
    C -- Yes --> P["Policy agent: Category Master rules"]
    P --> R["Case memory: precedents"]
    R --> D["Duplicate agent: incident grouping"]
    D --> K["Predictive agent: delay risk"]
    K --> E{"Action gateway: allowlist, role, guardrail"}
    E -- Allowed --> S["State change and notification"]
    E -- Blocked or sensitive --> H["Human review queue"]
    S --> A[("Audit log")]
    H --> A
```

### Diagram 3 — Backend request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI router
    participant R as RBAC
    participant S as Service or agent
    participant D as MongoDB
    participant L as Audit log
    C->>A: HTTPS request with bearer token
    A->>R: Verify token, token version and role
    R-->>A: User or 401 or 403
    A->>S: Validated input (Pydantic)
    S->>D: Read and compare-and-set write
    S->>L: Record actor, action, reasoning
    S-->>A: Result
    A-->>C: JSON response with safe error messages
```

### Diagram 4 — Database interaction

```mermaid
flowchart LR
    subgraph Core
        T[("tickets")]
        TL[("ticket_timeline")]
        AU[("audit_log")]
    end
    subgraph Workflow
        GW[("grievance_workflows: tasks")]
        ES[("escalation_state")]
        EV[("escalation_events")]
        PC[("policy_configs")]
    end
    subgraph Reliability
        SR[("submission_records")]
        CF[("citizen_followups")]
        OB[("whatsapp_outbox")]
    end
    SVC["Services"] --> Core
    SVC --> Workflow
    SVC --> Reliability
```

### Component communication

| From | To | How |
|---|---|---|
| Mobile and web | Backend | REST over HTTPS; chat streaming; WebSocket for live voice |
| WhatsApp | Backend | `POST /api/whatsapp/webhook` or polling |
| Agents | Models | Groq by default, with OpenRouter and Gemini configurable |
| Agents | Records | MongoDB documents and Qdrant vectors |
| Backend | Departments | Webhook targets (mock or HTTP) through an outbox |

---

## 4. The six core agentic capabilities

| # | Capability | Main code | Status |
|---|---|---|---|
| 01 | Conversational intake | `app/agents/intake/`, `app/voice/` | Implemented |
| 02 | Safety and policy | `app/agents/policy/agent.py` | Implemented |
| 03 | Case memory (RAG) | `app/agents/rag/agent.py`, `app/services/vector.py` | Implemented |
| 04 | Duplicate detection | `app/agents/duplicate/agent.py` | Implemented |
| 05 | Predictive intelligence | `app/agents/predictive/` | Implemented |
| 06 | Real-world action | `app/agents/action/agent.py` | Implemented; departments are mocks |

Paths are relative to [`01_Source_Code/Backend`](../01_Source_Code/Backend).

### Diagram 5 — How the six capabilities work together

```mermaid
flowchart TD
    A["01 Intake: draft and confirmation"] --> B["02 Policy: may AI act?"]
    B --> C["03 Case memory: what happened before?"]
    C --> D["04 Duplicates: is this already known?"]
    D --> E["05 Prediction: will it be late?"]
    E --> F["06 Action: assign, notify, log"]
    B -- "sensitive or uncertain" --> H["Human officer"]
    E -- "high risk" --> H
    H --> F
```

### 01. Conversational intake — voice and text

- **Purpose and problem:** accept informal speech instead of forms.
- **Input → output:** text or audio → draft with category, description, location, urgency and missing details.
- **Decisions:** asks up to `max_clarification_turns` (default 3) follow-ups; a submission with several problems becomes one grievance with several tasks.
- **Safeguards:** input passes the AI guard; nothing becomes a ticket without citizen confirmation.
- **Backend:** `POST /api/chat/message`, `POST /api/chat/stream`, `POST /api/stt/transcribe`, `/api/voice/sessions`, `POST /api/drafts/{draft_id}/confirm`.

```mermaid
flowchart TD
    V["Voice"] --> S["Speech to text (Groq) and local place-name correction"]
    X["Text"] --> N["Language detection: mr, hi, en"]
    S --> N
    N --> G["AI guard scan"]
    G --> E["Extract category, location, urgency"]
    E --> Q{"Anything missing?"}
    Q -- Yes --> ASK["Ask only for that"] --> E
    Q -- No --> DR["Show draft"]
    DR --> CF{"Citizen confirms?"}
    CF -- Edit --> DR
    CF -- Yes --> TK["Create ticket"]
```
*Diagram 6 — Intake.*

### 02. Safety and policy enforcement — the source of truth

- **Source:** the Grievance Category Master decides department, SLA days, sensitivity, identity hiding and auto-resolution eligibility.
- **Rules:** `R-01` sensitive, `R-02` identity hiding, `R-05` low confidence, `R-06` text suggests sensitivity, `R-07` unmapped category, `R-08` evaluation error, `R-09` disputed or reopened, `P-AUTO` eligible routine case, `P-ROUTE` routine routing.
- **Thresholds (defaults):** auto-resolve at confidence ≥ 0.85; human review below 0.60.
- **Absolute restriction:** `AI_SYSTEM` can never close or resolve a sensitive, restricted or disputed ticket. The action gateway blocks it (guardrail `T-04`) and records the attempt.

```mermaid
flowchart TD
    T["Confirmed ticket"] --> M{"Category in master?"}
    M -- No --> H["Human review, R-07"]
    M -- Yes --> S{"Sensitive or identity hiding?"}
    S -- Yes --> H2["Restricted human review, never auto-closed"]
    S -- No --> R{"Disputed or reopened?"}
    R -- Yes --> H3["Human review, R-09"]
    R -- No --> C{"Confidence high enough?"}
    C -- No --> H4["Human review, R-05"]
    C -- Yes --> A{"Auto-resolution allowed and precedent support?"}
    A -- Yes --> P["P-AUTO: citizen still confirms"]
    A -- No --> RT["P-ROUTE: assign, officer owns closure"]
```
*Diagram 7 — Policy gate.*

### 03. Case memory — retrieval augmented generation

- **Purpose:** show how similar cases were resolved.
- **Ranking:** `0.70 × similarity + 0.15 × category match + 0.10 × location match + 0.05 × recency`.
- **Embeddings:** an OpenAI-compatible or sentence-transformer model when configured; otherwise a deterministic 384-dimension hashed n-gram vector. The fallback is reproducible but weaker at meaning.
- **Safeguards:** retrieved text is treated as untrusted data; precedents support a decision and are never the final authority. Restricted cases are flagged in the index.

```mermaid
flowchart LR
    Q["New grievance"] --> EM["Embed"]
    EM --> VS[("Qdrant: top-K")]
    VS --> RR["Re-rank by category, location, recency"]
    RR --> EX["Evidence with case IDs and scores"]
    EX --> P["Policy agent and officer"]
    HIS[("800 synthetic history rows and live tickets")] --> EM2["Embed and index"] --> VS
```
*Diagram 8 — RAG pipeline.*

### 04. Duplicate detection and grouping

- **Score:** `0.45 × semantic + 0.25 × geographic + 0.15 × time + 0.10 × category + 0.05 × image`.
- **Thresholds:** link automatically at 0.85, suggest to an officer at 0.65.
- **Time windows:** vary by category, for example water 72 h, roads 336 h.
- **Zero silent drops:** every grievance keeps its ID and its own notifications; officers can split or confirm groups.

```mermaid
flowchart TD
    N["New ticket"] --> C["Candidates in the category time window"]
    C --> S["Weighted score"]
    S --> D{"Score"}
    D -- "at least 0.85" --> L["Link to incident"]
    D -- "0.65 to 0.85" --> SG["Suggest to officer"]
    D -- "below 0.65" --> NI["Own incident"]
    L --> K["Ticket ID kept, citizen notified individually"]
    SG --> K
```
*Diagram 9 — Duplicate grouping.*

### 05. Predictive intelligence

- **Method:** historical duration baselines (P50, P75, P90, breach rate) with back-off, and a survival-style breach risk.
- **Bands:** driven by risk (0.40 / 0.65 / 0.80) and share of SLA elapsed (50% / 75% / 90%).
- **Also:** recurrence flags, supervisor bottleneck views and an explainable [Civic Impact Score](#civic-impact-intelligence).
- **Safeguard:** predictions are advice; they do not resolve or reject anything.

```mermaid
flowchart LR
    H[("Resolution history")] --> B["Baselines per category and department"]
    T["Open ticket and elapsed time"] --> R["Breach risk"]
    B --> R
    R --> BD{"Band"}
    BD -- High --> AL["Alert supervisor before the deadline"]
    BD -- Lower --> W["Watch"]
```
*Diagram 10 — Delay prediction.*

### 06. Real-world action — tool use

- **One gateway:** `execute_tool` enforces an allowlist, role checks, guardrails, risk tiers, idempotency keys and audit.
- **Tools:** `ticket.add_timeline`, `ticket.update_status`, `ticket.assign`, `ticket.set_flag`, `ticket.close`, `ticket.reopen`, `workorder.create`, `workorder.append`, `workorder.update_status`, `alert.create`, `webhook.dispatch`, `notify.inapp`, `notify.email`, `notify.whatsapp`, `notify.push`, `notify.bulk`, `identity.reveal`, `incident.split`.
- **Delivery honesty:** webhooks go through an outbox to mock or HTTP targets. Email (Brevo) and WhatsApp (Green API) send only when real credentials are configured, so never configure them against the synthetic directory.

### Diagram 11 — Agent-to-tool interaction

```mermaid
sequenceDiagram
    participant AG as Agent
    participant GW as Tool gateway
    participant SEC as Authorization and guardrails
    participant DB as MongoDB
    participant OB as Outbox
    AG->>GW: tool, parameters, idempotency key
    GW->>SEC: Allowlisted? Role permitted? Sensitive case?
    alt Denied
        SEC-->>GW: Block and record security event
        GW-->>AG: Error
    else Allowed
        GW->>DB: Apply change once
        GW->>OB: Queue webhook or notification
        GW->>DB: Audit entry
        GW-->>AG: Result
    end
```

### Diagram 12 — AI_SYSTEM audit architecture

```mermaid
flowchart LR
    AI["AI_SYSTEM: model, confidence, timestamp, reasoning required"] --> V["Schema validation"]
    HU["HUMAN officer"] --> V
    CI["CITIZEN"] --> V
    DE["DEPARTMENT and SYSTEM"] --> V
    V --> AL[("audit_log, hash chained")]
    AL --> CH["Chain verification"]
    AL --> UI["Audit view in command centre"]
```

---

