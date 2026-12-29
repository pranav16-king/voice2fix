# Policy snapshot preview

The Settings & policy page includes a read-only preview for four CSV configuration files. Select files from one version, enter a confirmed category and taluka, the original submission date and a JSON object of answers. The preview returns the effective department, calendar due date, review requirement, evidence mode, escalation hours and questions still needed.

The endpoint is `POST /api/policy/snapshot/preview`. Its JSON body contains `version`, `files` (a filename-to-CSV-text map), `category_id`, `taluka`, `submitted_on` (ISO date) and `answers` (an object). Invalid configuration returns HTTP 422 with the first file, row, field and reason. The endpoint never activates a snapshot or updates a case. Evaluation-case files are not used as configuration.

## CSV columns

| File | Required columns |
| --- | --- |
| department_directory.csv | department_id, department_name recommended |
| grievance_category_master.csv | category_id, responsible_department_id, sla_days, sensitive, identity_hiding, auto_resolution_allowed, required_fields |
| fields.csv | field_id, field_type, prompt; integer fields also use min_value and max_value, enums use allowed_values |
| local_rules.csv | category_id, taluka, department_id, sla_days, require_review |

Additional columns are preserved during validation. Field types are text, integer, boolean and enum. Required field IDs and enum choices are pipe-separated. CSV booleans are True or False. JSON answers use actual booleans and whole numbers. Optional category columns are evidence_mode (original, before_after or officer_note) and escalation_hours (for example 12|6). Defaults are original and 24|12.

This preview uses exact category and taluka matches. A matching local rule replaces the department and SLA. A local false review flag cannot remove a category's review requirement.

## Checks and scope

Run `python -m pytest tests/test_policy_snapshot_preview.py tests/test_civic_dialogue.py -q` from `backend`.

The preview is a first step. Ordered activation, durable version storage, migration of open cases, work-order changes and escalation scheduling remain separate work. The original policy ZIP was not available in the current workspace for a full compatibility run. Verify its column names against the table before use.
