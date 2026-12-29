# Voice2Fix SDLC gap analysis

## Scope and evidence

Compared the supplied HackFusion SDLC blueprint with the local Voice2Fix feature inventory, which identifies [commit 96a50dc](https://github.com/pranav16-king/voice2fix/tree/96a50dcdfd73b3360861d90a2e8a44c624df418b). GitHub returned 404 through the connector and direct network access failed. The original repository was inaccessible during the analysis. The fork was not independently reviewed. The inventory describes code coverage, with some API-only routes, and reports no end-to-end testing.

**Partial** means related functionality is documented but the complete SDLC acceptance behavior is unverified. **Not evidenced** means the inventory does not establish the feature. Neither status proves absence from the repository. Security-focused assessment is outside this review.

## Core capabilities

| Requirement | Classification | Evidence and remaining acceptance gap |
|---|---|---|
| 01 Conversational intake | Partial | Flutter voice/chat, English/Hindi/Marathi, transcription, draft editing and confirmation are documented. Verify noisy speech, required-field clarification and that submission always waits for confirmation. |
| 02 Policy and safety gate | Partial | Policy evaluation/configuration, category master and review queue are listed. Verify authoritative category/department/SLA mapping, confidence routing and sensitive-case human decisions across lifecycle paths. Security assessment excluded. |
| 03 Case memory | Partial | RAG retrieval, indexing and case history search are listed. Verify top-k IDs, similarity, resolution and rationale are visible as advisory evidence. |
| 04 Duplicate detection | Partial | Dedup suggestions, incident merge/split, ledger and notifications are listed. Verify semantic, geographic and temporal scoring together and independent citizen IDs/status after grouping. |
| 05 Predictive intelligence | Partial | Risk scans, explanations, backtests, recurrence and bottleneck views are listed. Verify historical-duration-based pre-breach alerts and separate actual-deadline handling. |
| 06 Agentic backend actions | Partial | Work orders, assignments, approvals, outbox, mock webhooks and audit traces are listed. Verify retry behavior, consistent actor attribution and end-to-end simulated notifications. |

## Mandatory extensions

| Extension | Classification | Gap or verification needed |
|---|---|---|
| 01 Live policy/schema changes | Not evidenced in full | Policy config and simulation exist in the inventory. No documented V2→V4 sequence, open-case migration, deadline recalculation from original submission, new-field prompts or invalid/repeated update outcomes. |
| 02 Adversarial inputs and prompt injection | Not assessed | Security-focused review excluded. No conclusion about implementation. |
| 03 Department dependencies and hand-off loops | Not evidenced in full | Work-order creation, status and assignment are documented. Dependency graphs, parallel tasks, blocked/unblocked transitions and repeated-transfer escalation are not established. |
| 04 Field verification | Partial | Photo attachments and image indexing are documented. Before/after comparison, metadata assessment, uncertainty, requests for further evidence and human review are not established. |
| 05 Silent citizens and poor connectivity | Partial | Drafts, resume, confirmation and notifications are documented. Offline pending queue, reconnect retry with one reference, reminders and urgent silent-case escalation are not established. |
| 06 Recurring hotspots and root causes | Partial | Map, recurrence flags, predictive views and bottlenecks are documented. Distinguishing repeated reports of one event from separate recurring events, with dated case evidence and preventive inspection approval, is not established. |
| 07 Reopening and missed deadlines | Partial | Dispute and confirm-resolution endpoints are documented. Same-ID reopening, duty officer to supervisor to senior escalation, deadline history, one-time triggers and senior intervention flags require verification. |

## Suggested implementation and demonstration order

1. Demonstrate existing intake, confirmation, retrieval, policy routing and work orders with a routine case. Record actual results against the blueprint.
2. Prioritize extension 01 and 03 if missing, using an open case through sequential policy changes and a dependent task plus a no-progress transfer loop.
3. Verify extension 05 and 07 with interrupted submission and a disputed resolution. Show one grievance ID and preserved history.
4. Demonstrate extension 04 with uncertain evidence and officer review, then extension 06 with distinct incidents and supporting dates.
5. Collect automated test results, a privacy-safe trace link, setup instructions, architecture diagram and the 2–5 minute demo. The inventory alone does not establish these release deliverables.

## Evidence pointers

The inventory links directly to the pinned source files for intake, policy, RAG, duplicate detection, prediction and action execution. It also lists `backend/app/api/grievances.py`-related grievance routes by their actual source links, `backend/app/api/intelligence.py` for intelligence routes and `backend/app/api/operations.py` for work orders and traces. Follow the inventory links to inspect individual declarations. A route declaration alone does not prove workflow correctness.

