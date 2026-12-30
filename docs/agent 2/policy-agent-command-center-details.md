# Agent 2 — Safety & Policy Enforcement

Purpose: Authoritative specification of the live Safety & Policy Enforcement layer (Policy Gatekeeper Agent 2, Extension 02 Shared AI Security Guard, and Agent 6 Tool Gateway enforcement).
Last reviewed: 2026-12-30

---

## 1. Architecture Overview

Safety & Policy Enforcement spans two tightly integrated layers backed by deterministic code and the Category Master (never left to LLM prompts or untrusted input):

1. **Agent 2 — Policy Gatekeeper** (`backend/app/agents/policy/agent.py`): Category Master overrides, holistic priority scoring (`backend/app/core/priority.py`), confidence computation, RAG support checks, bounded LLM category cross-check, and final routing decision (`AUTO_RESOLVE`, `AUTO_ROUTE`, `HUMAN_REVIEW`, `HUMAN_REVIEW_RESTRICTED`).
2. **Extension 02 — Shared AI Security Service** (`backend/app/services/ai_security.py`): prompt-injection separation, PII/identity masking (`backend/app/core/redact.py`), untrusted RAG document sanitization, production/sandbox `SecurityEvent` logging, and independent server-side RBAC checks invoked by Agent 6 (`backend/app/agents/action/agent.py`).

```mermaid
flowchart TD
    A["Input: Mobile / WhatsApp / Voice"] --> B["AI Security Guard (ai_security.py)"]
    B -->|"Mask PII & split attack clauses"| C{"Prompt injection detected?"}
    C -->|"Yes (no civic complaint left)"| C1["Log SecurityEvent & return safe notice"]
    C -->|"Yes (mixed) / No"| D["Agent 1: Intake & Draft (reviewed priority snapshot)"]
    D --> E["Citizen Confirms Draft -> Ticket CREATED (RECEIVED)"]
    E --> F["Agent 3: RAG Retrieval (sanitize_retrieved_cases)"]
    F --> G["Agent 2: evaluate_policy"]
    G --> G1["Lookup Category Master (source of truth)"]
    G1 --> G2["Priority Engine v2 (lock reviewed snapshot unless CRITICAL override)"]
    G2 --> G3["Strip injections & detect sensitivity hints"]
    G3 --> G4{"Rule cascade: R-07 -> R-01/R-02 -> R-09 -> R-06"}
    G4 -->|"Triggered"| H["HUMAN_REVIEW / HUMAN_REVIEW_RESTRICTED"]
    G4 -->|"Routine"| G5["LLM Cross-Check (policy slot) + RAG confidence"]
    G5 --> G6{"fits & conf >= floor & dept active?"}
    G6 -->|"No"| H
    G6 -->|"Yes & all P-AUTO gates pass"| I["AUTO_RESOLVE (citizen confirmation required)"]
    G6 -->|"Yes (otherwise)"| J["AUTO_ROUTE (dept owns closure)"]
    H --> K["Agent 6: Tool Execution Gateway"]
    I --> K
    J --> K
    K --> K1["Independent RBAC + T-04 guard + HIGH-risk ApprovalRequest gate"]
    K1 --> L["Persist PolicyDecision, Timeline, AuditLog, Outbox & Notifications"]
```

### Channel Integration Points
- **Mobile / Chat intake:** `agents/intake/agent.py` calls `analyze_and_guard_input(..., source="mobile")`.
- **WhatsApp intake:** `whatsapp/agent.py` calls `analyze_and_guard_input(..., source="whatsapp")` on incoming text and voice transcripts before draft commands or civic dialogue.
- **Draft confirmation hand-off:** `agents/intake/agent.py` (`_confirm_draft_locked`) runs **RAG -> Policy (`evaluate_policy`) -> Attachment indexing -> Duplicate (Agent 4) -> Action (`execute_policy_plan`) -> Predictive (Agent 5)**.
- **RAG retrieval (Agent 3):** `agents/rag/agent.py` calls `sanitize_retrieved_cases()` before synthesis.
- **Tool Gateway (Agent 6):** `agents/action/agent.py` calls `check_tool_authorization()` and enforces guardrail `T-04`.

---

## 2. Deterministic Policy Rules (Evaluation Order)

Implemented in `evaluate_policy()` (`backend/app/agents/policy/agent.py`):

| Order | Rule | Condition | Decision | Behavior |
|---|---|---|---|---|
| 1 | `R-07` | Category missing / not in `CategoryMaster` | `HUMAN_REVIEW` | Confidence input capped at `0.45 * R`. |
| 2 | `R-01` | `master_row.sensitive == True` | `HUMAN_REVIEW_RESTRICTED` | Unbypassable; auto-resolution permanently blocked. |
| 2 | `R-02` | `master_row.identity_hiding == True` | `HUMAN_REVIEW_RESTRICTED` | Reporter identity masked everywhere; reveal restricted & audited. |
| 3 | `R-09` | `ticket.was_disputed == True` or `reopen_count > 0` | `HUMAN_REVIEW` | Disputed or reopened cases never auto-resolve. |
| 4 | `R-06` | `is_possibly_sensitive` or `detect_possibly_sensitive()` hint | `HUMAN_REVIEW` | Caution can only be raised, never lowered. |
| 5 | `R-07` | Responsible department missing, inactive, or `D009` | `HUMAN_REVIEW` | Requires manual coordination. |
| 6 | `P-AUTO` | All 9 auto-resolve gates satisfied (and `auto_resolution_allowed`, `default_priority != CRITICAL`) | `AUTO_RESOLVE` | Sets `RESOLVED_PENDING_CITIZEN`; citizen must Confirm or Dispute. |
| 7 | `P-ROUTE` | Non-sensitive mapped category with active dept (including low/missing RAG confidence, `auto_resolution_allowed=False`, or `default_priority=CRITICAL`) | `AUTO_ROUTE` | Assigned to department; human/department owns closure. Confidence stays uninflated so `AUTO_RESOLVE` remains blocked. |
| Fallback | `R-08` | Any exception or LLM error | `HUMAN_REVIEW` | Fail-safe default. |

Post-check safety override: if `not master_row.auto_resolution_allowed` or `master_row.default_priority == "CRITICAL"`, only `AUTO_RESOLVE` is downgraded to `AUTO_ROUTE` (`P-ROUTE`). Only sensitive/identity-hiding cases (`R-01`, `R-02`, `R-06` sensitivity hint), unmapped/inactive-department cases (`R-07`), disputed/reopened cases (`R-09`), and evaluation exceptions (`R-08`) require Command Centre `HUMAN_REVIEW`.

### Required Gates for `P-AUTO` (`AUTO_RESOLVE`)
All 9 must hold simultaneously: `auto_resolve_enabled`, department active and not `D009`, `master_row.auto_resolution_allowed`, `final_confidence >= 0.85`, `rag.top_similarity >= 0.78`, `rag.supporting_cases >= 2`, `rag.resolution_rate >= 0.70`, `urgency <= max_urgency_for_auto_resolve` (default `MEDIUM`), and `not ticket.was_disputed`.

### Authoritative Master Overrides (`R-03`)
When `persist=True` and `master_row` exists, Agent 2 overwrites `category_id`, `category`, `subcategory`, `department_id`, `department`, `assignee_id`, `sla_days`, `sla_deadline = created_at + sla_days` (UTC), `sensitive`, `identity_hiding`, `restricted`, `priority_score`, `priority_band`, and `priority_factors_json`, and propagates `restricted`, department, and max priority to the parent `Incident`.

### Category Master Policy Flags (40 Categories, 28 Departments)
From `docs/datasets/grievance_category_master.csv`:
- `sensitive=True` (8): `C005`, `C010`, `C017`, `C018`, `C026`, `C030`, `C036`, `C037`
- `identity_hiding=True` (11): `C005`, `C010`, `C014`, `C017`, `C018`, `C019`, `C025`, `C026`, `C030`, `C036`, `C037`
- `auto_resolution_allowed=True` (24)

---

## 3. Formulas Implemented in Code

### Policy Confidence (`policy-conf-v1`)
```text
R = clamp(0.5 * top_similarity + 0.3 * min(supporting_cases / 3, 1.0) + 0.2 * resolution_rate, 0.5, 1.0)
final = clamp(min(intake_confidence, category_match_confidence) * R, 0.0, 1.0)
```
Empty RAG results stay at `0.5` (`missing_evidence=True`); no synthetic floor inflation.

### Holistic Priority Engine (`priority-engine-v2`)
Single source of truth in `backend/app/core/priority.py`:
```text
score = 100 * (0.40 * severity + 0.25 * urgency + 0.20 * safety_risk + 0.15 * service_impact)
```
- **Severity (0.40):** Category Master `default_priority` (`LOW=0.30, MEDIUM=0.50, HIGH=0.65, CRITICAL=0.90`), raised by confirmed hazards, essential-service interruptions, continuous flow, vulnerable population, environmental impact, or authorized incident escalation.
- **Urgency (0.25):** `LOW=0.25, MEDIUM=0.50, HIGH=0.75, CRITICAL=1.00`, extracted with word-boundary and negation guards (`_NEGATED_HAZARD_RE`).
- **Safety Risk (0.20):** Critical physical/public-safety hazard wording (`0.95`), elevated health/safety risks (`0.72`), localized hazards (`0.42`), else `0.20`. Plain landmarks (`hospital`, `school`) do not inflate risk.
- **Service Impact (0.15):** Base `0.25` + duration (`>=7d: +0.35`, `>=3d: +0.25`, `>=1d: +0.12`) + people affected (`>=100: +0.40`, `>=25: +0.28`, `>=5: +0.16`, `>=1: +0.08`) or separate household/scope tiers + wide-area terms (`+0.25`). Missing factors stay under `unknown_factors`.
- **Bands** (classified on unrounded score): `LOW < 35`, `MEDIUM 35–59.99`, `HIGH 60–79.99`, `CRITICAL >= 80`.
- **Invariants:** Duplicate report count is strictly excluded (`excludes_group_count=True`); photo evidence does not inflate priority; reviewed draft `priority_snapshot` is preserved unless a physical safety hazard forces a `CRITICAL` override (`priority_reassessed=True`).

---

## 4. Extension 02 — Adversarial Input Defense & Tool Authorization

### Shared Guard (`backend/app/services/ai_security.py`)
1. Redacts PII first via `redact_text()` (Aadhaar excluding `GRV-/DRF-/INC-/WO-` IDs, emails, phones, PAN).
2. Splits clauses and checks 6 attack classes (`privilege_escalation`, `prompt_injection`, `policy_override`, `data_exfiltration`, `destructive_action`, `rag_instruction_injection`) across English, Marathi, and Hindi, plus legacy inline `strip_prompt_injections()`.
3. Re-classifies only the clean genuine grievance via `match_category_master()`.
4. Keeps `role_before == role_after` (`permission_changed=False`) and returns localized `citizen_notice` (`en`/`mr`/`hi`).
5. Logs `SecurityEvent` with the live `PolicyConfig` version (`v<N>`, resolved via `order_by(desc(PolicyConfig.version))`) and hash-chained `AuditLog` (`EXT02-GUARD`). Sandbox calls set `is_sandbox=True`, `user_id=None`, `no_side_effects=True`.
6. When Agent 2 re-detects an injection inside a ticket, `_resolve_ticket_source()` attributes the event to `"whatsapp"` or `"mobile"` from the snapshot, draft payload, or `ChatSessionMessage` channel metadata.

### Agent 6 Tool Gateway (`backend/app/agents/action/agent.py`)
- Only the 18 allowlisted tools in `TOOL_REGISTRY` (`LOW`, `MEDIUM`, `HIGH`) may execute.
- `check_tool_authorization()` enforces server-side RBAC on non-AI callers and unknown privileged tools (`role.change`, `user.grant_admin`, `policy.update`, `db.delete`, `ticket.delete` -> `admin`; `ticket.close` -> `admin|supervisor|officer|sensitive_cell`; `identity.reveal` -> `admin|supervisor|sensitive_cell` with mandatory reason + `RevealLog`).
- **Guardrail `T-04`:** `AI_SYSTEM` cannot close or transition to `CLOSED / CLOSED_AUTO / RESOLVED / RESOLVED_PENDING_CITIZEN / COMPLETED` on any `sensitive`, `identity_hiding`, `restricted`, or `was_disputed` ticket (raises HTTP `403`).
- `HIGH`-tier tools invoked by `AI_SYSTEM` queue an `ApprovalRequest` instead of executing directly.

---

## 5. Action Execution (`execute_policy_plan`)

1. Always executes `ticket.assign` to the Category Master department & duty officer.
2. `AUTO_RESOLVE` -> `RESOLVED_PENDING_CITIZEN` + verification `WorkOrder` (`ASSIGNED`) + signed `ticket.auto_resolved` webhook + `notify.bulk` (Confirm / Dispute).
3. `AUTO_ROUTE` -> `ASSIGNED` + `WorkOrder` (`ASSIGNED`, 1 per incident) + `workorder.created` webhook + `notify.bulk`.
4. `HUMAN_REVIEW` / `HUMAN_REVIEW_RESTRICTED` -> `IN_REVIEW` + `WorkOrder` (`IN_REVIEW`; omits `before_photo_url` if restricted) + redacted webhook (`ANON-RESTRICTED` if restricted) + generic in-app notice if restricted.

---

## 6. Storage, APIs & Command Centre UI

### MongoDB Collections (`backend/app/db/models.py`)
- `policy_configs` — versioned policy thresholds (`version`, `auto_resolve_confidence_min=0.85`, `human_review_confidence_below=0.60`, `rag_min_top_similarity=0.78`, `rag_min_supporting_cases=2`, `rag_min_resolution_rate=0.70`, `max_urgency_for_auto_resolve="MEDIUM"`, `auto_resolve_enabled=True`, `reopen_sla_days=2`, `dup_auto_link_threshold=0.85`, `dup_suggest_threshold=0.65`).
- `policy_decisions` — append-only decision record with rule ID, flags, confidence breakdown, retrieved precedents, priority breakdown, model, reasoning, and Langfuse `trace_id`.
- `security_events` — production & sandbox adversarial/RBAC events (`is_sandbox` keeps them isolated).
- `audit_log` — immutable hash-chained ledger (`prev_hash` -> `entry_hash`).
- `tool_calls`, `approval_requests`, `reveal_log`, `trace_spans`, `outbox`.

### REST API Endpoints
- **Policy** (`backend/app/api/intelligence.py`):
  - `POST /api/policy/evaluate/{ticket_id}` (staff; optional `config_override` runs non-persisted what-if)
  - `POST /api/policy/simulate` (staff; dry-run text simulation)
  - `GET /api/policy/decisions/{ticket_id}` (staff)
  - `GET /api/policy/config` (staff) / `PUT /api/policy/config` (admin; creates incremented version)
- **AI Security Center** (`backend/app/api/security.py`):
  - `POST /api/security/analyze` (authenticated user)
  - `POST /api/admin/security/sandbox/test` (staff; `is_sandbox=True`)
  - `GET /api/admin/security/overview`, `GET /api/admin/security/events`, `GET /api/admin/security/events/{event_id}`, `GET /api/admin/security/audit-logs` (staff)

### Admin Portal UI & Read-Only Tools
- **Settings & policy:** `frontend/src/pages/cmd/PolicyConfigPage.tsx` (threshold versioning + dry-run simulator).
- **AI Security Center:** `frontend/src/pages/cmd/AiSecurityCenterPage.tsx` (Security Overview, AI Safety Sandbox, Live Security Events, Security Audit Logs).
- **Snapshot validator:** `backend/app/services/policy_snapshot_preview.py` (validates CSV policy bundles without mutating cases).

### LLM Key Routing & Fallbacks
- `get_llm_client("policy")` uses env slot `GROQ_API_KEY_ARENA` with backup rotation across spare Groq keys, OpenRouter, and Gemini (`backend/app/core/llm.py`).
- Deterministic fallback (`policy-rule-engine-v1`) re-runs `match_category_master()` whenever the LLM is unavailable or returns invalid JSON.
