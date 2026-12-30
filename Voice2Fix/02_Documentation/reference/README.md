# Voice2Fix

Voice2Fix is a civic grievance redressal application with Flutter and web citizen clients, a React command centre, and a FastAPI backend. Citizens can report by text or voice, inspect an editable AI draft, and confirm submission. Confirmed tickets pass through the policy, case memory, duplicate, action, and SLA risk agents. Officers review uncertain or sensitive cases in the web command centre.

## Project components

- `01_Source_Code/Frontend/mobile/`: Flutter citizen app with multilingual chat, voice capture, draft editing, ticket tracking, and a movable 3D assistant.
- `01_Source_Code/Frontend/web/`: React/Vite citizen chat (`/citizen`) plus officer and department command centre.
- `01_Source_Code/Backend/`: FastAPI APIs, SQLAlchemy persistence, vector retrieval, agent pipeline, audit log, speech services, and 3D model endpoint.
- `02_Documentation/reference/`: agent specifications, architecture, dataset provenance, and product/design materials.

## Data integrity

The checked-in HackFusion dataset is explicitly synthetic. It is useful for local development and judging only; it is not an official source for real departments, SLAs, contacts, jurisdictions, or incidents. Do not use it for production operations. The production seeder now refuses synthetic or unverified datasets when `APP_ENV=production`. Replace it with an approved dataset and document its origin, then add `SOURCE_VERIFIED=true` to its provenance notes only after an operator has verified the source. The applications do not invent tickets, category records, history, or statistics when the API is empty or unavailable.

The reference voice audio, model weights, generated prompt cache, database, and uploads are local runtime material and are ignored by Git. Configure only a voice recording you have permission to use.

## Local setup

Use Python 3.11+ and Node.js 20+ for the backend and web client. Flutter 3.22+ is needed for the mobile app. Use separate terminals.

1. Configure the backend:

   ```powershell
   cd 01_Source_Code/Backend
   Copy-Item .env.example .env
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

   For local evaluation set `APP_ENV=development` in `01_Source_Code/Backend/.env`. Set unique `JWT_SECRET` and `WEBHOOK_SIGNING_DEFAULT_SECRET` values before a production deployment. Add a supported LLM provider key if model-backed intake is required. For local judging only, load the documented synthetic catalog/history with `python -m seed.run --reference-data-only`; it does not create fixture accounts or mirror samples to MongoDB and must not be used for real casework. Do not use `--reset` on a database containing records you need.

2. Start the API from `01_Source_Code/Backend/`:

   ```powershell
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   API schema: <http://127.0.0.1:8000/docs>. Health and configured provider readiness: <http://127.0.0.1:8000/health>.

3. Start the web client from `01_Source_Code/Frontend/web/`:

   ```powershell
   npm install
   npm run dev
   ```

   The Vite dev server proxies `/api` and `/health` to `http://127.0.0.1:8000`. Override with `VITE_PROXY_TARGET` when needed.

4. Start the mobile client from `01_Source_Code/Frontend/mobile/`:

   ```powershell
   flutter pub get
   flutter run
   ```

   Set the API base URL in the app's build/runtime configuration for a physical device; `127.0.0.1` on a phone points to the phone itself. The Android live recognizer needs microphone permission and a compatible installed speech service. iOS/Web use their platform speech capability where available.

## Agent 1: citizen intake

Agent 1 is the citizen-facing entry point and the only path from a report to a ticket. It accepts real text or uploaded audio, transcribes audio through configured STT providers, detects language, classifies intent, and extracts a draft against the database Category Master. It never creates a ticket until the citizen confirms the draft. Category and location fields remain empty/unmapped when the underlying source does not provide a defensible match.

The interface displays backend analysis and trace steps; it must not imply an agent ran if the backend did not return that step. See [Agent 1 intake specification](agent%201/intake-agent-details%20%20agent%201.md) and [architecture](architecture-mermaid.md).

## Voice and 3D assistant

The current voice interaction is turn-based: client speech recognition can show partial words while listening, then the backend processes the completed turn and returns the assistant response. The optional 3D model reacts to the actual listening/thinking/speaking UI states. OmniVoice is server-side response speech synthesis, not a duplex audio conversation model. If the server cannot synthesize, the mobile client may use the operating-system voice; `/api/tts/status` reports OmniVoice configuration and readiness.

OmniVoice is disabled by default. To enable voice cloning, install the upstream runtime in a compatible environment, provide its model weights, configure a consented reference recording and exact transcript, then set `OMNIVOICE_ENABLED=true`, `OMNIVOICE_REF_AUDIO_PATH`, and `OMNIVOICE_REF_TEXT`. See [OmniVoice's installation instructions](https://github.com/k2-fsa/OmniVoice#installation). Reference audio and prompt caches are excluded from source control.

## Operational notes

- Authentication is required for citizen and staff API routes. Create accounts through the supported registration/administration flow; do not use shared demo credentials.
- External LLM, STT, Langfuse, email, WhatsApp, Qdrant, MongoDB, and media-storage integrations are configuration-dependent. Check `/health`; a configured database does not imply these external services are live.
- Unavailable external messaging is reported as unavailable/simulated according to provider state; it is not proof a message was delivered.
- The source includes explanatory proposal documents and a synthetic challenge dataset. Product claims, figures, and routing should be grounded in current database/API results.

## Documentation

- [Advanced platform audit and implementation reports](voice2fix-advanced/EXISTING_SYSTEM_AUDIT.md)
- [Requirements and implementation matrix](voice2fix-advanced/FEATURE_REQUIREMENT_MATRIX.md)
- [Test execution results and limits](voice2fix-advanced/TEST_EXECUTION_REPORT.md)
- [Related feature roadmap](voice2fix-advanced/RELATED_FEATURES_ROADMAP.md)

- [Implementation and operations guide](implementation-and-operations.md)
- [Problem statement](PROBLEM_STATEMENT.md)
- [Architecture](architecture-mermaid.md)
- [Agent architecture and workflow](detailed-agent-architectures-and-workflow-examples.md)
- [Dataset provenance](../../01_Source_Code/Database/datasets/README_dataset_notes.txt)
- [Agent 1 intake](agent%201/intake-agent-details%20%20agent%201.md)
- [Agent 2 policy](agent%202/policy-agent-command-center-details.md)
- [Agent 3 case memory](agent%203/rag-case-memory-details.md)
- [Agent 4 duplicate grouping](agent%204/duplicate-grouping-agent-details.md)
- [Agent 5 predictive SLA](agent%205/predictive-sla-agent-details.md)
- [Agent 6 action gateway](agent%206/tool-use-action-agent-details.md)
