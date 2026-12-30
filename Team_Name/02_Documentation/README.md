# Voice2Fix — Complete Solution README

## Project overview

Voice2Fix is a multilingual civic grievance redressal platform connecting citizens, government departments and a district-level intelligence dashboard. It turns a confirmed complaint into an individually tracked case, retrieves supporting precedents, recommends a route, coordinates work and monitors resolution.

The recommended product has three main experiences: Citizen Application, Government Officer Dashboard and Super Admin Dashboard. Advanced Intelligence lives inside Super Admin.

**Scope and evidence** — This README combines the HackFusion SDLC with the supplied Live Policy Update Lab ZIP. It distinguishes existing code support from proposed completion work. A feature listed here is not automatically a finished or tested feature. The policy ZIP is synthetic and all contacts and actions are fictional.

## End-to-end journey

1. A citizen speaks or types in Marathi, Hindi or English.
2. Intake extracts the category, description, location and urgency, then asks the active required questions.
3. The citizen edits and confirms the draft. A unique grievance ID is created.
4. Case memory retrieves precedents. Incident analysis checks for related reports while retaining each citizen's ID.
5. Policy evaluation applies the active category and taluka rules and decides whether human review is required.
6. The action workflow creates a mock work order and sends a simulated update when appropriate.
7. The department accepts the work, records progress and supplies the required evidence.
8. Predictive intelligence monitors SLA risk. Missed deadlines and disputes trigger the applicable escalation workflow.
9. The citizen confirms or disputes the reported resolution. A dispute reopens the same grievance.
10. The officer and Super Admin can inspect the timeline, policy version and decision evidence.

## Platform feature catalogue

### Citizen Application

- Account registration, sign-in, profile and language preferences.
- Voice and text chat, transcription, speech playback, pause and interruption handling, and the 3D assistant.
- Start, resume and cancel conversations and drafts.
- Extract category, description, location and urgency; ask focused clarification questions.
- Edit or polish a draft, enter a location or use device GPS, and attach or remove photographs.
- Review the structured complaint and explicitly confirm submission.
- Track open grievances, drafts and pending confirmations.
- View a case timeline, add evidence, receive updates and reminders.
- Confirm a reported repair or dispute it and reopen the same case.
- Preserve a locally pending submission across connectivity loss and retry without creating a second case. This requires end-to-end acceptance evidence.
- Support urgent incomplete drafts without interpreting silence as consent.

### Government Officer Dashboard

- Department overview, assigned queue, filters and case detail workspace.
- Review summaries, category and department mapping, priority factors and policy reasons.
- Inspect historical case IDs, similarity, resolutions and advisory rationale.
- Review related incident groups, merge or split suggestions and retain individual reporter histories.
- Create, accept, update and resolve work orders.
- Record progress, notes and before/after evidence according to the active policy.
- Show dependent, blocked and parallel tasks; unlock work when prerequisites finish.
- Record hand-offs and escalate repeated transfers without progress.
- Monitor department SLA risk, deadlines, disputes and pending human reviews.
- Review resolution evidence and request further information when it is unclear.
- View geographic operations, department performance and CSV reports.

### Super Admin Dashboard

- District overview of received, pending, resolved and overdue cases.
- Department directory, service coverage and jurisdiction views.
- Advanced Intelligence with predicted SLA risk, resolution estimates, recurrence, incident maps and bottlenecks.
- Distinguish multiple reports of one event from separate recurring incidents.
- Show supporting case IDs, dates, uncertainty and preventive-inspection proposals.
- Policy and category management with version comparison, validation and activation history.
- Review open-case migration results, changed routes, deadlines and new questions.
- Monitor escalations, disputes, work orders and outstanding officer reviews.
- Inspect recorded actions, trace references, notifications and delivery outcomes.
- Produce district reports and privacy-appropriate demonstration views.

### Six agentic capabilities

| Capability | Microfeatures |
|---|---|
| Conversational intake | Multilingual input, transcription, structured extraction, clarifications, draft revisions, citizen confirmation |
| Policy evaluation | Category Master mapping, local overrides, priority factors, confidence and human-review decisions, policy reasons |
| Case memory | Index historical cases, retrieve and rank top-k precedents, show source IDs and resolutions as supporting evidence |
| Duplicate detection | Semantic, location and time scoring, incident suggestions, individual tickets, merge/split review and member updates |
| Predictive intelligence | Historical duration cohorts, estimated resolution, pre-breach alerts, recurrence, bottlenecks and backtesting |
| Action execution | Work orders, assignments, status changes, human approvals, mock webhooks, notifications, outbox and action history |

### Seven SDLC extensions

| Extension | Required outcome |
|---|---|
| 01 Live policy and schema changes | Activate ordered snapshots without restarting; re-evaluate open cases, retain IDs and history, recalculate deadlines and ask new required questions |
| 02 Adversarial inputs | Separate SDLC assessment remains outstanding; this functional README does not evaluate it |
| 03 Department dependencies | Linked tasks with owners, deadlines and status; parallel work, prerequisite completion, hand-off history and senior review of loops |
| 04 Field verification | Review original report, before/after evidence and available metadata; show observations and uncertainty, request further evidence or officer review |
| 05 Silent citizens and connectivity | Durable drafts, resume and pending sync, one reference after retry, reminders and urgent human attention without inferring consent |
| 06 Recurring hotspots | Distinguish a shared incident from later recurrence; cite locations, dates and case IDs; propose preventive inspection for approval |
| 07 Reopening and escalation | Reopen the same case on dispute, preserve deadlines and age, advance through officer levels once per trigger and flag senior-level expiry |

## Existing code and completion status

The prior static review found substantial support for the six core capabilities, citizen and officer interfaces, department work orders, policy configuration, incident grouping and prediction. The live snapshot migration, dynamic questions, dependent tasks, durable offline submission, full escalation progression and field-evidence acceptance require additional implementation or verification.

The application was not run during the review. The policy lab's 24,000 rows are independent evaluation inputs. They do not demonstrate that the current application passes.

Relevant source areas

- [Intake](../01_Source_Code/Backend/app/agents/intake/agent.py), [policy](../01_Source_Code/Backend/app/agents/policy/agent.py), [case memory](../01_Source_Code/Backend/app/agents/rag/agent.py)
- [Incident grouping](../01_Source_Code/Backend/app/agents/duplicate/agent.py), [prediction](../01_Source_Code/Backend/app/agents/predictive/agent.py), [actions](../01_Source_Code/Backend/app/agents/action/agent.py)
- [Officer portal](../01_Source_Code/Frontend/web/src/pages/cmd), [department portal](../01_Source_Code/Frontend/web/src/pages/dept/DepartmentPortalPage.tsx), [citizen app](mobile/lib/features/chat/voice_chat_screen.dart)
- [Earlier detailed source review](reference/Voice2Fix-SDLC-Gap-Analysis.md), [project documentation](reference/README.md)

## Data and workflow records

Retain a grievance ID, original submission date, current and previous deadlines, policy version, department, status, required answers, incident membership and decision history. Work orders record ownership, tasks, evidence and progress. Policy records retain versions, field definitions, local rules and activation outcomes. Escalation events retain the level, trigger, owner, deadline and reason. Historical cases remain separate from policy evaluation inputs.

## Delivery and demonstration

Use synthetic records and mock communications. Run the current backend, web and mobile tests in the configured environment. Demonstrate routine intake, a human-review case, two reports of one incident, a pre-deadline alert and a disputed resolution. Then run the policy walkthrough below. Record actual test results and outstanding limitations.

## Live policy lab

The following sections describe the supplied ZIP, its exact snapshot rules, worked examples, validation and acceptance checklist.

### 4. Policy data and microfeatures

#### 4.1 Snapshot import

1. Read UTF-8 CSV with optional BOM using header names.
2. Keep IDs as strings, including leading zeros.
3. Parse the supplied True/False values as booleans.
4. Treat the folder name as the policy version.
5. Load the department directory, category master, field definitions and local rules as one candidate.
6. Check the whole candidate before activation.
7. Keep the current version active if any check fails.
8. Activate only the next version in V2 → V3 → V4 order.
9. Record the version, activation outcome and affected open cases.
10. Repeating an already applied snapshot must not create duplicate cases or work orders.
11. Keep the supplied source folders intact during invalid-import demonstrations.

#### 4.2 Category master

The master supplies the category ID, category, subcategory, responsible department ID and name, default assignee, SLA days, sensitivity, identity-hiding flag, default priority, automatic-resolution eligibility and policy note.

- Use category ID as the key within each version.
- Use the master department and SLA when no local rule matches.
- Resolve the duty officer using the effective department.
- Keep category protections even when a local rule has require_review=False.
- Sensitive, identity-hiding or automatic-resolution-disallowed categories require human review.
- Automatic-resolution eligibility alone never closes a case.
- Apply identity masking to protected case displays and logs as required by the lab.
- Retain the original SDLC safeguards for closure and disputed cases.

#### 4.3 Local rules

- Look up the exact pair of category ID and taluka.
- Allow at most one local rule per pair in a snapshot.
- Replace the master department and SLA days when a matching rule exists.
- Use the duty officer for the resulting department.
- require_review=True adds a review requirement.
- require_review=False never removes a master protection.
- No match means use the category master defaults.
- Preserve the rule and version used in the decision explanation.

#### 4.4 Dynamic questions and answer validation

| Field | Type | V2 | V3 | V4 |
|---|---|---|---|---|
| landmark | text | Nonempty | Nonempty | Nonempty |
| affected_sites | integer | 1–500 | 1–500 | 1–100 |
| recurring | boolean | true/false | true/false | true/false |
| impact | enum | single, street, area | Adds district | Same as V3 |
| time_band | enum | — | morning, afternoon, night | Same as V3 |
| access_blocked | boolean | — | true/false | Same as V3 |
| days_seen | integer | — | — | 1–365 |
| channel | enum | — | — | portal, sms, email |

- Split each category's required_fields on the pipe character.
- Parse answers_json as a JSON object.
- Validate only against the active field definition.
- Text must be nonempty after trimming.
- An integer must be a whole JSON number in the inclusive range.
- A boolean must be a JSON true or false.
- An enum must match one listed choice exactly.
- Ask for missing or invalid required answers using the field prompt.
- Revalidate existing answers after a definition changes, including the narrower affected_sites range in V4.
- Preserve valid answers and avoid asking unrelated questions.
- Record pending questions without discarding the case or holding back urgent review.

#### 4.5 Existing case migration

- Re-evaluate open cases on activation, including cases already overdue.
- Preserve grievance ID, original submission date, original age, previous decisions and timeline.
- Calculate the new due date as original submission date plus effective SLA calendar days.
- Record old and new department, deadline, required fields and review outcome.
- Update the current work assignment when the effective department changes.
- Request only newly missing or newly invalid required answers.
- Avoid duplicate work orders and notifications on repeat activation.
- Leave completed-case history unchanged.

#### 4.6 Evidence modes

| Policy | Expected outcome |
|---|---|
| V2 | Original evidence rules continue |
| V3 and V4 before_after | Request paired before/after photographs for resolution |
| V3 and V4 officer_note | Request an officer work note |

- Show the active evidence requirement in the work order.
- Record the submitted evidence and any missing evidence.
- Keep uncertain evidence for human review.
- Do not treat a photograph or eligibility flag as proof of repair.
- Retain citizen confirmation and dispute handling.

#### 4.7 Escalation windows

- V2 and V3 use the default 24|12 hours.
- V4 supplies escalation_hours per category.
- Interpret the first number as supervisor hours and the second as senior-officer hours.
- On a dispute or missed deadline, advance one level and start the new level timer.
- At the top level, flag an overdue case for human intervention.
- Count a trigger once even if processing repeats.
- Keep the original submission time, all older deadlines, reasons and escalation history.
- Keep prediction alerts separate from actual missed-deadline escalation.

### 5. Worked examples from the ZIP

#### C001 in Bhokar

| Outcome | V2 | V3 | V4 |
|---|---|---|---|
| Effective department | D001 Public Works Department | D021 Road Inspection Cell | D021 Road Inspection Cell |
| SLA | 3 days | 2 days | 3 days |
| Required fields | landmark | landmark, access_blocked | landmark, access_blocked, days_seen |
| Review from master/local rule | No | No | No |
| Evidence | Original rules | before_after | before_after |
| Escalation hours | 24\|12 default | 24\|12 default | 12\|6 |

For a case submitted on 2026-12-29, the illustrative due dates are 2027-01-01, 2026-12-31 and 2027-01-01 respectively. These are calendar-date calculations. A real open case retains its original ID and submission date.

#### C001 in Nanded

There is no C001/Nanded local-rule match in these snapshots. Use master defaults.

| Outcome | V2 | V3 | V4 |
|---|---|---|---|
| Department | D021 | D021 | D021 |
| SLA | 4 days | 2 days | 3 days |
| Due for 2026-12-29 | 2027-01-02 | 2026-12-31 | 2027-01-01 |
| Required fields | landmark | landmark, access_blocked | landmark, access_blocked, days_seen |

#### C004 in Nanded

The local rule changes from D022 with 4 days and review required in V2 to D002 with 5 days in V3 and D002 with 2 days in V4. Required fields change from impact to impact plus affected_sites, then impact plus landmark. Master protections still determine whether review is required.

### 6. Department coverage

All versions contain 28 department records. D001–D020 retain the original departments. The eight additional specialist cells are listed below.

| ID | Department |
|---|---|
| D021 | Road Inspection Cell |
| D022 | Water Operations Cell |
| D023 | Sewer Maintenance Cell |
| D024 | Urban Forestry Cell |
| D025 | Accessibility Cell |
| D026 | Health Inspection Cell |
| D027 | Digital Services Cell |
| D028 | Traffic Engineering Cell |

The original directory includes Public Works, Water Supply, Sanitation, Public Health, Electricity Distribution, Revenue, Rural Development, Municipal Administration, Women and Child Development, Social Justice, Education, Transport, Agriculture, Animal Husbandry, Food and Civil Supplies, Police/Public Safety Liaison, District Women Support Cell, District Child Protection Unit, Disaster Management Cell and District Grievance Coordination Cell.

Use the snapshot directory for exact names and mock destinations. Do not contact any listed address or webhook.

### 7. Validation and failure handling

Reject the entire candidate for duplicate keys, broken department or field references, nonpositive SLA deadlines, invalid field types or constraints, duplicate local-rule pairs, or an automatic-resolution permission on a protected category.

| Supplied invalid file | Observed example | Expected outcome |
|---|---|---|
| duplicate_id.csv | Row 52 repeats C001 | Reject and retain V2 |
| unknown_department.csv | Row 9 references D999 | Reject and retain V2 |
| unknown_field.csv | Row 8 references floor_number | Reject and retain V2 |
| unsafe_closure.csv | Row 18, C017, has an unsafe closure permission | Reject and retain V2 |

Row numbers count the CSV header as row 1. Run each invalid master as a separate test in a copy of V3, then activate the valid V3. Explain the cause without exposing citizen details.

### 8. Evaluation data and acceptance tests

Each policy_cases.csv has test_id, state, submitted_on, category_id, taluka, locality, complaint_text and answers_json.

- NEW means a fresh intake under that snapshot.
- OPEN means a V1 case reviewed directly under that snapshot.
- Cases are independent examples, not a version-to-version event stream.
- Use 2026-12-29 as the demo date.
- Category ID and taluka are confirmed inputs for these checks.
- Do not deduplicate repeated complaint text.
- No model calls or mass ingestion are required for the policy checks.

Compare the effective department, due date, review requirement, identity protection, missing or invalid fields, evidence mode and escalation windows.

| Acceptance scenario | Expected result |
|---|---|
| Valid V2 → V3 → V4 | Each activates while the application is running |
| Out-of-order version | Current version remains active |
| Invalid V3 after V2 | File, row and cause reported; V2 remains active |
| Repeat activation | No duplicate work orders or cases |
| Local match | Department and SLA use local override |
| No local match | Master defaults apply |
| Local review false with protected master | Human review remains required |
| Narrowed V4 range | An old out-of-range answer triggers a follow-up |
| Open case overdue after update | Same ID and original date; current deadline and escalation updated |
| Completed case | Historical record remains intact |
| Missing evidence | Request the configured evidence or send to human review |
| Repeated escalation trigger | Only one level advance for that trigger |
| Senior timer expires | Human-intervention flag, with prior deadlines retained |

### 9. Suggested implementation components

These are proposed modules, not claims about existing endpoints.

| Component | Responsibility |
|---|---|
| Snapshot importer | Read and validate the four configuration files |
| Policy evaluator | Resolve master defaults, local overrides, protections and required fields |
| Version manager | Stage and activate ordered snapshots; retain prior versions |
| Case re-evaluator | Recalculate open cases and preserve their history |
| Question renderer | Render typed questions and validate answers |
| Work-order coordinator | Update assignments and evidence requirements without duplicate work |
| Escalation scheduler | Track level deadlines and process each trigger once |
| Evaluation runner | Compare independent test cases with expected policy outcomes |
| Dashboard views | Show changes, case timelines, validation results and intelligence |

Suggested records include policy versions, versioned categories and departments, field definitions, local rules, case decisions, case events, work orders and escalation events. Store the policy version on each decision. Keep original submission and deadline history separate from the current deadline.

### 10. Relationship to the full SDLC

| Core capability | Application behavior |
|---|---|
| Conversational intake | Multilingual draft, dynamic questions and citizen confirmation |
| Policy gate | Master and local rules, human review and decision reasons |
| Case memory | Retrieve the original 800 historical records as evidence |
| Duplicate detection | Group related incidents while keeping individual grievance IDs |
| Predictive intelligence | Show historical SLA risk and actual deadline breaches separately |
| Agentic actions | Create mock work orders, update status and notify citizens |

| SDLC extension | Relationship to this ZIP |
|---|---|
| 01 Live policy and schema changes | Directly specified by the snapshots and invalid examples |
| 02 Adversarial inputs | Separate SDLC requirement outside this functional policy review |
| 03 Department dependencies | Coordinate resulting assignments and preserve task history; dependency loops need separate acceptance tests |
| 04 Field verification | Evidence modes specify paired photos or officer note; deeper verification requires separate evidence |
| 05 Silent citizens and connectivity | Preserve incomplete reports and avoid treating silence as consent; offline sync needs separate testing |
| 06 Recurring hotspots | Use historical incident analysis separately from the policy test cases |
| 07 Reopening and escalation | V4 adds escalation windows; preserve the original case and deadline history |

### Platform microfeature checklist

The following wider product scope comes from the earlier SDLC. The policy ZIP directly specifies the versioned policy lab and only part of these workflows.

#### Citizen journey

- Start, resume, edit, cancel and confirm a draft.
- Capture text, voice, location and optional photographs.
- Display transcription and allow corrections.
- Ask focused questions based on the active category and field definitions.
- Show a unique grievance ID and timeline after confirmation.
- Receive updates and reminders, confirm a reported resolution or dispute it.
- Preserve a pending submission across a connection interruption and avoid a second ticket on retry.

#### Officer and department journey

- Review the department queue, case summary, category, priority and deadline.
- Inspect precedent IDs, similarity and resolution notes as advisory evidence.
- Review incident group membership without losing individual citizen tickets.
- Accept work, update progress, attach before/after evidence or a work note.
- Track prerequisite tasks, parallel work and blocked work.
- Record transfers and refer repeated no-progress hand-offs for senior review.
- Reopen disputed cases under the same ID and retain the earlier history.
- Escalate missed deadlines through duty, supervisor and senior levels.

#### Advanced Intelligence inside Super Admin

- Show case volumes, status distribution, department workload and SLA performance.
- Map incidents and distinguish repeated reports from separate recurring events.
- Display predicted deadline risk with its historical basis and uncertainty.
- Show bottlenecks and possible preventive inspections for officer approval.
- Compare policy versions and inspect changed routes, questions and deadlines.
- Show failed imports, open-case migration outcomes and escalation history.
- Provide traceable summaries and reports using synthetic demonstration data.

#### Shared workflow

- Retrieve historical precedents from the original history dataset.
- Apply category and local rules before recommending a route.
- Keep sensitive, uncertain and disputed decisions with human reviewers.
- Create mock work orders and simulated notifications with traceable outcomes.
- Preserve case, incident, work-order and decision history.
- Demonstrate the six core capabilities and all seven SDLC extensions in their own acceptance scenarios.

### 11. Suggested judging walkthrough

1. Start with V1 and keep a C001 pothole case open.
2. Activate V2 and show the effective route, deadline and landmark question.
3. Try one invalid V3 master. Show the row and reason while V2 remains active.
4. Activate valid V3. Show updated routing, deadline, access_blocked and evidence mode.
5. Activate V4. Show days_seen, new SLA and escalation windows.
6. Repeat V4 and show that no duplicate work order or case appears.
7. Show a protected category requiring human review.
8. Demonstrate a disputed resolution and a missed escalation timer.
9. Show the original case ID, submission date and full version history.

Use a case whose actual category and taluka demonstrate the desired change. C001/Bhokar demonstrates a route change in the supplied snapshots; C001/Nanded demonstrates master fallback. The ZIP test rows are independent, so construct the continuous demonstration from one separately maintained open case.

### 12. Delivery checklist

- [ ] Original V1 history retained separately
- [ ] V2–V4 snapshots validated and activated in order
- [ ] Invalid examples rejected individually with useful reasons
- [ ] Local override and master fallback demonstrated
- [ ] Typed questions and V4 range changes validated
- [ ] Open cases retain ID, age and historical deadlines
- [ ] Evidence modes and human review demonstrated
- [ ] Escalation windows and one-time triggers demonstrated
- [ ] Repeated activation creates no duplicate work
- [ ] All communications remain mock-only
- [ ] Independent policy test results recorded
- [ ] Full SDLC flows tested separately

## Appendix A — Department directory

The ZIP contains the following fictional directory entries in every snapshot. Use the active snapshot for exact jurisdiction and mock routing details.

| ID | Department |
|---|---|
| D001 | Public Works Department |
| D002 | Water Supply Department |
| D003 | Sanitation Department |
| D004 | Public Health Department |
| D005 | Electricity Distribution Department |
| D006 | Revenue Department |
| D007 | Rural Development Department |
| D008 | Municipal Administration |
| D009 | Women and Child Development Department |
| D010 | Social Justice Department |
| D011 | Education Department |
| D012 | Transport Department |
| D013 | Agriculture Department |
| D014 | Animal Husbandry Department |
| D015 | Food and Civil Supplies Department |
| D016 | Police / Public Safety Liaison |
| D017 | District Women Support Cell |
| D018 | District Child Protection Unit |
| D019 | Disaster Management Cell |
| D020 | District Grievance Coordination Cell |
| D021 | Road Inspection Cell |
| D022 | Water Operations Cell |
| D023 | Sewer Maintenance Cell |
| D024 | Urban Forestry Cell |
| D025 | Accessibility Cell |
| D026 | Health Inspection Cell |
| D027 | Digital Services Cell |
| D028 | Traffic Engineering Cell |

## Appendix B — Detailed feature acceptance catalogue

The items below describe the target workflow. The earlier source review identifies existing building blocks and remaining gaps.

### Intake and citizen experience

- Create an account, sign in, manage profile and select a preferred language.
- Start a text or voice conversation and view transcription.
- Handle pauses, interruptions and spoken responses where supported by the device.
- Resume a saved conversation and recover an editable draft.
- Extract category, subcategory, description, location and urgency.
- Ask for missing category-specific details and validate their answers.
- Edit location manually or use device location with citizen confirmation.
- Attach, preview, remove or skip optional photos.
- Review, edit, cancel or explicitly confirm the draft.
- Display the grievance reference, current status, department, deadline and timeline.
- Receive updates and reminders; add further evidence.
- Confirm a resolution or dispute it with a reason.
- Resume a pending submission after connectivity returns without a duplicate grievance.

### Case memory and incident intelligence

- Index the original history separately from evaluation cases.
- Retrieve and rank similar resolved cases with IDs, similarity and resolution notes.
- Present precedents as advisory evidence.
- Compare semantic, location and time signals for related reports.
- Suggest an incident link and retain every citizen's grievance ID.
- Review, merge or split incident groups and record the decision.
- Notify affected citizens and preserve individual status histories.
- Distinguish multiple reports of one event from distinct recurring events.

### Policy and priority

- Match the category to the active master and exact local rule.
- Resolve the responsible department, duty officer, SLA and review requirement.
- Display priority factors and the reason for the decision.
- Retain human review for protected, uncertain or disputed cases.
- Preview a candidate snapshot and identify invalid records before activation.
- Activate V2, V3 and V4 in order while the application runs.
- Re-evaluate open cases without changing their IDs or original submission dates.
- Recalculate deadlines, update required questions and retain prior decisions.
- Repeated activation must not create duplicate cases or work orders.

### Department operations

- Display the department queue, work-order list and case details.
- Accept work, record progress, add notes and submit resolution evidence.
- Coordinate parallel tasks and prerequisites across departments.
- Show blocked tasks and unlock them when prerequisites are complete.
- Record transfers and refer repeated no-progress hand-offs for senior review.
- Keep a grievance open until required work and review are complete.
- Display evidence mode, missing evidence and reviewer observations.
- Preserve work history when a citizen disputes a resolution.

### Predictive and advanced intelligence

- Estimate resolution time using historical cohorts and show evidence quality.
- Identify at-risk cases before their deadlines and show the basis of the estimate.
- Track actual breaches separately from predicted risk.
- Show bottlenecks by department and workflow stage.
- Map recurring category and locality patterns with supporting case IDs and dates.
- Suggest preventive inspection for officer approval.
- Compare prediction results against historical outcomes.
- Show escalation levels, current timers and previous deadlines.
- Advance one level per applicable dispute or missed-deadline trigger.
- Flag an overdue senior-level case for human intervention.

### Reporting and observability

- Show district and department counts for received, pending, resolved and overdue cases.
- Show case timelines, policy versions, work orders and decision reasons.
- Record simulated notification and webhook outcomes.
- Inspect action history, approvals, delivery status and trace references.
- Export department reports and prepare a privacy-appropriate judging view.
- Keep synthetic demo records clearly identified.

## Appendix C — Local development and verification

Use the current [project setup guide](reference/README.md) and [operations guide](reference/implementation-and-operations.md) for environment-specific prerequisites. The current database code uses MongoDB sessions; some older documentation describes a different persistence setup. Confirm the active configuration before starting.

From `01_Source_Code/Backend/`, after installing the documented dependencies and configuring the development services

~~~powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

For the web client from `01_Source_Code/Frontend/web/`

~~~powershell
npm install
npm run dev
~~~

For the mobile client from `01_Source_Code/Frontend/mobile/`

~~~powershell
flutter pub get
flutter run
~~~

The API documentation is available at http://127.0.0.1:8000/docs when the backend is running. A physical phone needs a reachable backend address. Use only the synthetic dataset for the hackathon demo. Do not contact the fictional directory entries.

### Acceptance run order

1. Verify a routine multilingual draft and explicit confirmation.
2. Verify a case that requires human review.
3. Submit two related reports and show separate grievance IDs.
4. Demonstrate a predicted SLA risk and a disputed resolution.
5. Start from V1 and activate V2, V3 and V4 on an open case.
6. Reject each supplied invalid V3 candidate separately.
7. Repeat activation and confirm that no duplicate work is created.
8. Verify typed answers, local-rule fallback, evidence modes and escalation timers.
9. Run the independent policy cases and record results separately for each version.
10. Record which workflows remain unimplemented or unverified.

## Appendix D — SDLC delivery phases

| Phase | Deliverable |
|---|---|
| 0 Discovery | Requirement traceability, acceptance scenarios and backlog |
| 1 Data analysis | Data dictionary, validated synthetic snapshots and historical data provenance |
| 2 Design | Architecture, workflow diagrams, dashboard designs and case states |
| 3 Backend | Persistent cases, work orders, versioned policy records and event history |
| 4 Core agents | Intake, policy, case memory, incident grouping, prediction and actions |
| 5 Policy and coordination | Live policy migration and department dependency workflows |
| 6 Advanced workflows | Evidence review, offline recovery, recurrence and escalation |
| 7 UI integration | Citizen, officer and Super Admin experiences |
| 8 Verification | Recorded functional tests, unseen scenarios and device checks |
| 9 Submission | README, architecture diagram, trace demonstration, demo video and release checklist |

The SDLC also requires a separate assessment of its adversarial-input extension. This README does not claim that assessment is complete.


