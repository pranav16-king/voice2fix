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

