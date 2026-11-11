# HackFusion 2026 — Problem Statement

> **Transform a traditional submit-and-wait grievance portal into an autonomous, proactive, multi-agent redressal ecosystem.**

---

## 📜 Mission Directive: Executive Overview & Paradigm Shift

You have to build an **Agentic AI System** that transforms a traditional submit-and-wait grievance portal (college or district) into an intelligent redressal ecosystem. The system should behave like an expert grievance officer:
- Understand voice and text complaints in multiple languages.
- Consult similar past cases.
- Detect duplicates.
- Enforce sensitivity and policy rules.
- Predict delays.
- Autonomously execute backend tasks (routing, status updates, notifications) with human review wherever risk or uncertainty is high.

| ✕ Traditional Portals | ✔ HackFusion Agentic Redressal |
|---|---|
| Rigid submit-and-wait forms | Conversational intake in Marathi, Hindi & English |
| Language barriers & lost colloquial nuances | Voice-enabled messy human complaint structuring |
| Siloed departments with manual dispatch delays | Vector RAG memory referencing past precedents |
| Duplicate complaints choke queues silently | Proactive SLA breach alerts before delays occur |
| Reactive triage only after deadlines breach | Autonomous tool execution with policy gates |

---

## ⚡ Core Functional Requirements: The 6 Agentic Capabilities

Your system will be judged on its ability to autonomously orchestrate these six capabilities:

### 01. Conversational Intake (Voice + Text)
*Multimodal & Multilingual Interface*
- A natural interface (text-based and voice-based) that accepts messy, human-like complaints in **Marathi, Hindi, or English**.
- Converts complaints into a structured draft:
  - **Category**
  - **Description**
  - **Location**
  - **Urgency**
  - **Missing Details**
- **Citizen Confirmation Gate:** Must require citizen confirmation before final ticket submission.

### 02. Safety & Policy Enforcement
*Grievance Category Master Gatekeeper*
- Enforces the provided **Grievance Category Master Sheet** as its strict "Source of Truth."
- Autonomously decides whether a case can be auto-resolved or must stay under human review based on `"Sensitive"` and `"Identity-Hiding"` flags and confidence thresholds.
- **CRITICAL RULE:** **Sensitive cases must NEVER be auto-closed under any circumstances!**

### 03. Case Memory (RAG)
*Vector Store Semantic Retrieval*
- Embeds grievances in a vector store and retrieves top-$k$ similar cases from the **Mock Grievance History**.
- Retrieved cases serve as supporting evidence and precedents, not the final decision.
- Provides explainable evidence rationale to both autonomous agents and human reviewers.

### 04. Duplicate Detection & Grouping
*Semantic, Temporal & Geo Clustering (Zero Silent Drops)*
- Uses semantic similarity, geographic location, and time windows to cluster related complaints into a single root incident.
- **Zero Silent Drops:** Every grievance retains its own unique tracking reference number, individual status notifications, and updates. Never silently merge or discard a complaint.

### 05. Predictive Intelligence
*Proactive SLA Breach Escalation*
- Proactively analyzes historical resolution durations against configured department SLAs.
- Identifies tickets at high risk of deadline breach or chronic recurrence.
- Dispatches pre-emptive escalation alerts directly to department supervisors **before** the delay occurs.

### 06. Real-World Action (Tool Use)
*Autonomous Backend Execution*
- Executes state changes directly in the mock database/backend.
- Autonomously assigns responsible department assignees.
- Dispatches webhooks to trigger external workflows (e.g., mock webhooks, n8n, Zapier).
- Delivers real-time status updates via simulated communication channels (WhatsApp, Email).

---

## 📦 Data Assets & Mock Backend Environment

### A. Three Core Data Assets
1. **Asset #1: Grievance Category Master (CSV / Excel)**
   - Categories and subcategories, responsible department, default assignee, SLA days, and `"Sensitive"` / `"Identity-Hiding"` policy flags.
2. **Asset #2: Mock Grievance History (CSV / Excel)**
   - Anonymized past grievances with complaint text, category, broad location, submission/resolution dates, status, resolution text, and feedback.
3. **Asset #3: Department Directory (CSV / Excel)**
   - Departments, jurisdiction mapping, and contact channels for routing and notifications.

### B. Mock Backend & Audit Actor Requirements
1. **Mock API / Backend:** Host and serve the three data assets (no CMS provided).
2. **Full Agent Interaction:** Agents must read categories, query history, create tickets, and update status and assignment through this backend.
3. **Mandatory `AI_SYSTEM` Actor Logging:** Every AI action must be logged under a reserved `AI_SYSTEM` actor to distinguish AI vs. human actions:
   ```json
   {
     "actor": "AI_SYSTEM",
     "model": "gpt-4o / gemini",
     "confidence": 0.94,
     "timestamp": "2026-11-09T10:24:00Z",
     "reasoning": "Non-sensitive road maintenance complaint. Matched 3 historical precedents. Routed to Public Works Department."
   }
   ```

---

## 👁️ Critical Compliance: Observability & Traceability

> **"Since this is an agentic system, traceability is non-negotiable."**

1. **Integrated Platform:** Must integrate an observability platform (e.g., Langfuse, LangSmith).
2. **Chain of Thought (CoT):** Judges must clearly see:
   - How the Intake Agent communicates with the Policy Agent.
   - Which RAG cases were retrieved.
   - Why auto-resolution was approved or routed to human review.
3. **Live Trace Link:** Submissions must include a live, publicly accessible trace dashboard link.

```mermaid
flowchart LR
    A["Intake Agent (Audio/Text)"] --> B["Vector RAG Retrieval"]
    B --> C["Policy Agent (Master Gate)"]
    C --> D{"Decision Engine"}
    D -->|"Auto-Route / Resolve"| E["Webhook & Notification Action"]
    D -->|"Sensitive / Low Conf."| F["Human Review Queue"]
```

---

## 🖥️ UI Specifications & Workflow Automation

### D. User Interface Specifications
- **Citizen Chat Portal:**
  - Conversational mobile-first interface for submitting and tracking complaints.
  - Multilingual voice and text input (Marathi, Hindi, English).
  - Draft review and confirmation gate before ticket creation.
  - Ticket tracking with SLA countdown and status milestones.
- **Officer / Admin Command Center View:**
  - Triage queue displaying AI summaries, sentiment, confidence scores, policy gate reasons, duplicate clusters, and SLA escalation alerts.
  - Interactive drill-down into ticket evidence and RAG precedent matches.

### E. Workflow Automation & Dispute Loop
- **Action Dispatch:** Automatic triggering of department work-orders and escalations via webhooks or APIs.
- **Citizen Dispute Mechanism:** Citizen can confirm resolution or dispute it; raising a dispute automatically reopens the case.
- **Optional Bonus Features:** Automated email/WhatsApp notifications, GIS hotspot map, and image-based before/after verification.

---

## 🛡️ Safety & Ethics Gate: Human Oversight & Responsible AI

- **CRITICAL RULE 01 — No Automated Rejections or Liability:** AI must not automatically reject a grievance, determine legal liability, or close a sensitive case.
- **POLICY RULE 02 — Holistic Priority Scoring:** Priority must reflect severity, urgency, and affected population—not just raw submission count.
- **AUDIT RULE 03 — Full Explainability:** Every decision must show confidence score, retrieved past precedents, and exact policy rules applied.
- **ETHICS RULE 04 — No Fabricated Truths:** Do not present AI drafts, risk scores, or assessments as verified facts until human/citizen confirmation.

---

## 📊 Scoring Rubric & Evaluation Criteria (Total: 100% XP)

| # | Dimension | Weight | Focus Area |
|---|---|---|---|
| 01 | **Real-world problem understanding** | **20%** | Nuances of citizen redressal, pain points of traditional portals |
| 02 | **Technical quality & working agentic implementation** | **20%** | Autonomous tool orchestration, mock backend, state updates |
| 03 | **Innovation and appropriate AI use** | **15%** | Creative agent architecture, thoughtful integration of LLM powers |
| 04 | **Feasibility and integration potential** | **15%** | Real-world viability, webhook integration (n8n/Zapier/APIs) |
| 05 | **Security, privacy and responsible AI** | **10%** | Policy gate compliance, identity hiding, never auto-closing sensitive cases |
| 06 | **Accessibility and inclusion** | **10%** | Colloquial language intake (Marathi, Hindi, English), voice support |
| 07 | **Observability, traceability and demo quality** | **10%** | Live Langfuse/LangSmith traces, CoT transparency, walkthrough |

---

## ✅ Delivery Criteria: Submission Checklist

- [ ] **GitHub Repository:** Clean codebase with comprehensive README documenting architecture, agent setup, and mock APIs.
- [ ] **Observability Public Link:** Publicly accessible dashboard link to live agentic trace logs (e.g., Langfuse / LangSmith).
- [ ] **Demo Walkthrough Video (2 to 5 minutes):** Must demonstrate all 3 mandatory scenarios:
  1. **Scenario 1:** 1 auto-resolved / auto-routed routine grievance case.
  2. **Scenario 2:** 1 sensitive case kept in human review (identity hiding & policy gate).
  3. **Scenario 3:** 1 duplicate grouping or proactive SLA escalation scenario.

---

## 🏢 Community & Organizer Information

- **Event:** HackFusion 2026
- **Host Institution:** Shri Guru Gobind Singhji Institute of Engineering and Technology (SGGS IE&T), Vishnupuri, Nanded – 431 606, Maharashtra, India
- **Community:** SWAG (Software & Web Applications Guild / Developer's Club)
- **Official Links:**
  - [HackFusion Portal](https://www.hackfusion.in/)
  - [Problem Statement Details](https://www.hackfusion.in/problem-statement)
  - [Schedule](https://www.hackfusion.in/)
  - [SWAG Instagram](https://www.instagram.com/sggs_swag/)
  - [SWAG LinkedIn](https://in.linkedin.com/company/swag-developer-s-club)

---
*© 2026 HackFusion. All rights reserved.*
