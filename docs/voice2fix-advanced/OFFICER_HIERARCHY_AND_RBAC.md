# Officer Hierarchy and RBAC

## Existing roles

The code recognizes citizen, department, officer, supervisor, sensitive-cell and admin roles. Server-side dependencies protect staff, department-scoped and sensitive operations. Escalation currently advances through configured duty-officer, supervisor and senior levels.

## Current responsibility display

The case detail API now resolves an assignee only when it corresponds to an active non-citizen user with compatible department scope. Otherwise, the item is labelled as a monitored department triage queue. Mandatory work-order predecessors override the displayed next action until they complete.

## Remaining work

Designations and approval stages are not yet a fully configurable L0-L5 hierarchy. Officer availability, leave, temporary delegation, policy-driven stage skipping and workload-aware selection need persistent records, admin UI and end-to-end authorization tests before being represented as complete.
