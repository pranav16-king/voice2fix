# Multilingual intake rollout

The existing chat and manual draft flows return the selected department, category and subcategory from SQL. The mobile draft, confirmation sheet and planning results display separate labels. The new **Check report** flow is opt-in during evaluation. It accepts text or a verbatim transcript through the API. It does not record audio. Existing voice recording and transcription remain in chat.

## Start and publish

An administrator can review the proposal in **Departments & Assets → Intake rules**. Expand the subcategories to check policy, assignments, multilingual aliases, exclusions and archived examples. The approval checkbox enables **Publish reviewed version**. The browser sends the reviewed snapshot hash with the rules. If the underlying data has changed, the server returns 409 and requires a fresh review. Publication does not enable external routing.

1. From `backend`, install `requirements.txt` into the backend virtual environment. Run `python -m seed.audit` to validate the development CSVs. Only on a development database, use `python -m seed.run --reference-data-only` if the reference tables are missing. Never seed the bundled data into production.
2. Configure the existing intake model and Qdrant settings. Set `INTAKE_ENCRYPTION_KEY` to a persistent Fernet key in the service secret store. Keep a secure backup. Losing this key makes existing intake records unreadable. Keep `INTAKE_ROUTING_ENABLED=false`. Use an isolated local Qdrant path for testing. Configure `INTAKE_EMBEDDING_MODEL` and `INTAKE_EMBEDDING_KEY` for the OpenAI embedding client. Without a model, development uses local hashed text features.
3. Start the application with `python -m uvicorn app.main:app`. Startup registers the intake tables. No taxonomy is automatically approved. An administrator must review the directory, policy master and all example text in `seed/intake_rules.proposed.json`. After review, submit the reviewed JSON with the additional top-level field `"approved": true` to `POST /api/v1/admin/taxonomy/publish` using an administrator bearer token. Record the returned version. The service checks the hierarchy, indexes the snapshot and performs filtered smoke queries before switching versions.
4. To roll back, post `{"approved":true,"rollback":"<previous version>"}` to the same endpoint. Preserve the old embedding configuration for rollback. Confirmation rechecks the version and current master. Changing policies in the live master can invalidate old decisions.
5. For production use a reviewed real dataset, authenticated provider access, approved personal-data processing and encrypted database storage. Production publication requires all 30 rule entries, a semantic embedding model and operational contacts. No synthetic history should be present. Review monitoring and accuracy before enabling routing.

## Decision lifecycle

All routes below use the `/api/v1` prefix and authenticated requests. The OpenAPI schema defines the JSON fields.

- Citizens call `POST /grievance-intake/classify` with `query`, `input_type`, `conversation_id` and a unique `idempotency_key`. Reuse that key only when retrying the same payload. The synchronous endpoint returns issue IDs and revisions. Follow an issue with `GET /grievance-intake/{issue_id}`.
- Send a correction or answer to `POST /grievance-intake/{issue_id}/clarify` with the same conversation and a fresh key. Replies are linked to the initial issue. The default limit is three replies within seven days of the last update.
- Confirm with `POST /grievance-intake/{issue_id}/confirm` and the latest `revision`. A shadow confirmation records consent only. It creates no ticket. Enabled routing requires a current policy match, operational department and recognized jurisdiction. The existing ticket pipeline performs the final policy check.
- Administrators list pending cases with `GET /admin/classification`, inspect the authorized issue and post `revision`, `category_id` and `reason` to `/admin/classification/{issue_id}/review`. Protected cases stay restricted. Human correction does not send a ticket. The review queue is a database workflow, without an emergency notification service.
- Administrators can check `GET /admin/taxonomy/status` for the active version, missing rules, master changes, operational contact gaps, routing switch and semantic embedding configuration. These checks do not establish provider availability or release approval.
- `GET /admin/classification/metrics` summarizes the most recent 1,000 attempt records by language. Calls for a shared message may appear in several issue traces. Provider charges, sensitive misses and ground-truth accuracy require separate reconciliation.

## Offline evaluation

Run `python -m tests.evaluate_intake` from `backend`. This uses an in-memory Qdrant collection, proposed rules, no historical examples and 30 separately authored queries covering every leaf, including mixed spelling and Roman script. These queries have not been independently adjudicated.

| Retrieval method | Parent first | Parent top 5 | Leaf first | Leaf top 5 |
|---|---:|---:|---:|---:|
| BM25 | 21/30 | 22/30 | 19/30 | 22/30 |
| Local hashed vectors | 17/30 | 24/30 | 11/30 | 23/30 |
| Reciprocal rank fusion | 23/30 | 25/30 | 22/30 | 24/30 |

The hybrid top-five leaf recall was 80% with a 95% Wilson interval of 62.7–90.5%. These figures describe candidate retrieval only.

## Live model smoke test

From `backend`, run `python -m tests.benchmark_intake --keys C006 C009 C010 C027 C004 C017 C003 C008` to repeat the test. This calls the configured model and can incur provider charges. It uses authored test queries, proposed rules and an in-memory hashed Qdrant index. It never fetches citizen records, publishes a taxonomy or creates tickets. It records stage durations and stops after two consecutive unavailable results. An unavailable result can include a rejected model response. This exercise bypasses the HTTP layer and its additional safety and eligibility checks.

In the eight-query run with prompt `intake-2`, the model returned the expected leaf for five queries. C006, C009 and C008 reached confirmation. C003 and C027 were flagged for protected review despite selecting the correct leaf. C010 and C017 went directly to protected review without selecting a leaf. The Roman Hindi C004 query produced no classification. Elapsed time ranged from 8.2 to 89.8 seconds, with a median of 26.7 seconds. This small diagnostic sample includes false-positive safety flags and does not justify automatic routing.

The targeted `intake-3` retest on 17 December 2026 used `--keys C004 C003 C010 C006`. All four returned their expected leaf. The original Roman Hindi query was retained after its proposed rewrite could not be verified. C003 no longer triggered protected review, and the exposed-wire complaint remained protected.

| Expected leaf | Outcome | Seconds |
|---|---|---:|
| C004 | Awaiting confirmation | 69.0 |
| C003 | Awaiting confirmation | 56.0 |
| C010 | Protected review | 55.5 |
| C006 | Awaiting confirmation | 38.9 |

These cases were selected for regression testing and are too few to estimate accuracy. Before enabling live routing, collect independent human labels across languages and challenge cases, compare full-taxonomy and verified variants, and review selective precision and coverage with confidence intervals. Multilingual semantic embeddings, production latency, cost and the proposed 95% clear-query accuracy and 99% automatic-routing precision remain unverified.
