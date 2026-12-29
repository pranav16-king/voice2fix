# Voice2Fix — Feature review, SDLC alignment and USP

## Executive conclusion

Voice2Fix is a multilingual civic grievance workflow platform. Its strongest demonstrable proposition is the combination of citizen-confirmed voice/text intake, evidence-informed routing, incident grouping, proactive SLA prediction and a traceable officer-to-citizen resolution loop.

The six core capabilities have substantial code support. Several mandatory extensions have partial building blocks. The biggest functional uncertainties are complete live schema migration, dependency-aware departmental work and hand-off loops, robust offline submission recovery, and the depth of field-evidence review. A working route or screen alone does not establish full SDLC acceptance.

## Review basis and limits

- Reviewed the fork at commit [2301276](https://github.com/anikettambe7777-cyber/voice2fix/tree/23012765f7ba4213a8afd407cc3262738c9e374c), including the repository tree, major agent implementations, API routes, data models, key UI components, selected tests and documentation.
- Compared against the supplied HackFusion SDLC blueprint, its six core capabilities, seven extensions and phase deliverables.
- This is a static functional review. The application, tests, external integrations and physical devices were not run for this review. Test files and historical reports do not establish a fresh passing result.
- The security-focused extension was not assessed. No conclusion is made about its compliance.
- Some documentation is older than the current code. For example, [database.py](https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/core/database.py) describes MongoDB Atlas-only sessions, while [docs/README.md](https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/docs/README.md) describes SQLAlchemy. Confirm deployment configuration before presenting the stack.

## Product feature inventory

| Area | Features found | Evidence |
|---|---|---|
| Citizen experience | Flutter registration and account screens, multilingual chat, voice capture and playback, 3D companion, draft editing, location entry/GPS, photo attachments, confirmation, history, resolution confirmation and disputes | [Chat API][chat], [mobile chat][mobile], [grievances API][grievances] |
| Voice experience | Streaming transcription, voice sessions, turn handling, speech playback and reconnect-related client behavior. Recognition quality and device behavior depend on configuration and hardware. | [Voice API][voice], [streaming STT][voicews], [mobile voice screen][mobilevoice] |
| Intake and taxonomy | Structured drafts, missing details, category matching, draft revisions, conversational intent and manual edits. Confirmation returns an existing ticket for an already submitted draft. | [Intake agent][intake], [classification API][classification] |
| Case memory | Historical and live case indexing, vector retrieval, reranking, case evidence and fallback behavior. Image indexing is also exposed. | [RAG agent][rag], [vector service][vector] |
| Policy and prioritization | Category Master mapping, confidence and review decisions, configurable policy thresholds, priority factor snapshots and simulation. Priority code weights severity 40%, urgency 25%, safety risk 20%, service impact 15%. | [Policy agent][policy], [priority logic][priority], [intelligence API][intel] |
| Incident management | Semantic, geographic, time, category and image signals for grouping; incident membership, suggestions, merge/split, notifications and ledger. Individual tickets remain represented. | [Duplicate agent][duplicate], [intelligence API][intel] |
| Predictive intelligence | Historical cohorts, conditional resolution estimates, Kaplan–Meier-based SLA prediction, fallback for sparse cohorts, recurrence analysis, alerts, bottlenecks and backtest endpoints. A background SLA worker is started outside test mode. | [Prediction statistics][stats], [predictive agent][predict], [application startup][main] |
| Officer command centre | Overview, review queue, case workspace, evidence, historical cases, maps, duplicate groups, policy configuration, predictive views, action/outbox and audit/trace screens. | [Case workspace][case], [evidence UI][evidence], [policy UI][policyui], [prediction UI][predictui] |
| Department portal | Department context, dashboard, work orders, geographic views, predictions and CSV export. Work orders can be created, accepted, updated and resolved. | [Department API][dept], [department portal][deptui], [operations API][ops] |
| Execution and communications | Action gateway, work-order actions, notifications, approval/outbox records, webhook and mock department endpoints. WhatsApp handling includes text, voice-note and image flows; external delivery requires configuration. | [Action agent][action], [operations API][ops], [WhatsApp agent][wa] |
| Records and observability | Ticket timelines, policy decisions, risk assessments, incident membership, work orders, audit records and trace IDs are represented in the data model. | [Data models][models], [operations API][ops] |
| Verification assets | Backend pytest, React Vitest and Flutter tests cover selected flows. Historical test reports provide context but may refer to earlier versions or environments. | [Pipeline tests][tests], [prediction tests][predtests], [multilingual tests][voicetests] |

## Six core capabilities

| SDLC requirement | Assessment | Evidence and acceptance work |
|---|---|---|
| 01 Conversational intake | Strong code support | Text/voice, Marathi/Hindi/English handling, editable drafts and explicit confirmation are represented. Verify noisy real-device speech, code switching and missing-field prompts end to end. [Intake][intake] |
| 02 Policy and human review | Strong functional support | Category Master fields include department, SLA and sensitivity flags. Policy evaluation records decisions and reasons. Demonstrate sensitive and low-confidence cases reaching human review without automatic rejection or closure. [Policy][policy] |
| 03 Case memory | Strong code support | Top-k precedent retrieval, ranking and evidence summaries are implemented. Demonstrate source IDs and uncertainty, and distinguish synthetic history from real cases. [RAG][rag] |
| 04 Duplicate detection | Strong code support | Composite scoring and incident membership, merge/split and per-ticket timelines are implemented. Demonstrate two reporters retaining separate IDs and receiving updates. [Duplicate agent][duplicate] |
| 05 Predictive intelligence | Strong code support | Historical cohorts, pre-deadline risk, alert creation, recurrence and bottleneck views exist. Calibrate on held-out data and show a real pre-breach alert. [Statistics][stats] |
| 06 Agentic actions | Strong code support | Work orders, assignments, status actions, notifications, outbox and trace records are implemented. Test retry and delivery outcomes in the actual configured environment. [Actions][action] |

## Seven mandatory extensions

| Extension | Assessment | Evidence and remaining work |
|---|---|---|
| 01 Live policy/schema changes | Partial | Policy configuration creates incremented versions and Category Master has a version field. The reviewed update path does not establish ordered V2→V4 schema migration, open-case deadline recalculation from original submission, new required-field prompts, rollback or replay behavior. [Policy configuration API][intel] |
| 02 Adversarial inputs | Not assessed | Security-focused assessment is outside this review. No compliance claim is made. |
| 03 Department dependencies and hand-off loops | Gap in reviewed code | Work orders and assignment exist, but the reviewed WorkOrder model does not expose dependency task IDs or a task graph. Establish parallel/blocked tasks, completion unlocks and no-progress transfer escalation with retained history. [Models][models] · [Operations][ops] |
| 04 Field verification | Partial | After-photo upload and advisory image analysis are present, and the officer UI labels image verification unverified. Full before/after comparison, metadata consistency, reused/cropped-image handling and evidence requests need acceptance evidence. [Operations][ops] · [Evidence UI][evidence] |
| 05 Silent citizens and connectivity | Partial | Persisted drafts, confirmation and notifications exist. Repeated confirmation of a submitted draft returns the existing ticket. A durable client-side offline queue, reconnect submission and urgent-silence reminders remain unverified. Voice reconnect is a separate capability. [Intake][intake] · [Mobile chat][mobile] |
| 06 Recurring hotspots | Partial to substantial | Recurrence logic groups category/locality cohorts and distinguishes incident timing; predictive views and maps exist. Verify case-ID/date evidence, uncertainty and preventive-inspection approval as one officer workflow. [Statistics][stats] · [Prediction UI][predictui] |
| 07 Reopen and missed deadlines | Partial to substantial | Citizen dispute reopens the same ticket, increments reopen count, sets a new SLA and emits notifications. Risk alerts and escalation actions exist. Verify automatic duty→supervisor→senior progression, preserved deadline history and one-time senior intervention flags. [Actions][action] · [Prediction][predict] |

## USP and positioning

**Recommended one-line USP**  
Voice2Fix turns multilingual citizen reports into traceable, evidence-informed work orders and predicts delays early, while keeping each citizen’s case and human decision authority intact.

### Four supporting differentiators

1. **Speak to structured action.** A citizen can use Marathi, Hindi or English, review the extracted details and confirm the draft. Demonstrate one mixed-language report and a correction.
2. **One incident, individual accountability.** Related reports can be grouped into an incident while each citizen retains a ticket and status history. Demonstrate two reports of the same water outage.
3. **Proactive service management.** Historical resolution patterns inform pre-deadline risk and recurrence views. Demonstrate an alert with its evidence basis and distinguish estimates from actual breaches.
4. **Closed-loop officer action.** An officer can inspect precedent and policy reasons, manage work orders and receive a citizen dispute that reopens the same ticket. Demonstrate the timeline from report to dispute.

These are product differentiators supported by the reviewed code. No competitor study was performed, so avoid claims of being the first or only platform, guaranteed resolution, or measured real-world impact.

## SDLC phase deliverables

| Phase | Present evidence | Remaining validation or deliverable |
|---|---|---|
| 0 Discovery | Problem statement and extensive agent specifications in docs | Maintain a single traceability matrix tied to acceptance tests. |
| 1 Data analysis | Seed/audit scripts, category and history models, synthetic dataset notes | Validate fresh unseen fixtures and document provenance. |
| 2 Architecture and UX | Architecture diagrams, agent workflows, web/mobile screens | Reconcile stale stack descriptions with current code. |
| 3 Backend foundation | FastAPI routes, data models, work orders, timelines, outbox | Demonstrate persistence, retries and concurrent submissions in the deployed database. |
| 4 Core AI | Intake, retrieval, policy, duplicate, action and prediction modules | Run multilingual and unseen-case evaluation with recorded results. |
| 5 Extensions 01–03 | Policy versions and work orders provide a starting point | Complete live schema changes and task dependency workflows. Extension 02 was not assessed. |
| 6 Extensions 04–07 | Photo review, drafts, recurrence and disputes exist | Complete the remaining acceptance scenarios listed above. |
| 7 UI integration | Flutter citizen app and React officer/department views | Run the full routine, sensitive and duplicate/escalation walkthroughs. |
| 8 Testing | Backend, web and mobile test files plus historical reports | Run current suites and physical-device checks; record environment, failures and latency. |
| 9 Release | Setup guides and architecture documents | Verify deployment, privacy-safe public trace, demo video and release checklist. |

## Recommended delivery order

1. Complete the policy/schema update lifecycle and dependency-aware work orders. Demonstrate an open case across V2→V4 and a blocked task that unlocks after its prerequisite.
2. Demonstrate offline submit/reconnect with a single ticket ID, reminders for incomplete drafts and urgent-case handoff.
3. Demonstrate same-ID disputes and tiered deadline escalation, including recorded deadline history.
4. Complete field-evidence review and hotspot inspection approval where acceptance evidence is missing.
5. Run the three mandatory demo flows and current automated suites. Collect real-device voice results and confirm configured integrations.

## Suggested 3-minute demo

- 0:00–0:40 — Citizen speaks a Marathi complaint, edits the draft and confirms.
- 0:40–1:20 — Officer opens the case, reviews related precedents and policy reasoning, and sees the work order.
- 1:20–2:00 — A second citizen reports the same incident. Show separate ticket IDs and the linked incident.
- 2:00–2:30 — Show a predicted SLA risk with the supporting historical basis.
- 2:30–3:00 — Citizen disputes a reported fix. Show the same ticket reopened and its timeline.

Use synthetic demo records and label simulated communications. Show only features verified in the running environment.

[chat]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/chat.py
[mobile]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/mobile/lib/features/chat/chat_provider.dart
[mobilevoice]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/mobile/lib/features/chat/voice_chat_screen.dart
[grievances]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/grievances.py
[voice]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/voice.py
[voicews]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/voice_ws.py
[intake]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/intake/agent.py
[classification]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/classification.py
[rag]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/rag/agent.py
[vector]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/services/vector.py
[policy]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/policy/agent.py
[priority]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/core/priority.py
[intel]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/intelligence.py
[duplicate]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/duplicate/agent.py
[stats]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/predictive/stats.py
[predict]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/predictive/agent.py
[main]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/main.py
[case]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/frontend/src/pages/cmd/CaseDetailPage.tsx
[evidence]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/frontend/src/pages/cmd/case/Evidence.tsx
[policyui]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/frontend/src/pages/cmd/PolicyConfigPage.tsx
[predictui]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/frontend/src/pages/cmd/PredictiveSlaPage.tsx
[dept]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/department_portal.py
[deptui]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/frontend/src/pages/dept/DepartmentPortalPage.tsx
[ops]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/api/operations.py
[action]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/agents/action/agent.py
[wa]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/whatsapp/agent.py
[models]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/app/db/models.py
[tests]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/tests/test_agents_pipeline.py
[predtests]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/tests/test_predictive_intelligence.py
[voicetests]: https://github.com/anikettambe7777-cyber/voice2fix/blob/23012765f7ba4213a8afd407cc3262738c9e374c/backend/tests/test_multilingual_voice_acceptance.py

