# Database and API Changes

## Added in the current working tree

- `GET /api/audit/integrity` — admin-only, read-only hash-chain verification of `audit_log`.
- `POST /api/tickets/{ticket_id}/attachments/{att_id}/vision-review` and grievance alias — staff/department-scoped human confirmation or correction.
- `vision_feedback` collection — immutable prediction/correction context for future evaluation; this does not train a model.
- Attachment privacy scan metadata — detector result counts and status.
- Case detail response `next_action` — owner/queue, current department/status, pending action, reason, wait duration, deadline, overdue flag, policy version and dependency count.

MongoDB model additions use defaults and do not require a SQL migration. Existing data remains readable. Validate behavior against a disposable MongoDB/mongomock database before deployment.
