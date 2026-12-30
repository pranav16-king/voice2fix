# Feature Requirement Matrix

Status applies to the local working tree. “Partial” means a meaningful subset exists, with the remaining dependency or behavior stated explicitly.

| ID | Feature | Status | Current implementation and remaining gap |
|---|---|---|---|
| ADV-01 | Visual grievance intelligence | Partial | VLM triage, quality, duplicate-image, privacy scan, officer feedback; no trained damage detector or masks/boxes |
| ADV-02 | Multimodal AI | Partial | Voice/text/photo/location share a grievance; no joint four-input model pass |
| ADV-03 | Responsibility mapping | Partial | Category/department and jurisdiction routing; no full live availability-based officer selection |
| ADV-04 | Dynamic hierarchy | Partial | RBAC, approvals and tiered escalation exist; hierarchy is not fully policy-configurable |
| ADV-05 | Policy versioning | Implemented | Versioned orchestration policy preview and apply |
| ADV-06 | Automatic case migration | Implemented | Selective migration of applicable open work orders and ticket policy version |
| ADV-07 | AI safety sandbox | Partial | Security sandbox and read-only orchestration simulation; not a unified operational failure simulator |
| ADV-08 | Before/after verification | Implemented | Comparison, reuse/quality/location signals and human review |
| ADV-09 | Cross-department dependencies | Implemented | Mandatory dependency graph and parent completion gates |
| ADV-10 | Tiered escalation | Implemented | Automatic configured escalation levels |
| ADV-11 | Duplicate grievance clustering | Implemented | Similar grievances link into incidents without discarding individual ticket IDs |
| ADV-12 | Infrastructure digital twin | Missing | No physical asset identity/history registry |
| ADV-13 | Predictive maintenance | Partial | Recurrence and preventive inspection signals; not asset-history based |
| ADV-14 | Citizen impact assessment | Implemented | Civic impact assessment and factor provenance |
| ADV-15 | Bottleneck detection | Implemented | Generated/persisted department bottleneck insights |
| ADV-16 | Explainable AI | Partial | Rationale and audit exist for many decisions; coverage is not universal |
| ADV-17 | Offline recovery | Implemented | Persistent mobile drafts/submissions with retry and duplicate protection |
| ADV-18 | Tamper-evident audit | Implemented; backend test blocked | Hash chain plus new admin verifier; no external immutable anchor |
| ADV-19 | Grievance replay | Partial | Timeline and idempotent replay; no full deterministic state reconstruction |
| ADV-20 | Policy impact simulation | Partial | Candidate preview and workflow simulation; no full cross-version case impact dashboard |
| ADV-21 | Officer copilot | Partial | Summaries and recommendations exist; no unified role-aware copilot |
| ADV-22 | Accessibility engine | Partial | Multilingual voice-first intake; full screen-reader/keyboard conformance not verified |
| ADV-23 | Workload optimization | Partial | Workload scoring and default assignee data; no live officer availability optimizer |
| ADV-24 | Infrastructure risk heatmap | Implemented | Incident/recurrence hotspots by location; no asset telemetry layer |
| ADV-25 | Proactive grievance detection | Partial | Recurrence signals and preventive inspection proposals; no sensor/asset monitoring |

Counts: 11 implemented, 13 partial, 1 missing. The audit verifier and next-action tests were added but have not executed because `mongomock` is unavailable; see `TEST_EXECUTION_REPORT.md`. These are implementation classifications, not claims that all features passed end-to-end testing.
