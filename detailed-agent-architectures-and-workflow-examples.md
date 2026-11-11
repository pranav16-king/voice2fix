# SWAG Redressal Ecosystem — In-Depth Agent Architectures & Workflow Solution Examples

> **Document Type:** Comprehensive Architectural Blueprint & End-to-End Workflow Solutions  
> **System Name:** SWAG (Smart Workflow Agentic Grievance Redressal Ecosystem)  
> **Target Audience:** HackFusion Judges, Technical Evaluators, System Architects, Municipal Commissioners, and Lead Engineers.

---

# SECTION 1: DETAILED ARCHITECTURES OF THE 6 AGENTIC POWERS

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                               SWAG MASTER AGENTIC PIPELINE                              │
└─────────────────────────────────────────────────────────────────────────────────────────┘
   CITIZEN INPUT (Voice / Text: Marathi, Hindi, English)
        │
        ▼
   [AGENT 1: Conversational Intake Agent]
        │ ── STT (Whisper) + Devanagari Normalization + LLM Schema Extraction
        ▼
   DRAFT CARD (DRF-YYYYMMDD-NNNN) ──► [Citizen Confirmation Gate] ──► Confirmed?
                                                                        │ YES
        ┌───────────────────────────────────────────────────────────────┘
        ▼
   TICKET GENERATED (GRV-YYYYMMDD-NNNN)
        │
        ├────────────────────────────────────────┬────────────────────────────────────────┐
        ▼                                        ▼                                        ▼
   [AGENT 3: Case Memory (RAG)]             [AGENT 4: Duplicate Clusterer]           [AGENT 5: Predictive SLA]
    - Dense Vector Search (ChromaDB)         - Spatio-Temporal-Semantic Metric        - Historical Baseline (P75/P90)
    - Top-k Historical Precedents            - Zero Silent Drops (GRV Link)           - Empirical Hazard P(Breach)
    - Precedent Synthesis Rationale          - Incident Aggregation (INC)             - Pre-emptive Alert Generation
        │                                        │                                        │
        └────────────────────────────────────────┼────────────────────────────────────────┘
                                                 ▼
                                    [AGENT 2: Policy Guard]
                                     - Source of Truth: Category Master
                                     - Hard Rules: Sensitive / Identity-Hiding
                                     - Strict Rule: Sensitive NEVER Auto-Closed
                                     - Decision: AUTO_RESOLVE / AUTO_ROUTE / HUMAN_REVIEW
                                                 │
                                                 ▼
                                    [AGENT 6: Action & Tool Gateway]
                                     - Allowlisted Tool Execution (FastAPI Backend)
                                     - State Mutation in Mock Database
                                     - Department Assignment & Work Orders
                                     - Webhooks (n8n/Zapier) & Omnichannel Notifications
                                     - Mandatory AI_SYSTEM Audit Logging
                                                 │
                                                 ▼
                                 [CITIZEN DISPUTE & REOPEN LOOP]
```

---

## 1.1 AGENT 1: Conversational Intake Agent (Voice + Text, Multilingual)

### 1.1.1 Architectural Overview
The Conversational Intake Agent acts as the human-facing cognitive gateway for the redressal ecosystem. Its primary objective is to ingest unstructured, messy, colloquial complaints submitted via voice notes or typed text across Marathi, Hindi, and English (including code-mixed Hinglish and colloquial Devanagari slang), extract an actionable, structured schema, and present it back to the citizen as an editable **Draft Card**.

```
[Raw Citizen Voice Note (.ogg / .wav)]   [Unstructured Typed Message (MR / HI / EN)]
                  │                                        │
                  ▼                                        │
      [Whisper Speech-to-Text]                             │
      (Devanagari Acoustic Model)                          │
                  │                                        │
                  └───────────────────┬────────────────────┘
                                      ▼
                      [Devanagari & Colloquial Normalizer]
                      - Transliteration normalization (Romanized Marathi → Devanagari)
                      - Slang resolution (e.g., "khadde", "saaf-safai", "kachra")
                      - Audio confidence scoring & transcript verification
                                      ▼
                      [LLM Structured Extraction Engine]
                      (Gemini 2.5 Flash / Groq LLaMA-3.3-70B)
                      - Zero-shot classification against Category Master schema
                      - Named Entity Recognition (NER) for locations/landmarks
                      - Urgency inference (Low, Medium, High, Emergency)
                      - Missing Details identification
                                      ▼
                      [Draft Card Synthesis (DRF-YYYYMMDD-NNNN)]
                      - Side-by-side bilingual view (Citizen Language + English)
                      - Tappable missing detail chips
                      - Soft AI confidence label ("Draft by AI, please verify")
                                      ▼
                      [Human Confirmation Gatekeeper]
                      - CONFIRM  ──► Converts DRF to immutable GRV Ticket
                      - MODIFY   ──► Iterative re-prompting loop (v1 -> v2)
                      - CANCEL   ──► Soft-deletes draft, logs session cancellation
```

### 1.1.2 State Machine & Transition Logic
1. **`SESSION_OPENED`**: Citizen initiates chat or taps voice recorder. Session ID `SES-<ulid>` created.
2. **`AUDIO_RECORDING / TEXT_RECEIVING`**: Captures real-time audio chunk or text stream.
3. **`NORMALIZING_AND_EXTRACTING`**: STT generates verbatim transcript; normalizer harmonizes mixed dialects; LLM extracts parameters into JSON schema.
4. **`DRAFT_PENDING_CONFIRMATION`**: Draft Card `DRF-YYYYMMDD-NNNN` generated with version `v1`. System halts execution and waits for citizen input.
5. **`DRAFT_MODIFICATION`**: Citizen provides additional text/photo; draft increments version (`v2`, `v3`).
6. **`DRAFT_CONFIRMED`**: Citizen clicks **Confirm**; system transforms `DRF` into permanent ticket `GRV-YYYYMMDD-NNNN`, records citizen confirmation timestamp, and transitions to pipeline execution.
7. **`DRAFT_CANCELLED`**: Citizen clicks **Cancel**; draft marked `CANCELLED` and archived in audit ledger.

### 1.1.3 JSON Data Contract: Intake Payload
```json
{
  "draft_id": "DRF-20261110-0042",
  "version": 1,
  "session_id": "SES-01JBYZ7W9K2Q4E",
  "timestamp": "2026-11-10T08:30:15.120Z",
  "intake_channel": "VOICE_NOTE",
  "detected_language": "mr",
  "transcription": {
    "raw_audio_duration_seconds": 7.4,
    "confidence_score": 0.942,
    "verbatim_text": "आमच्या गल्लीमध्ये खूप खड्डे पडलेत, रात्री बाईक घसरून पडतात. गेट नंबर २ जवळ विष्णुपूर.",
    "normalized_english_translation": "There are many deep potholes in our lane near Gate No. 2, Vishnupuri. Two-wheelers slip and fall at night."
  },
  "structured_payload": {
    "suggested_category": "Roads & Traffic",
    "suggested_subcategory": "Potholes & Road Damage",
    "extracted_location": {
      "raw_text": "गेट नंबर २ जवळ विष्णुपूर",
      "landmark": "Gate No. 2",
      "locality": "Vishnupuri",
      "city": "Nanded",
      "ward_estimated": "Ward 4"
    },
    "urgency": "HIGH",
    "urgency_rationale": "Direct vehicular slipping hazards and risk of human bodily injury during nighttime transit.",
    "is_possibly_sensitive": false,
    "missing_details": [
      "Exact house/pole number near Gate 2",
      "Approximate depth/size of the pothole cluster"
    ]
  },
  "confidence": 0.915,
  "status": "AWAITING_CITIZEN_CONFIRMATION"
}
```

### 1.1.4 Edge Case & Failure Handlers
- **Noisy / Indecipherable Audio**: If STT confidence $< 0.60$, the agent prompts: *"We couldn't hear clearly. Could you please speak closer to the microphone or type your complaint?"*
- **Multilingual Code-Mixing**: If the citizen mixes Marathi and English (*"Gate 2 chya samor road khup kharab zala ahe"*), the LLM utilizes bilingual system prompts to preserve colloquial nuance without mistranslation.
- **Safety Bias Invariant**: The intake agent never promises resolution time or legal liability. All outputs carry the caveat: *"AI-assisted draft. Final verification required."*

---

## 1.2 AGENT 2: Safety & Policy Enforcement Gatekeeper

### 1.2.1 Architectural Overview
The Policy Guard is the non-negotiable compliance engine of the ecosystem. It enforces strict institutional governance derived from the **Grievance Category Master Sheet** (the authoritative Source of Truth). It evaluates incoming tickets against safety policies, identity-hiding directives, and confidence thresholds, making the final routing and auto-closure determination.

```
                  [Confirmed Ticket GRV-...] + [Agent 3 Vector Precedents]
                                     │
                                     ▼
                  [Category Master Database Lookup Engine]
                  - Matches Category & Subcategory against Ground Truth Sheet
                  - Retrieves Department, Assignee, SLA, Sensitive, Identity-Hiding
                                     │
                                     ▼
                  [Deterministic Hard-Coded Policy Rule Matrix]
                  ┌────────────────────────────────────────────────────────┐
                  │ Rule R-01: Is Sensitive == TRUE?                       │
                  │   ├── YES ──► Force HUMAN_REVIEW_RESTRICTED            │
                  │   │           (CRITICAL: CANNOT AUTO-CLOSE)            │
                  │   └── NO  ──► Continue Evaluation                      │
                  ├────────────────────────────────────────────────────────┤
                  │ Rule R-02: Is Identity_Hiding == TRUE?                 │
                  │   ├── YES ──► Strip PII, Encrypt Citizen ID            │
                  │   └── NO  ──► Standard Routing                         │
                  ├────────────────────────────────────────────────────────┤
                  │ Rule R-05: Confidence Score < 0.70?                    │
                  │   ├── YES ──► Route to HUMAN_REVIEW (Low Confidence)   │
                  │   └── NO  ──► Continue Evaluation                      │
                  ├────────────────────────────────────────────────────────┤
                  │ Rule R-06: Precedents Support Auto-Resolution?         │
                  │   ├── YES (Score ≥ 0.88, Standard FAQ/Certificate)     │
                  │   │     ──► Approve AUTO_RESOLVE                       │
                  │   └── NO ──► Approve AUTO_ROUTE (Active Field Work)    │
                  └────────────────────────────────────────────────────────┘
                                     │
                                     ▼
                     [Four-Way Decision Output Generator]
             ┌───────────────────────┬───────────────────────┐
             ▼                       ▼                       ▼
      [AUTO_RESOLVE]           [AUTO_ROUTE]           [HUMAN_REVIEW / RESTRICTED]
```

### 1.2.2 Hard Policy Rules Matrix (Plain Code Invariant)
The following rules are implemented in deterministic backend code and cannot be modified or bypassed by LLM prompt injection:

| Rule Code | Policy Rule Name | Evaluation Invariant | System Action |
|---|---|---|---|
| **R-01** | **Sensitive Non-Auto-Close** | If `Sensitive == TRUE` | **Permanent block on AUTO_RESOLVE.** Must route to Human Review. Even with 1.0 confidence, system rejects auto-closure. |
| **R-02** | **Identity-Hiding Firewall** | If `Identity_Hiding == TRUE` | Scrub citizen name, phone, email, and IP address. Replace with anonymous token `ANON-CITIZEN-<hash>`. |
| **R-03** | **Master Sheet Supremacy** | Any category assignment | Dept, SLA, and default assignee are strictly pulled from Category Master. LLM cannot override or re-assign. |
| **R-04** | **No Auto-Rejection** | Any complaint | AI is forbidden from issuing automated rejections or determining legal liability. Only authorized officers can reject. |
| **R-05** | **Confidence Threshold Gate** | If $\text{Confidence} < 0.70$ | Ticket tagged as ambiguous/low-confidence and placed into Supervisor Review Queue. |
| **R-06** | **Dispute Immunity Gate** | If `is_reopened_dispute == TRUE` | Case can NEVER be auto-resolved again; automatically assigned to Senior Escalation Officer. |

### 1.2.3 Policy Decision Schema
```json
{
  "ticket_id": "GRV-20261110-0118",
  "policy_evaluation_timestamp": "2026-11-10T08:30:17.840Z",
  "source_of_truth_lookup": {
    "category_master_id": "CAT-014",
    "category": "Roads & Traffic",
    "subcategory": "Potholes & Road Damage",
    "responsible_department": "Public Works Department (PWD)",
    "jurisdiction_ward": "Ward 4",
    "default_assignee_id": "OFF-PWD-042",
    "configured_sla_days": 7,
    "is_sensitive": false,
    "is_identity_hiding": false
  },
  "decision_matrix": {
    "applied_rule": "R-06_ROUTINE_AUTO_ROUTE",
    "decision": "AUTO_ROUTE",
    "auto_resolve_eligible": false,
    "auto_resolve_ineligibility_reason": "Physical infrastructure requires on-site civil works; cannot be auto-resolved via digital response.",
    "confidence_score": 0.942,
    "passed_confidence_gate": true,
    "human_review_required": false
  },
  "actor_audit": {
    "actor": "AI_SYSTEM",
    "model": "gemini-2.5-flash",
    "reasoning": "Grievance maps unambiguously to CAT-014 with 94.2% semantic confidence. Category Master flags confirm non-sensitive status. Routed directly to PWD Ward 4 field dispatch."
  }
}
```

---

## 1.3 AGENT 3: Case Memory (RAG) Vector Retrieval & Evidence Synthesizer

### 1.3.1 Architectural Overview
The Case Memory Agent equips the ecosystem with long-term episodic memory. It maintains dense vector embeddings of past resolved grievances from the **Mock Grievance History** and newly closed tickets. When a new ticket is confirmed, the RAG agent executes dense semantic search to retrieve top-$k$ relevant precedents, analyzes their resolution trajectories, and synthesizes an explainable evidence brief for officers and downstream agents.

```
[Inbound Confirmed Grievance GRV-...]
                 │
                 ▼
     [PII Sanitizer & Redactor] (Removes names, phones, vehicle numbers)
                 │
                 ▼
     [Dense Semantic Embedder] (OpenAI text-embedding-3-small / bge-large-en)
                 │
                 ▼
     [Hybrid Vector Store Retrieval (ChromaDB / pgvector)]
     - Dense Cosine Similarity Search: CosineSim(E_query, E_corpus)
     - BM25 Keyword Filter: Exact match on Ward, Equipment Type, Subcategory
     - Hard Security Filter: Exclude restricted whistleblower records (Rule G-05)
                 │
                 ▼
     [Top-k Precedent Re-Ranker & Evidence Synthesizer]
     - Extracts: Resolution Duration, Successful Resolution Text, Citizen Feedback
     - Calculates: Precedent Consistency Index & Average Resolution SLA
                 │
                 ▼
     [Explainable Evidence Dossier (Injected into Agent 2 & Command Center)]
```

### 1.3.2 Precedent Retrieval & Synthesis Schema
```json
{
  "query_ticket_id": "GRV-20261110-0118",
  "embedding_model": "text-embedding-3-small",
  "retrieval_timestamp": "2026-11-10T08:30:16.450Z",
  "retrieved_precedents": [
    {
      "case_id": "HIST-20250914-0891",
      "similarity_score": 0.894,
      "category": "Roads & Traffic > Potholes",
      "location": "Vishnupuri Main Road, near Gate 1",
      "days_to_resolve": 4,
      "status": "RESOLVED",
      "resolution_summary": "Cold-mix asphalt patch applied across 15 sq meters by PWD Road Maintenance Unit 3.",
      "citizen_rating": 4.5
    },
    {
      "case_id": "HIST-20251102-0312",
      "similarity_score": 0.852,
      "category": "Roads & Traffic > Potholes",
      "location": "Vishnupuri South Extension",
      "days_to_resolve": 6,
      "status": "RESOLVED",
      "resolution_summary": "WBM base re-compacted and bitumen topping laid.",
      "citizen_rating": 4.0
    }
  ],
  "synthesis_summary": {
    "evidence_confidence": 0.873,
    "average_historical_resolution_days": 5.0,
    "recommended_resolution_path": "Standard asphalt cold-mix patching by Ward 4 maintenance unit.",
    "disclaimer": "EVIDENCE ONLY: Historical precedents are provided for context and decision support. They do not constitute an autonomous decision."
  }
}
```

---

## 1.4 AGENT 4: Duplicate Detection & Incident Clustering (No Silent Drops)

### 1.4.1 Architectural Overview
When civic infrastructure failures occur (e.g., a burst main pipe or blackout), multiple citizens report the same issue. Traditional portals either choke under duplicate queues or silently drop subsequent complaints. Agent 4 uses a **Multi-Factor Spatio-Temporal-Semantic Clustering Engine** to link related complaints into a single **Master Incident (`INC-...`)**, dispatching a single work order while maintaining every citizen's unique ticket and individual status updates.

```
       [New Ticket GRV-B]
               │
               ▼
   [Candidate Finder Query]
   - Temporal Window Filter: |t_A - t_B| <= 72 hours
   - Spatial Proximity Filter: Haversine(loc_A, loc_B) <= 500 meters
   - Category Match: Same Subcategory (CAT-014)
               │
               ▼
   [Multi-Factor Composite Scoring Engine]
   S_composite = (w_sem * S_semantic) + (w_geo * S_spatial) + (w_temp * S_temporal)
               │
       ┌───────┴────────────────────────┐
       ▼                                ▼
   S_composite >= 0.82              S_composite < 0.82
   [AUTO-LINK TO INCIDENT]          [INDEPENDENT SINGLETON TICKET]
   - Sets ticket.incident_id        - Keeps ticket as single instance
   - Adds ticket to Incident Graph  - Dispatches isolated work order
   - Zero Silent Drop Ledger
```

### 1.4.2 Mathematical Clustering Metric
The composite clustering similarity $S_{\text{composite}} \in [0, 1]$ is computed as:
$$S_{\text{composite}} = w_{\text{sem}} \cdot \text{CosineSim}(E_A, E_B) + w_{\text{geo}} \cdot \exp\left(-\frac{d_{\text{haversine}}}{\sigma_d}\right) + w_{\text{temp}} \cdot \exp\left(-\frac{\Delta t}{\sigma_t}\right)$$

Where:
- $w_{\text{sem}} = 0.50$, $w_{\text{geo}} = 0.35$, $w_{\text{temp}} = 0.15$ (weights sum to $1.0$).
- $d_{\text{haversine}}$ is the distance between GPS coordinates or ward centroids (with decay scale $\sigma_d = 500\text{ meters}$).
- $\Delta t$ is the submission time delta (with decay scale $\sigma_t = 48\text{ hours}$).
- **Clustering Threshold:** If $S_{\text{composite}} \ge 0.82$, tickets are linked into the Incident.

### 1.4.3 Zero-Silent-Drops Ledger Architecture
Every ticket maintains its own isolated lifecycle:
```
┌────────────────────────────────────────────────────────────────────────┐
│                        INCIDENT: INC-20261110-0014                     │
│               Root Cause: 300mm Water Pipe Rupture, Ward 12             │
│            Dispatched Work Order: WO-WTR-2026-092 (1 Crew)             │
├────────────────────────────────────────────────────────────────────────┤
│ LINKED CITIZEN TICKETS (Each retains unique tracking ID & alerts):     │
│  • GRV-20261110-0081 (Rohan S., Marathi voice) ──► SMS & WhatsApp updates
│  • GRV-20261110-0089 (Pooja K., English text)  ──► In-app push alerts  │
│  • GRV-20261110-0104 (Sunil M., Hindi text)    ──► WhatsApp alerts     │
│  • GRV-20261110-0118 (Citizen #4)              ──► SMS updates         │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 1.5 AGENT 5: Predictive SLA & Recurrence Escalation Engine

### 1.5.1 Architectural Overview
Traditional grievance portals only act after an SLA deadline breaches. Agent 5 is **proactive**: it combines deterministic historical resolution statistics with real-time operational context to compute a ticket's empirical breach probability and chronic recurrence index. When breach risk exceeds safe thresholds, it dispatches an automated escalation alert to department supervisors **before** the breach occurs.

```
                   [Periodic Cron Scanner (Every 15 mins)]
                                     │
                                     ▼
                   [Fetch All Active OPEN / IN_PROGRESS Tickets]
                                     │
                                     ▼
                   [Empirical Statistical Duration Engine]
                   - Pulls Category + Ward historical SLA resolution curves
                   - Measures: Median (P50), 75th Percentile (P75), 90th Percentile (P90)
                   - Computes Elapsed Time Ratio: r = t_elapsed / SLA_allotted
                                     │
                                     ▼
                   [Conditional Breach Probability Engine]
                   P(Breach) = BaseHazard(r) + Delta_monsoon + Delta_queue_congestion
                                     │
           ┌─────────────────────────┼─────────────────────────┐
           ▼                         ▼                         ▼
   P(Breach) < 0.60          0.60 <= P < 0.80           P(Breach) >= 0.80
    [NORMAL TRACK]          [STAGE 1: WARNING]        [STAGE 2: ESCALATION]
    - Standard SLA board    - Yellow banner in UI     - High-priority Red Alert
    - Regular queue         - Supervisor notification - Auto-escalates to Exec Eng
```

### 1.5.2 Breach Risk Formula & Thresholds
The empirical breach risk $P(\text{Breach} \mid t_{\text{elapsed}}, C, W)$ is defined as:
$$P(\text{Breach}) = \min\left(1.0, \, \Phi\left(\frac{t_{\text{elapsed}} - \mu_{C,W}}{\sigma_{C,W}}\right) + \kappa_{\text{season}} + \kappa_{\text{queue}}\right)$$

Where:
- $\mu_{C,W}, \sigma_{C,W}$ are historical mean and standard deviation of resolution duration for Category $C$ in Ward $W$.
- $\kappa_{\text{season}} = +0.12$ during monsoon storm alerts.
- $\kappa_{\text{queue}} = +0.08$ if department active queue exceeds 150% normal capacity.

**Escalation Trigger Rules:**
1. **Stage 1 (Pre-breach Warning):** If $P(\text{Breach}) \ge 0.65$ and $t_{\text{elapsed}} \ge 0.50 \times \text{SLA}$.
2. **Stage 2 (Pre-emptive Supervisor Alert):** If $P(\text{Breach}) \ge 0.80$ and $t_{\text{elapsed}} \ge 0.70 \times \text{SLA}$.
3. **Chronic Recurrence Spike:** If $\ge 3$ similar incidents occurred in the same 200m zone within 30 days, tag as **CHRONIC_SYSTEMIC_FAILURE**.

---

## 1.6 AGENT 6: Autonomous Action & Tool Execution Gateway

### 1.6.1 Architectural Overview
The Action Agent is the execution engine of the system. Operating behind a strict **Tool Execution Gateway**, it translates AI and human decisions into validated state mutations, department work orders, external webhook dispatches (n8n/Zapier), and omnichannel citizen communications (SMS, WhatsApp, Email).

```
   [Decision from Policy Guard / Escalation Engine / Officer Action]
                               │
                               ▼
               [SECURITY PERIMETER: Tool Gateway]
               - Authentication & Role-Based Access Control (RBAC)
               - Tool Name Allowlist Verification (Reject Unknown Tools)
               - Schema Validation via Pydantic Models
               - Risk Tier Gatekeeper:
                   • LOW/MEDIUM  ──► Autonomous Execution
                   • HIGH        ──► Requires Human Approval Signature
                               │
                               ▼
               [Transactional Outbox & Idempotency Engine]
               - Idempotency-Key Check (Prevents duplicate SMS/Webhooks)
               - Atomic Write to Outbox Table in PostgreSQL
                               │
        ┌──────────────────────┼──────────────────────┐
        ▼                      ▼                      ▼
  [Database State]       [External Webhook]     [Notification Fan-Out]
  - Update ticket status - Signed HMAC-SHA256   - WhatsApp Cloud API
  - Assign assignee_id   - POST to n8n / Zapier - Twilio / Mock SMS
  - Insert timeline row  - Auto-retry (backoff) - SMTP Email gateway
        │                      │                      │
        └──────────────────────┼──────────────────────┘
                               ▼
               [MANDATORY AI_SYSTEM AUDIT LOGGER]
               - Writes actor, model, confidence, reasoning, trace_id
```

### 1.6.2 Allowlisted Tool Registry
1. `update_ticket_status(ticket_id, new_status, reason, actor)`
2. `assign_department_officer(ticket_id, department_id, officer_id, priority)`
3. `dispatch_webhook(endpoint_url, event_type, payload, signature_key)`
4. `send_citizen_notification(channel, recipient, template_id, template_vars)`
5. `create_work_order(incident_id, work_type, crew_assigned, sla_target)`
6. `escalate_ticket_priority(ticket_id, current_stage, target_stage, reason)`

---

# SECTION 2: END-TO-END WORKFLOW SOLUTION EXAMPLES

The following five detailed walkthroughs demonstrate the real-world operational execution of the SWAG redressal ecosystem across complex civic, safety, and operational scenarios.

---

## WORKFLOW EXAMPLE 1: Multilingual Colloquial Intake to Resolution (Civic Contaminated Water Outbreak)

### Narrative & Context
A resident of Ward 12 (Shivajinagar, Nanded) notices tap water flowing with a brownish yellow tint and a foul smell, causing mild gastrointestinal illness in two children. The citizen opens the SWAG mobile app and submits an audio voice note in colloquial Marathi.

### Step-by-Step Execution Sequence

#### Step 1: Voice Recording & Multilingual Transcription
- **Input:** Audio file `voice_rec_20261110_0915.ogg` (Duration: 8.2 seconds).
- **Audio Transcript (Marathi):** *"आमच्या नळाला गढूळ आणि पिवळं पाणी येतंय, घाण वास येतोय. दोन मुलं आजारी पडली आहेत. शिवाजीनगर गल्ली नंबर ३."*
- **Normalized English Working Draft:** *"Muddy and yellowish water is coming from our taps with a bad odor. Two children have fallen sick. Shivajinagar Lane No. 3."*

#### Step 2: Agent 1 Structured Extraction & Draft Synthesis
Agent 1 extracts entities and constructs a draft:
```json
{
  "draft_id": "DRF-20261110-0077",
  "category": "Water Supply & Sewage",
  "subcategory": "Drinking Water Contamination",
  "location": "Lane No. 3, Shivajinagar, Nanded (Ward 12)",
  "urgency": "HIGH",
  "urgency_rationale": "Public health hazard: contaminated water causing physical illness in minors.",
  "missing_details": ["Nearest water tank / main valve landmark"]
}
```
The citizen sees the Draft Card with Devanagari summary and taps **[ ✅ Confirm Draft ]**.

#### Step 3: Ticket Creation & Agent 3 Case Memory Search
Draft converts to immutable ticket **`GRV-20261110-0231`**. Agent 3 embeds the complaint and queries ChromaDB:
- **Retrieved Precedent #1 (`HIST-20250819-0112`):** *"Sewage seepage into cracked drinking water pipeline at Shivajinagar Lane 2. Repaired in 3 days."* (Similarity: 0.912).
- **Retrieved Precedent #2 (`HIST-20251004-0541`):** *"Valve chamber silt blockage causing discolored water in Ward 12. Flushed in 2 days."* (Similarity: 0.864).

#### Step 4: Agent 4 Duplicate & Incident Check
Agent 4 searches open tickets within 500m submitted in the past 24 hours:
- Finds `GRV-20261110-0210` reported 45 minutes earlier from Lane 4.
- Computes $S_{\text{composite}} = (0.5 \times 0.88) + (0.35 \times 0.95) + (0.15 \times 0.99) = 0.921 > 0.82$.
- Links `GRV-20261110-0231` to existing incident **`INC-20261110-0019`** (Water Contamination Cluster).

#### Step 5: Agent 2 Policy Gate Verification
- Category Master lookup: `CAT-041 (Drinking Water Contamination)`.
- Flags: `Sensitive = FALSE`, `Identity_Hiding = FALSE`, `SLA = 3 days`, `Dept = Water Supply Dept`.
- Decision: **`AUTO_ROUTE`** (Confidence: 0.952).

#### Step 6: Agent 6 Tool Execution & Dispatch
Tool Gateway executes:
1. `update_ticket_status("GRV-20261110-0231", "ASSIGNED")`
2. `assign_department_officer("GRV-20261110-0231", "DEPT-WATER", "ENG-DESHMUKH-W12", priority="HIGH")`
3. Dispatches Webhook to Municipal SCADA Pipeline Crew.
4. Sends Marathi WhatsApp confirmation to citizen: *"आपली तक्रार नोंदवली आहे (GRV-20261110-0231). पाणीपुरवठा विभाग घटनास्थळी पाठवला आहे."*

#### Step 7: Field Resolution & Feedback Loop
- Municipal crew repairs rusted pipe joint and flushes line. Officer marks incident resolved.
- Fan-out engine delivers automated notification to citizen.
- Citizen clicks **[ Confirm Resolution: 5 Stars ]** in the app. Case archived.

---

## WORKFLOW EXAMPLE 2: High-Stakes Sensitive & Identity-Hiding Grievance (Hostel Harassment / Ragging)

### Narrative & Context
A first-year engineering student experiences verbal intimidation and physical ragging in the campus hostel block. Terrified of retaliation, the student submits a complaint requesting absolute anonymity.

### Step-by-Step Execution Sequence

#### Step 1: Conversational Intake with Safety Detection
- **Input Text:** *"Hostel B madhe ratri 3rd year che mul yeun ragging kartat. Nav sangitla tar maraychi dhamki dili ahe. Please help pan maza nav konalach deu naka."*
- **English Extraction:** *"3rd-year students are conducting ragging in Hostel B at night. They threatened violence if I reveal my name. Please help but do not disclose my identity to anyone."*
- **Agent 1 Flag:** Sets `is_possibly_sensitive: true`.

#### Step 2: Citizen Confirms Identity Protection
The citizen reviews the draft card, which clearly states:
> 🔒 **Identity Protection Active:** Your name, phone number, and contact info will be permanently masked from regular department officers and public boards.

The student clicks **[ ✅ Confirm Draft ]**. Draft becomes **`GRV-20261110-0304`**.

#### Step 3: Agent 2 Policy Guard Hard Gate Enforcement
Agent 2 matches Category Master:
- Category ID: `CAT-001 (Campus Safety > Ragging / Harassment)`.
- Source of Truth flags: `Sensitive = TRUE`, `Identity_Hiding = TRUE`.
- **CRITICAL HARD RULE R-01 TRIGGERED:**
  $$\text{Sensitive} = \text{TRUE} \implies \text{AUTO\_RESOLVE IS PERMANENTLY FORBIDDEN}$$
- **IDENTITY HIDING RULE R-02 TRIGGERED:**
  - Citizen name replaced with `ANON-STUDENT-9912`.
  - Phone and student ID encrypted using public key into vault hash `vault://keys/restricted/enc_77a2`.
  - Stripped of GPS lat/long precision (coarsened to Campus Zone).

#### Step 4: Decision & Restricted Routing
- Decision: **`HUMAN_REVIEW_RESTRICTED`**.
- Ticket completely hidden from the General Staff Dashboard.
- Placed exclusively in the **Restricted Proctorial Safety Cell Queue**, accessible only by authenticated Proctorial Board members.

#### Step 5: Agent 6 Restricted Notification & Audit
- Webhook dispatched exclusively to the secure Internal Complaints Committee (ICC) endpoint.
- Audit trail logged under `actor: "AI_SYSTEM"`:
```json
{
  "actor": "AI_SYSTEM",
  "model": "gemini-2.5-flash",
  "confidence": 0.985,
  "timestamp": "2026-11-10T09:45:12.301Z",
  "reasoning": "CAT-001 hard flags enforced: Sensitive=TRUE, Identity_Hiding=TRUE. Auto-closure locked out. Citizen PII sanitized and routed to Restricted Proctorial Queue."
}
```

---

## WORKFLOW EXAMPLE 3: Multi-Party Public Hazard Duplicate Clustering with Zero Silent Drops (Fallen 11kV Power Cable)

### Narrative & Context
During heavy monsoon winds, a tree branch falls on an 11kV overhead electrical wire in Sector 4, snapping the wire onto the road and sparking dangerously. Within 45 minutes, four different citizens in the vicinity report the hazard using the SWAG app in English, Marathi, and Hindi.

### Step-by-Step Execution Sequence

#### Step 1: Staggered Inbound Complaints
1. **09:00 AM (`GRV-0401`):** English — *"High voltage electric wire snapped and hanging on Main Road Sector 4 near petrol pump, sparks visible!"*
2. **09:12 AM (`GRV-0402`):** Marathi — *"सेक्टर ४ मध्ये विजेची तार तुटून रस्त्यावर पडली आहे, आग लागण्याची शक्यता आहे."*
3. **09:28 AM (`GRV-0403`):** Hindi — *"पेट्रोल पंप के पास बिजली का तार गिर गया है, तुरंत लाइट बंद करो!"*
4. **09:41 AM (`GRV-0404`):** English — *"Snapped live wire sparking near Sector 4 fuel station."*

#### Step 2: Agent 4 Dynamic Clustering Graph
- When `GRV-0401` arrives, it initializes **Master Incident `INC-20261110-0088`** (Hazardous Live Wire Outage).
- For `GRV-0402`, `GRV-0403`, and `GRV-0404`, Agent 4 computes composite scores:
  - $S_{\text{composite}}(0401, 0402) = 0.931$
  - $S_{\text{composite}}(0401, 0403) = 0.915$
  - $S_{\text{composite}}(0401, 0404) = 0.962$
- All scores exceed threshold ($0.82$).

#### Step 3: Zero Silent Drop Guarantee
- **Invariant:** Neither `GRV-0402`, `0403`, nor `0404` are deleted or merged into `0401`.
- Database links all 4 tickets: `ticket.incident_id = 'INC-20261110-0088'`.
- All 4 citizens hold unique tracking numbers on their mobile phones.

#### Step 4: Agent 6 Consolidated Emergency Dispatch
- Dispatches **ONE** high-priority Emergency Work Order (`WO-PWR-9912`) to MSEDCL Rapid Feeder Trip & Repair Squad.
- Feeder sub-station immediately executes emergency circuit breaker trip for Sector 4 grid.

#### Step 5: Synchronized Fan-Out Citizen Notification
When the electrical squad begins line replacement, the fan-out ledger dispatches synchronized status updates to all 4 citizens in their respective chosen languages:
- Citizen 1 (EN): *"Update on your report GRV-0401: Emergency MSEDCL team is on-site repairing snapped 11kV wire. Power isolated."*
- Citizen 2 (MR): *"आपल्या तक्रारीची स्थिती GRV-0402: महावितरण पथक घटनास्थळी हजर असून दुरुस्ती सुरू आहे."*

---

## WORKFLOW EXAMPLE 4: Proactive Predictive SLA Breach Escalation & Supervisor Intervention (Underground Drainage Choke)

### Narrative & Context
A market association lodges a complaint regarding a major underground sewer choke in a low-lying commercial zone. The configured department SLA for sewer unblocking is **5 days (120 hours)**.

### Step-by-Step Execution Sequence

#### Step 1: Intake and Routine Routing
- Ticket **`GRV-20261110-0512`** confirmed on Monday at 09:00 AM.
- Mapped to `Drainage & Sewerage Dept`, SLA = 120 hours.

#### Step 2: Agent 5 Background Risk Evaluation
At Hour 48 (Wednesday 09:00 AM), elapsed time ratio $r = 48 / 120 = 0.40$.
Agent 5 scans historical performance for Ward 8 commercial zone:
- Historical median resolution duration $\mu = 94\text{ hours}$.
- Historical breach rate for this category in monsoon season is **64%**.
- Agent 5 measures queue congestion: Sanitation division suction jet machine is under maintenance; current active backlog is 185% normal capacity.

#### Step 3: Conditional Breach Calculation
$$P(\text{Breach}) = \Phi\left(\frac{48 - 94}{22}\right) + 0.12_{\text{rain}} + 0.08_{\text{backlog}} = 0.712 + 0.12 + 0.08 = 0.912 \quad (91.2\%)$$

#### Step 4: Autonomous Pre-Breach Escalation Alert
Because $P(\text{Breach}) = 0.912 > 0.80$ and $r \ge 0.40$, Agent 5 issues a **Pre-emptive Stage 2 Escalation Alert** 72 hours *before* deadline breach!
- Notification generated for Executive Engineer:
  > ⚠️ **PREDICTIVE SLA BREACH WARNING:** Ticket GRV-0512 has a 91.2% probability of SLA breach due to high ward backlog and suction machine downtime. Immediate resource reallocation recommended.

#### Step 5: Supervisor Bottleneck Resolution
- The Executive Engineer receives the alert and re-allocates a high-capacity suction jet machine from neighboring Ward 2.
- The sewer is unblocked and cleaned by Thursday 02:00 PM (Elapsed time: 77 hours).
- **Outcome:** Case resolved well within the 120-hour SLA, entirely avoiding sewage overflow into retail stores and public health penalties.

---

## WORKFLOW EXAMPLE 5: Citizen Dispute & Automated Reopen Closed-Loop Workflow

### Narrative & Context
A resident reports a large, dangerous pothole outside a school gate. A road repair contractor visits the site, dumps loose gravel into the hole without asphalt compaction or bitumen sealing, marks the job as "Resolved" on the field app, and uploads a photo of the gravel pile.

### Step-by-Step Execution Sequence

#### Step 1: Field Resolution Notification
The municipal system updates ticket **`GRV-20261110-0619`** to `RESOLVED`.
The citizen immediately receives an automated mobile prompt:
> 🔔 **Grievance Marked Resolved:** The Municipal Road Department has marked your pothole complaint as resolved.  
> *Did this solve your problem?*  
> `[ ✅ Yes, Confirm Resolution ]` &nbsp;&nbsp;&nbsp;&nbsp; `[ ❌ No, Dispute Resolution ]`

#### Step 2: Citizen Inspects and Lodges Dispute
The citizen inspects the site, sees uncompacted loose gravel that makes bicycles skid, takes a photograph, and clicks **[ ❌ No, Dispute Resolution ]**.
- Reason entered: *"Only loose gravel was dumped. No tar or asphalt was laid. Bikes are slipping."*
- Counter-evidence attached: `photo_dispute_gravel.jpg`.

#### Step 3: Closed-Loop Reopen Trigger & Hard Gate
Agent 6 intercepts the dispute webhook:
- **HARD SAFETY RULE R-09 ENFORCED:** Disputed tickets can **NEVER be auto-resolved again**.
- Ticket state changed: `RESOLVED ──► REOPENED_DISPUTED`.
- Priority escalated: `MEDIUM ──► CRITICAL_LEVEL_2`.
- Category Master reassignment: Re-assigned from junior contractor directly to **Senior Quality Inspection Auditor (AUD-ROAD-004)**.

#### Step 4: Auditor Inspection & Enforcement
- The Senior Auditor visits the school gate, inspects the loose gravel, fails the contractor's work order, and issues a formal penalty notice.
- Proper bitumen hot-mix compaction is completed within 24 hours.
- Citizen receives re-verification prompt, inspects the finished blacktop, and confirms resolution with a 5-star rating.
- Full trace logged in Langfuse showing the complete dispute reopen cycle.
