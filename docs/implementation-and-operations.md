# Implementation and Operations Guide

## Product boundary

The repository contains three runnable parts: citizen mobile app, officer web app, and FastAPI backend. SQLite is the default local database; PostgreSQL can be configured with `DATABASE_URL`. Qdrant, MongoDB, Langfuse, LLM/STT vendors, media storage, and notification providers are optional and require their own environment configuration. The `/health` response reports service state; a disabled integration must be treated as unavailable.

The included data pack is synthetic per `docs/datasets/README_dataset_notes.txt`. It must not be presented as real civic evidence. The seed command refuses synthetic or unverified data in production. For an approved real dataset, document its origin and set `SOURCE_VERIFIED=true` in that provenance file only after an operator has checked the source. Production launch also requires operational department contacts, a production database, auth secret management, and a review of all enabled integrations.

## Agent 1: intake data flow

1. `POST /api/chat/message` accepts citizen text, session, language, optional active draft, and requested intent. `POST /api/chat/voice` accepts audio and asks the configured STT provider chain for a transcript.
2. Intent routing uses current citizen tickets and Category Master records. If an LLM is unavailable, deterministic NLP may identify an issue, but conversational replies only use available database facts or generic civic guidance; no record is invented.
3. Intake normalizes and validates structured extraction against Category Master. Unmatched categories remain `UNMAPPED` / `Other` for human correction; location is only retained when stated or resolvable through configured data. Drafts and their versions are persisted.
4. The client presents the draft for citizen editing and confirmation. A confirmed draft creates an individually tracked ticket and starts the downstream agents. No silent ticket creation is part of normal intake.
5. Each decision should link to its trace/audit records. AI-derived descriptions, sentiment, confidence, urgency, and classification are estimates and remain unverified until a human/citizen confirms them.

Mobile reads categories from `GET /api/categories`. If the endpoint fails or returns no rows, the category list stays empty; it does not substitute a compiled-in Category Master.

## Agent pipeline

| Stage | Implementation | Inputs and outputs |
|---|---|---|
| 1. Intake | `backend/app/agents/intake/agent.py` | User text/audio + DB context → editable draft; citizen-confirmed draft → ticket |
| 2. Policy | `backend/app/agents/policy/agent.py` | Ticket + Category Master + evidence → route/review decision and applied rules |
| 3. Case memory | `backend/app/agents/rag/agent.py`, `backend/app/services/vector.py` | Ticket/history and embeddings → retrieved evidence with source identifiers |
| 4. Duplicate grouping | `backend/app/agents/duplicate/agent.py` | Ticket, similarity/time/location evidence → suggested/linked incident; member tickets remain distinct |
| 5. Predictive SLA | `backend/app/agents/predictive/agent.py` | Ticket deadlines and persisted history → risk assessment/alerts, with evidence basis |
| 6. Action gateway | `backend/app/agents/action/agent.py` | Policy decision → persisted actions, outbox, audit and configured integrations |

On confirmed intake, code currently indexes/retrieves RAG evidence, evaluates duplicates, evaluates policy, executes the permitted action plan, then assesses SLA risk and recurrence. Review the individual agent specifications before changing policy thresholds or side effects.

Sensitive or identity-hiding cases must remain human controlled and may never be automatically closed. AI may not reject a grievance or determine legal liability. Incidents group related work but do not replace individual tickets.

## Backend routes

FastAPI OpenAPI at `/docs` is authoritative for request schemas. Main route groups:

| Route prefix | Purpose |
|---|---|
| `/api/auth` | Registration, login, account/session and security flows |
| `/api/categories`, `/api/departments` | Master data and routing references |
| `/api/chat`, `/api/drafts` | Citizen intent, voice/text intake, draft edit/confirm/cancel and attachments |
| `/api/grievances` | Ticket history, details, status and citizen dispute/resolution loop |
| `/api/intelligence` | Evidence, similarity, policy and predictive views |
| `/api/operations` | Officer queues, review, policies, action/outbox and department operations |
| `/api/translate`, `/api/media` | Translation and media operations |
| `/api/tts` | OmniVoice readiness, synthesis and cached audio |
| `/api/assets/3d` | 3D assistant web payload/model support |
| `/health` | Database, vector, MongoDB, LLM, Langfuse and TTS service status |

Use the authenticated endpoints through the clients or inspect `/openapi.json`; permissions are role-dependent. Do not expose internal or restricted records through public links or observability traces.

## Configuration and integrations

Copy `backend/.env.example` to `backend/.env`, supply credentials out of band, and never commit `.env`. Important groups:

- `DATABASE_URL` / `SQLITE_PATH`: persistent source of truth. SQLite is convenient locally; use a managed relational DB and backup strategy for multi-user deployment.
- `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`: provider configuration used by model routing. Empty keys mean those model providers are not available.
- `FASTER_WHISPER_MODEL`: local STT model; first use may download model files.
- `QDRANT_URL`/`QDRANT_API_KEY`, `MONGODB_URI`: optional vector/mirror services.
- `LANGFUSE_*`: tracing configuration. Tracing is not public by default; configure review/access before sharing any trace.
- `BREVO_*`, `TWILIO_*`: external notifications. A local inbox or simulated provider status is not delivery confirmation.
- `OMNIVOICE_*`: optional locally hosted speech synthesis; see below.

The default local SQLite database is created from SQLAlchemy metadata at startup. The seeder imports CSV source rows and builds the configured index; production schema evolution should use reviewed migrations rather than relying on `create_all` for future changes.

## OmniVoice and spoken interaction

The mobile app uses the platform recognizer for live partial transcription when available, then sends the completed utterance to backend intake. When OmniVoice is enabled and ready, it generates response audio on the backend and the client plays its returned WAV URL. This is a turn-based voice assistant, not streaming model audio. Typed turns display text answers. Voice turns display a replayable audio response and keep the recognized user transcript in the conversation. The 3D avatar renders the checked-in GLB through the model viewer on a transparent stage and mirrors real client listening, processing, and playback state. The chat screen renders one avatar instance; the floating agent offers a single listen/send control and submits automatically when recording stops.

Application preferences are separate from AI voice preferences. Application settings control the UI language and theme; AI settings control spoken language, speech for typed replies, and whether the assistant listens again after a voice answer.

OmniVoice is disabled by default. Enable it only after installing the [upstream OmniVoice runtime](https://github.com/k2-fsa/OmniVoice#installation), providing compatible weights and hardware, and configuring a consented reference WAV plus its exact transcript. `/api/tts/status` exposes whether the provider is configured and ready. No personal voice recording or transcript is bundled in the repository. If OmniVoice is unavailable, the mobile platform TTS fallback may speak the text; that fallback must not be labeled as OmniVoice output.

## UI states and honest reporting

The mobile chat keeps categories empty on fetch failure and exposes a retryable network error. Draft creation, ticket confirmation, agent outputs, and history come from API responses. The command centre should use its loading, empty, error, authorization, and offline states rather than fabricated counts. If a chart or analysis has no persisted evidence, render an empty state instead of a zero that implies measured outcomes.

Voice status states are client UI states, not proof that the backend completed a particular agent. While the request is running, the chat shows one honest analysis state. After completion, agent names, findings, confidence, and durations are rendered from response/trace fields; never infer completed stages from animation timing. Draft history is shown only when version records are returned by the backend; the client does not fabricate authors, timestamps, or change summaries.

## Local development commands

Backend (from `backend/`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Import the documented synthetic civic catalog and history into local development SQLite and Qdrant without creating demo users or syncing samples to MongoDB:

```powershell
python -m seed.run --reference-data-only
```

This import is refused when `APP_ENV=production`. Its retrieved records are labeled as synthetic evaluation evidence in chat and must never be presented as official grievance records.

Web (from `frontend/`):

```powershell
npm install
npm run dev
```

Mobile (from `mobile/`):

```powershell
flutter pub get
flutter run
```

## Known production gates

- The checked-in category, department, and grievance-history package is synthetic; replace it with an approved real source and update provenance before production.
- `/health` reports whether the active data pack is synthetic and whether its provenance carries an operator verification attestation; the command centre warns while the source is synthetic or unverified.
- OmniVoice runtime/model weights and an authorized reference voice are environment assets; they are not installed by `requirements.txt` and are not enabled by default.
- External providers and messaging channels are not live without valid operator credentials and delivery checks.
- The existing challenge data uses sample contact and webhook values. Never contact them or treat them as operational destinations.
- Resolve outstanding security/deployment requirements (HTTPS, secure secret rotation, database migrations/backups, rate limiting, retention, privacy review, monitoring, and access controls) for the target organization.
