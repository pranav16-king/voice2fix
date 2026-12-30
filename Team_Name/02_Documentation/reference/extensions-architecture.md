# HackFusion extensions: how they fit together

## One workflow

```mermaid
flowchart TD
  C[Citizen: mobile or WhatsApp] -->|idempotency key| G[Grievance]
  G --> AI[Guard and classification]
  AI -->|flagged input: officer approves routing| P[Policy check, current version]
  P --> R[Department routing]
  R --> PG[Parent grievance with one accountable department]
  PG --> T[Departmental tasks with dependencies]
  T --> E[Field evidence, per task]
  E --> H[Human review]
  H --> RES[Resolution]
  RES --> FB[Citizen feedback]
  FB -->|dispute| ESC[Reopen and escalate]
  T -->|missed deadline| ESC
```

## What is authoritative

| Concern | Source of truth | Others |
|---|---|---|
| Departmental work, status, dependencies | `services/tasks.py` (`grievance_workflows`) | Work orders mirror tasks through `services/work_order_bridge.py` |
| Policy and required fields | `services/orchestrator.py`, `services/policy_schema.py` | |
| Permissions | API role checks and the tool gateway | `core/ai_guard.py` only detects and strips |
| Closure | Tasks complete, parent approval, evidence approved | |
| Recurrence | `agents/predictive/hotspots.py` | `services/recurrence.py` uses the same episode rule |
| Uploaded photos | `services/evidence_storage.py` (database) | The uploads folder is a cache |

## Background work

`_SlaScanWorker` in `app/main.py` runs, on each interval: parent and task deadline checks,
task and grievance escalation, evidence reminders, recurring-issue detection and citizen
follow-ups. Each trigger is claimed once, so repeated scans do not repeat events.
`ESCALATION_AUTO_ENABLED` and `FOLLOWUP_AUTO_ENABLED` switch the automatic actions off.

## Rules worth knowing

- A work order and its task are the same job: acting on either updates the other.
- A linked work order cannot be moved to another department directly; use a task transfer.
- Each task with evidence needs its own approval; one approval never certifies the grievance.
- A reopened grievance needs new evidence; earlier submissions are kept.
- A missed task deadline escalates that task and tells the parent officer. After the last
  level it asks for a person and stops.
- Citizen silence never resolves a grievance.
