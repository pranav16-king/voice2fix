# Coordinated Test Plan

Run against disposable databases and provider stubs unless a test explicitly targets an authorized staging integration.

1. Audit chain: valid append, tampered payload, broken link, branch, empty chain and admin-only endpoint.
2. Next action: valid staff owner, invalid/inactive/cross-department assignee, no-owner fallback, each status, overdue SLA and mandatory dependency blocking.
3. Vision: six MVP categories, low-light/blur, multiple issues, exact repeated image, no provider fallback, injection text, face/plate blur and officer correction RBAC.
4. Lifecycle: citizen confirmation/dispute, cross-channel identity, idempotency, work-order dependencies, transfer-loop and escalation.
5. Policy: preview, activate, selective migration, version binding and audit preservation.
6. Offline: process restart, retry, duplicate request, media/evidence recovery and partial server response.
7. Security: cross-citizen access, department isolation, sensitive-case access, notification failure, concurrency and sandbox no-side-effect checks.
8. UI/accessibility: keyboard and screen reader, mobile layout, loading/error/empty states, language behavior and WCAG contrast.

The repo's existing Pytest, Vitest and Flutter suites should run after their dependencies are available. The targeted new backend tests are in `backend/tests/test_platform_audit_integrity.py`.
