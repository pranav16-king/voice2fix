# Implementation Plan

## Completed in the current working tree

1. Reused existing intake, incident, policy, task, escalation, evidence and offline services.
2. Added a shared civic-photo triage service to citizen draft, ticket attachment and WhatsApp upload paths.
3. Added an officer correction record for vision triage, with RBAC, timeline and audit events.
4. Added an admin-only audit-chain verifier and an action in the security audit UI.
5. Added a case responsibility/next-action snapshot, including monitored queue fallback for an invalid or missing officer and required dependency blockers.

## Remaining P0 work

- Make hierarchy and approval stages policy-configurable, preserving current roles and avoiding guessed government designations.
- Complete field-officer availability and handover management before claiming workload-aware assignment.
- Add an isolated scenario runner for the remaining sandbox failure cases.
- Validate end-to-end cross-channel identity linking and offline evidence synchronization.
- Run backend, frontend, mobile, security and integrated lifecycle test suites in environments with their dependencies and providers.

## P1 work

- Physical asset register and ward/zone geometry.
- Asset-linked recurrence and preventive maintenance.
- Cross-policy impact comparison and deterministic grievance replay.
- Full accessibility audit and field visit planning.

## Constraints

Do not expose configured officer IDs or internal SLA values to an external vision provider. Keep administrative routing decisions inside the application and active policy engine.
