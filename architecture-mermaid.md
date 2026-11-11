# HackFusion Agentic Grievance Redressal — Complete Architecture (Mermaid)

> Based on your architecture sketch (Citizen Mobile App + Command Center Web, Agents 1–6, FastAPI Gateway, Auth/RBAC, Langfuse, PostgreSQL, Vector Memory, Evidence Storage, Audit Logs, external department system, Notification Service) and the six agent detail files.
> The single huge diagram is split into **readable pages**. Page 2 is the one-page master flow; pages 3–6 are zoom-ins.

## Contents

| # | Diagram | Type |
|---|---|---|
| 1 | Layered system architecture | flowchart |
| 2 | Master end-to-end flow (one page, matches your sketch) | flowchart |
| 3 | Zoom A: Agent 1 Intake, draft, modify, photo | flowchart |
| 4 | Zoom B: Agents 3 → 4 → 2 pipeline after confirm | flowchart |
| 5 | Zoom C: Agent 6 Action layer (gateway, outbox, channels, webhooks) | flowchart |
| 6 | Zoom D: Resolution loop and Agent 5 proactive loop | flowchart |
| 7 | Sequence: routine case (auto-route) | sequence |
| 8 | Sequence: sensitive case (human review) | sequence |
| 9 | Ticket and draft state machines | state |
| 10 | Data model | ER |
| 11 | Deployment | flowchart |
| 12 | Observability and audit trace | flowchart |

**Colour legend (all flowcharts):** blue = clients · purple = agents · amber = decisions · pink = human steps · teal = data stores · green = external services · grey = start / end.

**Stack used in the diagrams (from your sketch):** FastAPI gateway (Python), PostgreSQL (+ pgvector or Qdrant for Vector Memory), Evidence Storage (local volume or MinIO), Audit Logs table, Langfuse traces, Auth + RBAC, Groq / Gemini APIs. Earlier Node.js snippets in the agent files are illustrative; the same logic ports directly to FastAPI.

---

## 1. Layered System Architecture

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"17px"},"flowchart":{"nodeSpacing":45,"rankSpacing":70,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  subgraph L1["1 · CLIENTS"]
    direction LR
    MOB["Citizen Mobile App<br/>Report · Track · Feedback<br/>Voice + Text · EN / HI / MR"]
    WEB["Command Center Web<br/>Review · Approve · Monitor<br/>Queue · Incidents · SLA · Audit"]
  end

  subgraph L2["2 · BACKEND GATEWAY"]
    direction LR
    API["FastAPI Gateway<br/>REST + OpenAPI"]
    AUTH["Auth and RBAC<br/>Citizen · Officer · Sensitive Cell<br/>Supervisor · Admin"]
    RT["Realtime<br/>SSE / WebSocket"]
  end

  subgraph L3["3 · AGENT ORCHESTRATION"]
    direction LR
    A1["Agent 1<br/>Intake<br/>Voice / Text · Draft"]
    A3["Agent 3<br/>RAG<br/>Similar cases"]
    A4["Agent 4<br/>Duplicate<br/>Incident grouping"]
    A2["Agent 2<br/>Policy<br/>Rules · Privacy · Confidence"]
    A5["Agent 5<br/>Predictive<br/>SLA risk · Recurrence"]
    A6["Agent 6<br/>Action<br/>Tool Gateway"]
  end

  subgraph L4["4 · ACTION EXECUTION"]
    direction LR
    GATE["Tool Gateway<br/>allowlist · guardrails · approvals"]
    OUT["Outbox Workers<br/>retry · back-off · DLQ"]
  end

  subgraph L5["5 · SHARED DATA SERVICES"]
    direction LR
    PG[("PostgreSQL<br/>tickets · incidents · master<br/>history · timeline")]
    VEC[("Vector Memory<br/>pgvector or Qdrant")]
    EVI[("Evidence Storage<br/>photos · thumbnails")]
    AUD[("Audit Logs<br/>AI_SYSTEM · HUMAN · CITIZEN")]
  end

  subgraph L6["6 · EXTERNAL SERVICES AND OBSERVABILITY"]
    direction LR
    LLM["LLM APIs<br/>Groq / Gemini"]
    CH["Channels<br/>Push · Email · WhatsApp"]
    DEPT["Department Systems<br/>mock · n8n · Zapier"]
    LF["Langfuse Traces<br/>public dashboard"]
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

---

## 2. Master End-to-End Flow (one page)

Follows the structure of your sketch: intake and draft → confirm → ticket → RAG → duplicate → policy → decision branches → action → department → notification → citizen feedback, with Agent 5 running in parallel.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"17px"},"flowchart":{"nodeSpacing":40,"rankSpacing":65,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  CIT(["Citizen"])

  subgraph APPL["APPLICATION LAYER"]
    MOB["Citizen Mobile App<br/>Report · Track · Feedback"]
    WEB["Command Center Web<br/>Review · Approve · Monitor"]
  end

  A1["AGENT 1 · INTAKE<br/>Conversation and Draft"]
  DRAFT["Structured Grievance Draft<br/>DRF id with versions"]
  CD{"Citizen decision"}
  CAN(["Draft cancelled"])
  TKT["Create individual ticket<br/>GRV id"]
  TL["Individual ticket timeline"]

  A3["AGENT 3 · RAG<br/>Similar case retrieval"]
  VM[("Vector Memory")]
  A4["AGENT 4 · DUPLICATE<br/>Incident detection"]
  REL{"Related incident?"}
  SUG["Possible match<br/>human confirms in Command Center"]
  LINK["Link to incident<br/>keep separate tickets"]
  NEWI["Create new incident"]

  A2["AGENT 2 · POLICY<br/>Rules · Privacy · Confidence"]
  PD{"Policy decision"}
  RP["Resolution proposal"]
  OA["Officer approval<br/>high risk action"]
  HR["Human review<br/>sensitive or low confidence"]
  OD["Officer decision"]

  A6["AGENT 6 · ACTION<br/>Execute approved actions"]
  WO["Work order and webhook"]
  EXT[("External department system")]
  WST["Work status / resolution"]
  NS["Notification service<br/>push · email · WhatsApp"]

  FB{"Citizen feedback"}
  CLS(["Ticket closed<br/>sensitive: human only"])
  REO["Reopens individual ticket"]

  A5["AGENT 5 · PREDICTIVE<br/>SLA risk · Delay · Recurrence"]
  RAL["Risk alerts / escalation"]

  CIT --> MOB
  MOB -->|"Voice · Text · Language"| A1
  A1 --> DRAFT
  DRAFT --> CD
  CD -->|"Edit"| A1
  CD -->|"Cancel"| CAN
  CD -->|"Confirm"| TKT
  TKT --> TL

  TKT --> A3
  A3 <--> VM
  A3 --> A4
  A4 --> REL
  REL -->|"Yes"| LINK
  REL -->|"Possible match"| SUG
  REL -->|"No"| NEWI
  SUG -->|"Confirm link"| LINK
  SUG -->|"Not the same"| NEWI
  LINK --> A2
  NEWI --> A2

  A2 --> PD
  PD -->|"Auto route"| A6
  PD -->|"Proposed resolution"| RP
  PD -->|"High risk action"| OA
  PD -->|"Sensitive / low confidence"| HR
  RP --> A6
  OA --> WEB
  HR --> WEB
  WEB -->|"Approve · reroute · resolve"| OD
  OD --> A6

  A6 --> WO
  WO --> EXT
  EXT --> WST
  WST --> NS
  A6 --> NS
  NS --> MOB
  NS --> TL
  NS --> FB
  FB -->|"Confirm"| CLS
  FB -->|"Dispute"| REO
  REO --> HR

  TKT --> A5
  A5 --> RAL
  RAL --> WEB
  RAL --> A6

  subgraph BEL["BACKEND AND OBSERVABILITY"]
    GWY["FastAPI Gateway"]
    AUTH["Auth and RBAC"]
    LF["Langfuse Traces"]
  end

  subgraph DATA["SHARED DATA SERVICES"]
    PG[("PostgreSQL")]
    EVI[("Evidence Storage")]
    AUD[("Audit Logs")]
  end

  APPL -.-> BEL
  BEL -.-> DATA
  A6 -.->|"every action logged"| AUD

  classDef client fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef decision fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef human fill:#FFE4E6,stroke:#E11D48,color:#4C0519
  classDef data fill:#CCFBF1,stroke:#0D9488,color:#042F2E
  classDef ext fill:#DCFCE7,stroke:#16A34A,color:#052E16
  classDef term fill:#E5E7EB,stroke:#6B7280,color:#111827
  class MOB,WEB client
  class A1,A2,A3,A4,A5,A6 agent
  class CD,REL,PD,FB decision
  class OA,HR,OD,SUG human
  class VM,PG,EVI,AUD data
  class EXT,LF ext
  class CIT,CAN,CLS term
```

---

## 3. Zoom A — Agent 1: Intake, Draft, Modify, Photo

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"17px"},"flowchart":{"nodeSpacing":40,"rankSpacing":60,"curve":"basis","useMaxWidth":false}}}%%
flowchart LR
  IN["Citizen input<br/>text or voice"]
  V{"Voice?"}
  STT["Speech to text<br/>Groq Whisper or Gemini"]
  LANG["Language detect<br/>mr · hi · en · mixed"]
  EXT["Extraction agent<br/>LLM JSON mode<br/>category · description · location<br/>urgency · missing details"]
  VAL["Validation in code<br/>Category Master check<br/>PII scrub"]
  SAVE["Save draft<br/>DRF id · version"]
  CARD["Draft card in chat<br/>Confirm · Modify · Cancel"]

  PH["Optional photo<br/>offered once in chat"]
  IMG["Compress · strip EXIF<br/>hash · thumbnail"]
  VIS["Vision note<br/>unverified"]
  ATT["Attach to draft"]

  PATCH["Patch agent<br/>change only requested fields"]
  FORM["Manual edit form<br/>small changes"]
  POL["Polish agent<br/>same language · no new facts"]
  CHO{"Use improved text?"}
  NEXTV["Save version + 1"]

  CAN(["Draft cancelled"])
  TKT["Ticket GRV id created"]
  HAND["Hand-off to Agent 3"]

  IN --> V
  V -->|"Yes"| STT
  V -->|"No"| LANG
  STT --> LANG
  LANG --> EXT
  EXT --> VAL
  VAL --> SAVE
  SAVE --> CARD

  PH --> IMG
  IMG --> VIS
  VIS --> ATT
  ATT --> CARD
  CARD -->|"Add photo"| PH

  CARD -->|"Modify by chat voice or text"| PATCH
  PATCH --> VAL
  CARD -->|"Modify manually"| FORM
  FORM --> POL
  POL --> CHO
  CHO -->|"Use improved"| NEXTV
  CHO -->|"Keep mine"| NEXTV
  NEXTV --> CARD

  CARD -->|"Cancel"| CAN
  CARD -->|"Confirm"| TKT
  TKT --> HAND

  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef decision fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef client fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef term fill:#E5E7EB,stroke:#6B7280,color:#111827
  class EXT,PATCH,POL,STT,VIS agent
  class V,CHO decision
  class IN,CARD,FORM,PH client
  class CAN,HAND term
```

---

## 4. Zoom B — Agents 3 → 4 → 2 After Confirmation

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":35,"rankSpacing":55,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  START(["Ticket GRV id confirmed"])

  subgraph RAG["AGENT 3 · RAG CASE MEMORY"]
    direction TB
    Q["Build query<br/>scrubbed canonical text"]
    E["Embed<br/>multilingual model"]
    S["Vector search<br/>top 20"]
    R["Re-rank<br/>similarity · category · location · recency"]
    ST["Stats in code<br/>support · resolution rate · median days"]
    SY["LLM synthesis<br/>cites case ids only"]
    EP["Evidence Pack"]
    Q --> E --> S --> R --> ST --> SY --> EP
  end

  subgraph DUP["AGENT 4 · DUPLICATE GROUPING"]
    direction TB
    C["Candidates<br/>open live tickets in window"]
    SC["Score<br/>semantic · geo · time · category · image"]
    G["Hard gates in code"]
    B{"Score band"}
    AL["Auto link<br/>0.85 and above"]
    SG["Suggest to human<br/>0.65 to 0.85"]
    SEP["Separate incident<br/>below 0.65"]
    C --> SC --> G --> B
    B --> AL
    B --> SG
    B --> SEP
  end

  subgraph POL["AGENT 2 · POLICY GATE"]
    direction TB
    ML["Category Master lookup<br/>source of truth"]
    FL{"Sensitive or<br/>Identity-Hiding?"}
    RES["HUMAN_REVIEW_RESTRICTED<br/>rules R-01 / R-02"]
    HINT{"Text hint<br/>sensitive?"}
    HR2["HUMAN_REVIEW<br/>rule R-06"]
    CC["LLM category cross-check"]
    CF["Final confidence<br/>min of scores × RAG support"]
    TH{"Thresholds"}
    HR3["HUMAN_REVIEW<br/>rule R-05"]
    AR["AUTO_RESOLVE<br/>routine · precedent supports"]
    ARO["AUTO_ROUTE<br/>human owns closure"]
    ML --> FL
    FL -->|"Yes"| RES
    FL -->|"No"| HINT
    HINT -->|"Yes"| HR2
    HINT -->|"No"| CC
    CC --> CF --> TH
    TH -->|"below review floor"| HR3
    TH -->|"all auto conditions met"| AR
    TH -->|"otherwise"| ARO
  end

  OUT["Decision recorded<br/>rule id · confidence · cases · reasoning"]
  A6["AGENT 6 · ACTION LAYER"]

  START --> RAG
  RAG --> DUP
  DUP --> POL
  POL --> OUT
  OUT --> A6

  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef decision fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef human fill:#FFE4E6,stroke:#E11D48,color:#4C0519
  classDef term fill:#E5E7EB,stroke:#6B7280,color:#111827
  class SY,CC agent
  class B,FL,HINT,TH decision
  class RES,HR2,HR3,SG human
  class START,A6,OUT,EP term
```

---

## 5. Zoom C — Agent 6: Action Layer

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":35,"rankSpacing":60,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  DEC["Decision or event<br/>routed · resolved · escalated · disputed"]
  PLAN["Action planner<br/>rule-based plan<br/>optional LLM plan, validated"]
  GATE["TOOL GATEWAY"]
  CK1["Allowlist and<br/>schema validation"]
  CK2["AuthZ and guardrails<br/>no AI close on sensitive<br/>identity redaction"]
  TIER{"Risk tier"}
  APR["Approval request<br/>Command Center"]
  HUM{"Human decides"}
  REJ(["Rejected and logged"])
  EXEC["Execute tool<br/>SIMULATED or LIVE driver"]

  DEC --> PLAN --> GATE --> CK1 --> CK2 --> TIER
  TIER -->|"LOW or MEDIUM"| EXEC
  TIER -->|"HIGH"| APR --> HUM
  HUM -->|"Approve"| EXEC
  HUM -->|"Reject"| REJ

  subgraph TOOLS["TOOLS"]
    direction LR
    T1["Update status<br/>and timeline"]
    T2["Assign department<br/>and assignee"]
    T3["Create or append<br/>work order"]
    T4["Notify<br/>citizen and officers"]
    T5["Webhook dispatch"]
  end
  EXEC --> TOOLS

  OB["Outbox<br/>written in same DB transaction"]
  TOOLS --> OB
  WRK["Outbox worker<br/>retry · back-off · idempotency"]
  OB --> WRK
  DLQ[("Dead letter queue<br/>alert in Command Center")]
  WRK -->|"after max attempts"| DLQ

  WH["Signed webhook<br/>HMAC · event id"]
  CHD["Channel drivers"]
  WRK --> WH
  WRK --> CHD

  DEPT[("Department system<br/>mock inbox · n8n · Zapier")]
  CB["Callback<br/>work status / done"]
  WH --> DEPT --> CB --> GATE

  INAPP["In-app realtime"]
  PUSH["Push FCM"]
  MAIL["Email<br/>SMTP or Mailtrap"]
  WA["WhatsApp<br/>Twilio sandbox or simulated"]
  CHD --> INAPP
  CHD --> PUSH
  CHD --> MAIL
  CHD --> WA

  LED[("Notification ledger<br/>one row per member ticket")]
  AUD[("Audit log and tool calls<br/>AI_SYSTEM · HUMAN")]
  LF["Langfuse spans"]
  CHD --> LED
  EXEC -.-> AUD
  EXEC -.-> LF

  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef decision fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef human fill:#FFE4E6,stroke:#E11D48,color:#4C0519
  classDef data fill:#CCFBF1,stroke:#0D9488,color:#042F2E
  classDef ext fill:#DCFCE7,stroke:#16A34A,color:#052E16
  classDef term fill:#E5E7EB,stroke:#6B7280,color:#111827
  class PLAN,GATE,EXEC,WRK agent
  class TIER,HUM decision
  class APR human
  class DLQ,LED,AUD data
  class DEPT,INAPP,PUSH,MAIL,WA,LF ext
  class DEC,REJ term
```

---

## 6. Zoom D — Resolution Loop and Agent 5 Proactive Loop

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":35,"rankSpacing":55,"curve":"basis","useMaxWidth":false}}}%%
flowchart TB
  subgraph RES["RESOLUTION AND DISPUTE LOOP"]
    direction TB
    RP["Resolution proposed<br/>auto or human"]
    NOTI["Notify each ticket owner<br/>own message · own Confirm / Dispute"]
    FB{"Citizen feedback"}
    SENS{"Sensitive<br/>ticket?"}
    HCL["Human officer closes<br/>actor = HUMAN"]
    CLS(["Ticket closed"])
    WIN{"No reply and<br/>routine and window passed?"}
    CLA(["Closed automatically<br/>never for sensitive"])
    REO["Reopen this ticket only<br/>incident marked REOPENED"]
    HRQ["Human review queue<br/>rule R-09"]

    RP --> NOTI --> FB
    FB -->|"Confirm"| SENS
    SENS -->|"No"| CLS
    SENS -->|"Yes"| HCL --> CLS
    FB -->|"Dispute"| REO --> HRQ --> RP
    FB -->|"No reply"| WIN
    WIN -->|"Yes"| CLA
    WIN -->|"No"| NOTI
  end

  subgraph PRED["AGENT 5 · PROACTIVE LOOP"]
    direction TB
    SCH["Scheduler every 15 min<br/>plus events: assigned · status change · reopen"]
    BASE["Duration baselines<br/>SQL statistics from history"]
    RISK["Risk compute in code<br/>conditional probability<br/>and transparent multipliers"]
    LV{"Escalation level"}
    L0["L0 Watch<br/>dashboard flag"]
    L1["L1 Nudge<br/>assignee"]
    L2["L2 Supervisor alert"]
    L3["L3 Department head<br/>and Admin"]
    ALR["Alert created<br/>before the breach"]
    LLMX["LLM explains why<br/>Groq or Gemini<br/>template fallback"]
    DSP["Dispatch via Agent 6<br/>notify · webhook · flag"]
    ACK{"Acknowledged<br/>in time?"}
    ACT["Supervisor acts<br/>reassign · escalate · delay notice"]
    REC["Recurrence scan<br/>same place and category"]
    CHR["Chronic flag"]
    INS["Bottleneck insights<br/>for supervisors"]

    SCH --> BASE --> RISK --> LV
    LV --> L0
    LV --> L1
    LV --> L2
    LV --> L3
    L1 --> ALR
    L2 --> ALR
    L3 --> ALR
    ALR --> LLMX --> DSP --> ACK
    ACK -->|"Yes"| ACT
    ACK -->|"No"| LV
    SCH --> REC --> CHR --> INS
  end

  RES --- PRED

  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef decision fill:#FEF3C7,stroke:#D97706,color:#451A03
  classDef human fill:#FFE4E6,stroke:#E11D48,color:#4C0519
  classDef term fill:#E5E7EB,stroke:#6B7280,color:#111827
  class RISK,LLMX,DSP agent
  class FB,SENS,WIN,LV,ACK decision
  class HCL,HRQ,ACT human
  class CLS,CLA term
```

---

## 7. Sequence — Routine Case (Auto-Route)

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"15px"},"sequence":{"actorMargin":50,"messageMargin":38,"mirrorActors":false,"useMaxWidth":false}}}%%
sequenceDiagram
  autonumber
  actor C as Citizen
  participant M as Mobile App
  participant G as FastAPI Gateway
  participant A1 as Agent 1 Intake
  participant R as Agent 3 RAG
  participant D as Agent 4 Duplicate
  participant P as Agent 2 Policy
  participant X as Agent 6 Action
  participant W as Department System
  participant N as Notification Service

  C->>M: Speaks complaint in Marathi
  M->>G: POST voice message
  G->>A1: Transcribe and extract
  A1-->>G: Draft DRF version 1
  G-->>M: Draft card
  C->>M: Confirm
  M->>G: Confirm draft
  G->>G: Create ticket GRV with status RECEIVED
  G->>R: Retrieve similar cases
  R-->>G: Evidence Pack
  G->>D: Check duplicates
  D-->>G: Linked to incident or new incident
  G->>P: Evaluate flags, confidence, evidence
  P-->>G: AUTO_ROUTE with rule id and reasoning
  G->>X: Plan and run actions
  X->>X: Guardrails and risk tier check
  X->>W: Signed webhook with work order
  X->>N: Send status updates
  N-->>M: Push, WhatsApp, email
  W-->>X: Callback work done
  X->>N: Resolution proposal
  N-->>C: Confirm or dispute
  Note over C,N: Every step is traced in Langfuse and logged as AI_SYSTEM or HUMAN in audit logs
```

---

## 8. Sequence — Sensitive Case (Kept in Human Review)

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"15px"},"sequence":{"actorMargin":50,"messageMargin":38,"mirrorActors":false,"useMaxWidth":false}}}%%
sequenceDiagram
  autonumber
  actor C as Citizen
  participant M as Mobile App
  participant G as FastAPI Gateway
  participant P as Agent 2 Policy
  participant X as Agent 6 Action
  participant O as Sensitive Cell Officer
  participant N as Notification Service

  C->>M: Reports harassment by voice
  M->>G: Draft confirmed
  G->>P: Evaluate with Category Master
  P-->>G: HUMAN_REVIEW_RESTRICTED, rule R-01 and R-02
  G->>X: Plan restricted actions only
  X->>X: Assign Sensitive Cell, mask reporter identity
  X->>N: Generic update, no details in preview
  N-->>M: You have an update on your ticket
  X-->>O: Restricted queue item with policy gate panel
  O->>G: Review evidence and similar cases
  O->>G: Request more info from citizen
  G->>N: Question to citizen, identity stays hidden
  N-->>C: Officer question in chat
  C->>M: Replies by voice or text
  O->>G: Resolve case as HUMAN
  G->>N: Resolution notice
  N-->>C: Confirm or dispute
  C->>M: Confirm
  O->>G: Close ticket as HUMAN
  Note over P,X: AI_SYSTEM can never close a sensitive ticket. The gateway rejects it and logs the attempt
```

---

## 9. State Machines

### 9.1 Ticket

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"}}}%%
stateDiagram-v2
  direction TB
  [*] --> RECEIVED: citizen confirms draft
  RECEIVED --> IN_REVIEW: human review or restricted
  RECEIVED --> ASSIGNED: auto route
  RECEIVED --> RESOLVED_PENDING_CITIZEN: auto resolve, routine only
  IN_REVIEW --> ASSIGNED: officer accepts or reroutes
  IN_REVIEW --> RESOLVED_PENDING_CITIZEN: officer resolves
  ASSIGNED --> IN_PROGRESS: department starts work
  IN_PROGRESS --> PENDING_CITIZEN: info requested, SLA clock paused
  PENDING_CITIZEN --> IN_PROGRESS: citizen replies
  IN_PROGRESS --> RESOLVED_PENDING_CITIZEN: resolution proposed
  RESOLVED_PENDING_CITIZEN --> CONFIRMED: citizen confirms
  RESOLVED_PENDING_CITIZEN --> REOPENED: citizen disputes
  RESOLVED_PENDING_CITIZEN --> CLOSED_AUTO: window passed, routine only
  CONFIRMED --> CLOSED: human or rule allowed
  REOPENED --> IN_REVIEW: always human review
  CLOSED --> [*]
  CLOSED_AUTO --> [*]
```

### 9.2 Draft (Agent 1)

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"}}}%%
stateDiagram-v2
  direction LR
  [*] --> COLLECTING
  COLLECTING --> EXTRACTING: text or audio received
  EXTRACTING --> ASKING_FOLLOWUP: critical detail missing
  ASKING_FOLLOWUP --> COLLECTING
  EXTRACTING --> DRAFT_READY: draft card shown
  DRAFT_READY --> ATTACHING: add or remove photo
  ATTACHING --> DRAFT_READY
  DRAFT_READY --> PATCHING: modify by chat
  PATCHING --> DRAFT_READY: version plus 1
  DRAFT_READY --> EDITING: modify manually
  EDITING --> POLISHING: save
  POLISHING --> DRAFT_READY: version plus 1
  DRAFT_READY --> SUBMITTED: confirm creates ticket
  DRAFT_READY --> CANCELLED: cancel
  DRAFT_READY --> EXPIRED: 24 h inactivity
  SUBMITTED --> [*]
  CANCELLED --> [*]
  EXPIRED --> [*]
```

---

## 10. Data Model (core tables)

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"15px"}}}%%
erDiagram
  CITIZEN ||--o{ DRAFT : starts
  CITIZEN ||--o{ TICKET : owns
  DRAFT ||--o| TICKET : "confirmed as"
  DRAFT ||--o{ ATTACHMENT : has
  TICKET ||--o{ ATTACHMENT : has
  TICKET ||--o{ TIMELINE_EVENT : records
  TICKET ||--o{ POLICY_DECISION : evaluated
  TICKET ||--o{ RISK_ASSESSMENT : assessed
  TICKET ||--o{ NOTIFICATION : receives
  TICKET ||--o{ INCIDENT_MEMBER : "linked via"
  INCIDENT ||--|{ INCIDENT_MEMBER : groups
  INCIDENT ||--o| WORK_ORDER : "one per incident"
  INCIDENT ||--o{ ALERT : raises
  CATEGORY_MASTER ||--o{ TICKET : classifies
  DEPARTMENT ||--o{ CATEGORY_MASTER : owns
  DEPARTMENT ||--o{ OFFICER : employs
  OFFICER ||--o{ TICKET : assigned
  CATEGORY_MASTER ||--o{ GRIEVANCE_HISTORY : "past cases of"
  TICKET ||--o{ TOOL_CALL : "actions on"
  TOOL_CALL ||--o{ AUDIT_LOG : logged
  WEBHOOK_TARGET ||--o{ OUTBOX_EVENT : receives
  OUTBOX_EVENT ||--o{ NOTIFICATION : produces

  CITIZEN {
    string citizen_id PK
    string pseudonym
    string language
    string channels
  }
  DRAFT {
    string draft_id PK
    int version
    string status
    string payload_json
    float confidence
  }
  TICKET {
    string ticket_id PK
    string draft_id FK
    string incident_id FK
    string category_id FK
    string status
    string urgency
    datetime sla_deadline
    boolean restricted
  }
  INCIDENT {
    string incident_id PK
    string root_ticket_id
    string status
    int member_count
    int priority_score
  }
  INCIDENT_MEMBER {
    string incident_id FK
    string ticket_id FK
    string link_type
    float dup_score
  }
  CATEGORY_MASTER {
    string category_id PK
    string category
    string subcategory
    int sla_days
    boolean sensitive
    boolean identity_hiding
  }
  GRIEVANCE_HISTORY {
    string case_id PK
    string category_id FK
    string complaint_text
    date submitted_at
    date resolved_at
    string resolution_text
  }
  POLICY_DECISION {
    string decision_id PK
    string ticket_id FK
    string decision
    string rule_applied
    float confidence
  }
  RISK_ASSESSMENT {
    string assessment_id PK
    string ticket_id FK
    float risk
    string band
    float data_confidence
  }
  WORK_ORDER {
    string work_order_id PK
    string incident_id FK
    string department
    string status
  }
  ALERT {
    string alert_id PK
    string incident_id FK
    string level
    string state
  }
  NOTIFICATION {
    string notification_id PK
    string ticket_id FK
    string channel
    string status
  }
  OUTBOX_EVENT {
    string event_id PK
    string target_id FK
    string status
    int attempts
  }
  TOOL_CALL {
    string call_id PK
    string tool
    string risk_tier
    string idempotency_key
  }
  AUDIT_LOG {
    string audit_id PK
    string actor
    string model
    float confidence
    string reasoning
    string trace_id
  }
  ATTACHMENT {
    string att_id PK
    string sha256
    string file_uri
    boolean contains_faces
  }
```

Vector Memory (pgvector or Qdrant) holds two collections: `grievances_v1` (history and live cases) and `grievance_images_v1` (photo captions and optional visual vectors), each point linked to the rows above by `case_id` / `att_id`.

---

## 11. Deployment

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":40,"rankSpacing":70,"curve":"basis","useMaxWidth":false}}}%%
flowchart LR
  subgraph DEV["DEVICES"]
    PH["Citizen phone<br/>mobile app or PWA"]
    PC["Officer browser<br/>Command Center"]
  end

  subgraph HOST["DOCKER COMPOSE HOST"]
    NGX["Reverse proxy<br/>HTTPS"]
    WEBAPP["Command Center<br/>React web build"]
    API["FastAPI app<br/>REST · SSE · agents · tool gateway"]
    WRK["Worker<br/>outbox · scheduler · SLA scans"]
    PG[("PostgreSQL<br/>with pgvector")]
    QD[("Qdrant<br/>optional vector DB")]
    FS[("Evidence storage<br/>volume or MinIO")]
    N8N["n8n<br/>workflow automation"]
  end

  subgraph EXT["EXTERNAL SERVICES"]
    LLM["Groq / Gemini APIs"]
    LFS["Langfuse<br/>cloud or self-hosted"]
    TW["Twilio WhatsApp sandbox"]
    SM["SMTP or Mailtrap"]
    FCM["FCM push"]
  end

  PH --> NGX
  PC --> NGX
  NGX --> WEBAPP
  NGX --> API
  API --> PG
  API --> QD
  API --> FS
  WRK --> PG
  API --> WRK
  API --> LLM
  API --> LFS
  WRK --> LLM
  WRK --> N8N
  WRK --> TW
  WRK --> SM
  WRK --> FCM
  TW -.->|"status callback"| NGX

  classDef client fill:#DBEAFE,stroke:#2563EB,color:#0F172A
  classDef agent fill:#EDE9FE,stroke:#7C3AED,color:#1E1B4B
  classDef data fill:#CCFBF1,stroke:#0D9488,color:#042F2E
  classDef ext fill:#DCFCE7,stroke:#16A34A,color:#052E16
  class PH,PC,WEBAPP client
  class API,WRK,NGX,N8N agent
  class PG,QD,FS data
  class LLM,LFS,TW,SM,FCM ext
```

---

## 12. Observability and Audit Trace

The brief requires a live trace showing: **Intake Agent → Vector RAG → Policy Agent → Decision → Webhook / Notification Action**. One Langfuse trace per ticket carries all spans.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":35,"rankSpacing":55,"curve":"basis","useMaxWidth":false}}}%%
flowchart LR
  subgraph T1["Intake spans"]
    direction TB
    S1["stt"] --> S2["language_detect"] --> S3["extraction_agent"] --> S4["validation"]
    S4 --> S5["patch / polish / image_attach"] --> S6["citizen_confirm"]
  end
  subgraph T2["RAG spans"]
    direction TB
    R1["rag_build_query"] --> R2["rag_embed"] --> R3["rag_vector_search"] --> R4["rag_rerank"] --> R5["rag_synthesis"]
  end
  subgraph T3["Duplicate spans"]
    direction TB
    D1["dedup_candidates"] --> D2["dedup_score"] --> D3["dedup_gates"] --> D4["dedup_decision"]
  end
  subgraph T4["Policy spans"]
    direction TB
    P1["master_lookup"] --> P2["flag_check"] --> P3["category_crosscheck"] --> P4["confidence_calc"] --> P5["decision with rule id"]
  end
  subgraph T5["Action spans"]
    direction TB
    X1["plan_actions"] --> X2["tool name"] --> X3["outbox_enqueue"] --> X4["webhook_send"] --> X5["notify channel"]
  end
  subgraph T6["Predictive spans"]
    direction TB
    Y1["scan"] --> Y2["risk_compute"] --> Y3["level_decision"] --> Y4["llm_explain"] --> Y5["alert_dispatch"]
  end

  T1 --> T2 --> T3 --> T4 --> T5
  T6 -.-> T5

  LF[("Langfuse<br/>public dashboard link")]
  AUD[("audit_log<br/>actor · model · confidence<br/>timestamp · reasoning · trace_id")]
  T5 --> LF
  T5 --> AUD

  classDef data fill:#CCFBF1,stroke:#0D9488,color:#042F2E
  class LF,AUD data
```

---

## How to Keep the Diagrams Readable

| Tip | Detail |
|---|---|
| **Use the zoom pages** | Page 2 is the one-page overview. For slides and the README, use pages 1, 3, 4, 5 and 6 individually |
| **Render and export** | Paste any block into mermaid.live, export **SVG** or **PNG at 2x–3x scale** for your presentation and README |
| **GitHub** | Renders Mermaid in `.md` files automatically; click the diagram to enlarge |
| **VS Code / IDE** | Install a Mermaid Markdown preview extension; use the preview in a wide editor column |
| **Font size** | Change `"fontSize":"16px"` in the `%%{init: ...}%%` line at the top of each block (14–18px works well) |
| **Spacing** | Raise `nodeSpacing` and `rankSpacing` in the same line if boxes feel cramped |
| **Label length** | Keep labels to 2–3 short lines using `<br/>`; move detail into the agent files |
| **Dark slides** | The pastel fills with dark text stay readable on both light and dark backgrounds |
| **Presentation** | For the pitch, show page 1 (layers), page 2 (master flow), page 7 (routine sequence) and page 8 (sensitive sequence) |
