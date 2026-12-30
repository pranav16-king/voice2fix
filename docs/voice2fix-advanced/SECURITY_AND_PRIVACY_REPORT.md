# Security and Privacy Report

- Vision analysis uses the stored EXIF-stripped image after face/plate blur; original upload bytes are used only for local image-quality and EXIF-hint checks in the request process.
- No exact GPS or officer/default-assignee identifier is added to the vision-provider prompt.
- The vision output is provisional; officer review is server-side authenticated and department scoped. Sensitive cases retain Sensitive Cell/supervisor/admin restrictions.
- Human corrections are persisted and audited. The audit verifier reports internal hash/chain mismatches without mutation.
- The hash chain has no external immutable anchor. A privileged actor able to rewrite the complete database and recompute all hashes could defeat it; an external/WORM anchor is future work.
- Automatic Haar detection can miss faces or plates. Stored media is blurred where detected; the UI and report communicate the limitation.
- Third-party provider, database, storage and notification readiness depends on deployment configuration. Never commit live credentials.
