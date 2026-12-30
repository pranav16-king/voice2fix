# Related Feature Suggestions

These are proposed additions, not features claimed as implemented. They extend the audited system and address the clearest gaps in the current feature matrix.

| Priority | Suggested feature | User value | Lean first release | Main dependency |
|---|---|---|---|---|
| P0 | Officer availability, delegation and workload-aware assignment | Directs a case to a reachable accountable officer and covers leave or shift changes | Add availability windows, active-case capacity, ward/category eligibility and a manual override reason; show why an assignment was selected | Staff roster and authorization rules |
| P0 | Offline field inspection queue with conflict recovery | Lets officers record evidence and work-order updates in low-connectivity areas | Local encrypted queue, idempotency key, sync state, conflict review and clear retry controls | Mobile storage and API idempotency |
| P1 | Civic Asset Passport | Connects repeat complaints and preventive work to a known road segment, pipe, drain, pole or public facility | Register asset ID, type, ward, coordinates, department and inspection history; print a QR code that opens its public-safe history | Verified municipal asset inventory and GIS data |
| P1 | Policy cohort replay and impact comparison | Shows which open cases change owner, SLA or escalation under a proposed policy before rollout | Replay synthetic/sanitized cases by policy version and compare changed decisions, deadlines and workload | Deterministic workflow snapshots and policy version data |
| P1 | Citizen trust and communication controls | Makes AI-assisted routing understandable and case updates accessible | Explain routing in plain language, let residents correct category/location, and choose SMS/WhatsApp/email update channel | Notification consent and localization strings |
| P2 | Civic incident playbooks | Coordinates a shared response when one event creates many linked grievances | Group by incident, map required departments, show prerequisites and publish a shared milestone timeline | Existing duplicate clustering and work-order dependencies |

## Recommended build order

1. Start with officer availability and delegation, because reliable ownership improves assignment, escalation and SLA accountability.
2. Add the offline field queue next, because inspection evidence and work-order updates are commonly created outside reliable network coverage.
3. Pilot the Civic Asset Passport with one asset class and one ward before expanding. Do not present a digital twin until the inventory is verified and maintained.
4. Add cohort replay after policy versions and workflow snapshots have stable, testable schemas.

For a judging demo, show one complete path: a citizen reports a damaged asset, similar reports link to one incident, eligible departments receive dependent tasks, an officer submits before/after evidence, a reviewer verifies closure, and a resident can see the explanation and outcome. Use synthetic records and label any simulated external integrations.
