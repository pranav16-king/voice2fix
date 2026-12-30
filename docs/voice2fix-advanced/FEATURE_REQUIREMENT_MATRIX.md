# Advanced Feature Requirement Matrix

Status applies to the current local working tree. “Partial” means the main user path exists but depends on data, model quality, historical coverage, or a wider acceptance check that is not present here.

For the supplied HackFusion EXT-01 through EXT-07 requirements, see [HACKFUSION_EXTENSIONS_AUDIT.md](HACKFUSION_EXTENSIONS_AUDIT.md), which classifies all 111 required microfeatures and the proposed differentiators.

| ID | Feature | Status | Current implementation and remaining gap |
|---|---|---|---|
| ADV-01 | Visual grievance intelligence | Partial | Vision triage now includes validated approximate image regions, quality/privacy checks, duplicate-image evidence, and officer review. No damage-specific trained model or accuracy benchmark is supplied. |
| ADV-02 | Multimodal AI | Partial | Photo analysis uses complaint text/transcript and fuses location with department jurisdiction locally. Location details are not sent to the external vision provider; no single four-input model pass exists. |
| ADV-03 | Intelligent responsibility mapping | Implemented | Category Master maps responsibility to a department; assignment recommendations use availability, capacity, configured skills, and ward/locality eligibility with explanation factors. |
| ADV-04 | Dynamic officer hierarchy | Implemented | Admins can version each department’s escalation ladder and officer availability profiles; the escalation service follows the active ladder. |
| ADV-05 | Policy versioning | Implemented | Versioned orchestration policy preview and apply. |
| ADV-06 | Automatic case migration | Implemented | Selective migration of applicable open work orders and ticket policy version. |
| ADV-07 | AI safety sandbox | Implemented | Admin-only scenario combines isolated prompt-defense analysis, a read-only work-order DAG simulation, and an optional candidate-policy preview. It records the security result only in sandbox scope; workflow and policy are not applied. |
| ADV-08 | Before-and-after verification | Implemented | Comparison, reuse/quality/location signals, and human review. |
| ADV-09 | Cross-department dependencies | Implemented | Mandatory dependency graph and parent completion gates. |
| ADV-10 | Tiered escalation | Implemented | Escalation uses configured, versioned department levels; legacy departments retain the existing fallback ladder. |
| ADV-11 | Duplicate grievance clustering | Implemented | Similar grievances link into incidents without discarding individual ticket IDs. |
| ADV-12 | Infrastructure digital twin | Implemented | Asset registry, maintenance/inspection events, grievance links, condition, criticality, and an asset detail/history view. GIS and sensor feeds are not connected. |
| ADV-13 | Predictive maintenance | Partial | Transparent condition/recurrence/inspection rules create reviewable inspection proposals. This is not a trained failure predictor and has no sensor stream. |
| ADV-14 | Citizen impact assessment | Implemented | Civic impact assessment and factor provenance. |
| ADV-15 | Bottleneck detection | Implemented | Generated/persisted department bottleneck insights. |
| ADV-16 | Explainable AI | Partial | Vision, routing, maintenance signals, and copilot recommendations expose reasons. Explanations are not yet standardized across every AI or policy decision. |
| ADV-17 | Offline recovery | Implemented | Persistent mobile drafts/submissions with retry and duplicate protection. |
| ADV-18 | Tamper-evident audit trail | Implemented | Hash chain plus admin verifier; there is no external immutable anchor. |
| ADV-19 | Grievance replay | Partial | New workflow changes save versioned snapshots with a hash chain and a replay view. Old workflow versions created before snapshots cannot be fully reconstructed. |
| ADV-20 | Policy impact simulation | Partial | Existing policy preview dry-runs migration without writes. A cross-version impact dashboard by ward/category and longitudinal outcome comparison is still needed. |
| ADV-21 | AI officer copilot | Implemented | Role-scoped, local, read-only suggestions identify overdue work, blocked dependencies, and pending hand-offs; actions still require an officer. |
| ADV-22 | Citizen accessibility engine | Partial | Existing multilingual voice-first intake plus labeled controls and accessible status cues. A complete WCAG screen-reader/keyboard/mobile audit has not been performed. |
| ADV-23 | Officer workload optimization | Partial | New assignments consider active work orders and non-duplicated departmental tasks, capacity, availability, skills, and jurisdiction. Staffing schedules and trusted live availability data are not connected. |
| ADV-24 | Infrastructure risk heatmap | Implemented | Existing recurrence/hotspot location views now have an asset registry risk signal available. Geographic asset overlays still need verified coordinates/imported asset data. |
| ADV-25 | Proactive grievance detection | Partial | Recurrence hotspots and asset-based inspection proposals support proactive review. Municipal sensor feeds and validated asset histories are absent. |

**Counts: 16 implemented, 9 partial, 0 missing.** These labels describe implemented software paths, not production validation or model accuracy.

## Integration and rollout issues

- The code needs a clean runtime configuration and the current branch’s test dependencies. Backend tests did not start because `mongomock` is missing from this environment.
- Department routing depends on consistent ward/locality IDs. An empty profile is treated as “any category/jurisdiction” for compatibility; configure real IDs before using the optimizer for assignment decisions.
- Replay gives complete state reconstruction only from the first snapshot written after this change. Older cases should be labeled partial until a baseline snapshot is imported or a trusted event-replay migration is built.
- Visual boxes and AI descriptions are preliminary. Before operational use, benchmark on labeled civic images across daylight, night, rain, and Marathi/Hindi complaint contexts, and keep officer verification mandatory.
- Rule-based maintenance scores are transparent review signals, not failure probabilities. Add verified asset registry imports, inspection history, coordinates, and sensor readings before presenting them as predictive maintenance.
- Location stays in Voice2Fix for local jurisdiction matching. The automated review blocked exporting ward/locality details to the external image provider; retaining this local fusion avoids that data export.
- The browser build warns that the main bundle is above 500 kB. This does not fail the build; further route-level code splitting would reduce initial download size.

## Recommended next steps

1. Import a verified municipal asset inventory with stable asset IDs, owning department, ward, GPS, and inspection dates.
2. Normalize ward/locality identifiers in department and officer profiles; review the returned routing explanation before enabling assignments.
3. Run backend tests in the project’s pinned environment with `mongomock`, then exercise MongoDB persistence, RBAC, and migration cases against a staging database.
4. Create a labeled civic photo benchmark and evaluate false positives/false negatives before upgrading the vision model or relaxing human review.
5. Run a WCAG 2.2 AA audit on mobile and desktop with keyboard-only navigation and screen readers.
