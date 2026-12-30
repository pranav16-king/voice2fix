# Voice2Fix — Agent 05 Predictive Intelligence Audit Report

**Architecture Principle:** Existing FastAPI + existing Qdrant (`grievances_v1`, `384`-dim) + RAG + deterministic Python survival/statistical calculations + existing configured AI APIs for grounded explanations only. **Zero custom ML model training or fine-tuning.**

## 1. Live Repository & Dataset Facts (Verified)
- **Historical DB (`grievance_history`)**: `800` records (`data_origin = SYNTHETIC_ARCHIVE`), `496` resolved/closed (`Closed: 294`, `Resolved: 202`), `304` unresolved (`In Progress: 220`, `Submitted: 84`).
- **Thin/Missing Cohorts Verified**:
  - `C014`: `4` resolved cases (`< 8` → requires parent/department fallback).
  - `C027`: `7` resolved cases (`< 8` → requires parent/department fallback).
  - `D009`: `0` historical records (`insufficient_evidence` / fallback required).
- **Locality Variations Verified**: Both `Vazirabad` and `Wazirabad` exist in `broad_location_locality`.
- **Qdrant (`GET /api/rag/health`)**: Mode `local` (`backend/data/qdrant_local`), collection `grievances_v1`, **`809` points** (`800` historical + `9` live), `embed_provider = hashed_384`, `embed_dim = 384`.
- **Live Operational Tables**: `9` live tickets, `9` `RiskAssessment` rows, `1` `BottleneckReport` row.

## 2. Existing Implementation Audit

| Feature | Existing Implementation | Gap / Defect | Status |
|---|---|---|---|
| Dataset preflight & import | `backend/seed/audit.py` & `backend/seed/run.py` validate unnamed cols, blank rows, `M/D/YYYY` dates, unique IDs, FK checks, SLA/sensitive flags, `--reference-data-only` guard against production. | Locality spelling normalization (`Vazirabad` ↔ `Wazirabad`) is not stored alongside original locality in Qdrant payloads; Qdrant payload omits `submission_date`, `resolution_date`, `resolution_duration_days`, `sla_breached`, `embedding_version`. | Partially Implemented |
| Qdrant vector store & indexes | `backend/app/services/vector.py` manages Cloud/local fallback, deterministic UUIDv5 IDs, PII scrubbing, restricted-payload stripping, `384`-dim vectors. | Payload indexes (`category_id`, `department_id`, `normalized_locality`, `status`, `data_origin`, `sensitive`, `sla_days`) are not explicitly ensured. | Partially Implemented |
| Hybrid historical retrieval & RAG | `backend/app/agents/rag/agent.py` does vector search + SQL fallback + basic category/location rerank (`0.70/0.15/0.10/0.05`). | Missing `as_of` cutoff leakage guard, diversity cap for repeated templates, explicit SLA/dept/time compatibility weighting, and `degraded` flag when Qdrant is unreachable. | Partially Implemented |
| Historical statistical profiles | `compute_duration_baselines()` in `predictive/agent.py` builds category/dept/global P50/P75/P90/breach rate. | No TTL cache/invalidation; excludes `304` unresolved records (survivorship bias); lacks profiles for main category, priority, taluka, normalized locality, and recurrence evidence counts. | Incorrect / Incomplete |
| SLA breach prediction | `assess_ticket_risk()` computes empirical survival `P(T > D | T > a)` with Bayes smoothing `m=5` + escalation alerts (`L0`–`BREACH`). | Drops right-censored unresolved cases; skips parent main-category fallback; applies **uncalibrated arbitrary odds multipliers** (`1.4x`, `1.3x`, etc.) directly to risk; lacks explicit 7-state SLA enum (`ALREADY_BREACHED`, `RESOLVED_WITHIN_SLA`, etc.). | Requires Improvement |
| Recurrence prediction | `detect_recurrence_hotspots()` flags live `Incident` rows (`RECURRING_WATCH` / `CHRONIC`) over `90d`. | Missing Beta-Binomial probability `P=(R+α)/(N+α+β)`, `7/30/90d` windows, historical locality-normalized cohort analysis, and distinction between duplicate ongoing, unresolved repeat, post-resolution recurrence, and reopen. | Partially Implemented |
| Expected resolution time | `compute_duration_baselines()` reports static unconditional `p50/p75/p90` days. | Does **not** condition remaining resolution time `T - a | T > a` on elapsed age `a`; no estimated resolution date range or `INSUFFICIENT_EVIDENCE` guard. | Missing |
| Live operational signals | `assess_ticket_risk()` queries unassigned delay, stagnation, backlog, dispute/reopen, weekend ahead. | Applies hardcoded multipliers directly to probability without historical calibration. Should be reported transparently as contextual risk signals. | Requires Improvement |
| AI explanation & JSON schema | `generate_bottleneck_insights()` calls LLM for department bottleneck summaries with deterministic fallback. | Individual prediction assessments do not invoke LLM structured JSON explanation grounded in calculated numbers + authorized Qdrant evidence IDs. | Partially Implemented |
| Chronological backtesting | `run_backtest()` replays `200` resolved cases at `75%` SLA. | **Future-data leakage** (fits baselines on full dataset) and **tautological alert condition** (`or t_eval >= 0.75 * sla`); missing Brier score, calibration bins, FPR/FNR, MAE, Median AE, P90 coverage, baseline comparison. | Incorrect |
| Department & Command Centre UI | `PredictiveSlaPage.tsx` (Command Centre) shows alerts, bottlenecks, risk queue, baselines. `DepartmentAnalyticsSection.tsx` shows SLA ring & category/area bars. | Missing department-isolated `/api/department/predictions` endpoint; missing dedicated Recurrence, Expected Resolution Time, Evidence Quality, Provenance, and Backtest evaluation views. | Partially Implemented |
| Sensitive protection & RBAC | `intelligence.py` masks restricted risks/alerts (`SENSITIVE_ROLES`); `department_portal.py` enforces `department_id` isolation & masking. | Must maintain strict masking across all new prediction, recurrence, resolution, and explanation endpoints. | Implemented |
| Agent 01–06 integration | Intake, Policy, RAG, Dedup, Predictive, Action share SQLite + Langfuse + SSE (`v2f:sse`). | Reuse existing integrations directly without duplicating tables or services. | Implemented |

## 3. Target Upgrade Scope (Backwards-Compatible)
1. `backend/app/agents/predictive/stats.py` — Locality normalization, right-censored Kaplan–Meier survival, conditional remaining duration quantiles, 5-level compatible fallback (`C014`/`C027`/`D009` safe), cached statistical profiles, Beta-Binomial recurrence engine (`7/30/90d`), explicit 7-state SLA classifier, uncalibrated contextual signals.
2. `backend/app/agents/predictive/retrieval.py` — Hybrid Qdrant + metadata rerank (reusing Agent 03 `VectorStore`), diversity cap, `as_of` cutoff leakage guard, graceful SQL degradation flag.
3. `backend/app/agents/predictive/explainer.py` — Grounded LLM JSON explanation validating cited IDs strictly, never altering numbers, deterministic template fallback.
4. `backend/app/agents/predictive/evaluation.py` — Leak-free chronological backtest over the `800` historical rows comparing legacy resolved-only baseline vs upgraded KM survival engine (Precision, Recall, F1, Brier, calibration, FPR, FNR, MAE, Median AE, P90 coverage).
5. `backend/app/services/vector.py` & `backend/seed/run.py` — Idempotent payload indexes and enriched history metadata (`normalized_locality`, `submission_date`, `resolution_date`, `resolution_duration_days`, `sla_breached`, `embedding_version`).
6. Existing `predictive/agent.py`, `intelligence.py`, and `department_portal.py` — Enriched responses keeping every existing contract intact + `/api/predict/summary`, `/api/predict/recurrence`, `/api/predict/resolution`, `/api/predict/explain/{ticket_id}`, and `/api/department/predictions`.
7. `DepartmentAnalyticsSection.tsx` & `PredictiveSlaPage.tsx` — Three dedicated predictive sections (SLA Breach Prediction, Recurrence Prediction, Expected Resolution Time) + Backtest Evaluation card using existing neutral theme tokens (zero blue/purple).
