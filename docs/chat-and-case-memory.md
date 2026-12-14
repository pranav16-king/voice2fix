# Citizen chat and case memory

## Conversation storage

Authenticated chat turns are stored in `chat_sessions` and `chat_session_messages`. A session is owned by one account; the API checks ownership when listing or restoring it. Text and voice transcripts are saved with their mode, assistant analysis, agent steps, draft reference, or ticket reference. Draft field edits remain in `draft_versions`.

The mobile Speak screen and web citizen portal (`/citizen`) offer **Recent chats** and **New chat**. Web access is restricted to authenticated citizen accounts; `/citizen/access` uses the real registration and login APIs. Starting a new session does not cancel an open draft. Restoring a session reloads its messages and the latest open draft. A draft created in the same session is continued on later turns; a separate session does not silently take over another draft. Users can cancel the active draft from the top bar or its draft card, and cancellation is retained in chat history.

## Draft analysis

Intake uses the active `CategoryMaster` rows as the allowed category/subcategory list and validates the model's choice against that table. Department and SLA are derived from the selected category master row. Location is accepted only from citizen text or explicit device GPS consent. If location or required description details are absent, the assistant asks; it does not infer an address. Photo evidence is optional unless the server's draft requirements change.

Each grievance draft turn runs a Qdrant case-memory lookup after category and location extraction. Only resolved precedents are considered. The result appears as a real `Similar grievance lookup (Qdrant)` step in the agent timeline. Similar cases are supporting context only and do not modify another grievance or determine the new report. Restricted cases are filtered for citizen access.

Confirmed live tickets are indexed in Qdrant after ticket creation. Case payloads include source provenance. Synthetic, mock, fixture, evaluation, demo, sample, test, and unknown-origin records are excluded from citizen precedent retrieval. Archived records can be used only after the dataset provenance note says `SOURCE_VERIFIED=true` and does not identify the data as synthetic. Empty case memory is reported as empty; the assistant does not substitute sample grievances.

## Dataset provenance

The files in `docs/datasets/` are synthetic evaluation data. To seed local development categories, departments, history, and Qdrant without creating sample user accounts or writing samples to MongoDB, run from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m seed.run --reference-data-only
```

The command refuses to run in production. Replace the dataset only after an approved real source and its provenance have been reviewed and verified. Do not run the unrestricted demo-account seeder for an operational environment.

## Location and photo permissions

The GPS action requests device permission only after a citizen taps it. Denial, disabled location services, or unavailable GPS is shown directly with an action to open the relevant settings where supported; the user may enter a landmark instead. Camera/gallery permission errors offer app settings. A cancelled picker stays an empty attachment state, and an upload is considered successful only when the backend returns its real attachment ID.

## 3D voice agent

The agent's floating card stays on the chat screen, defaults to the lower-right corner, and can be repositioned with a long press or grip drag. The mobile card uses the transparent model viewer; the web citizen chat embeds the same viewer with a transparent background. Voice capture is submitted as a voice turn after browser/device speech recognition returns a final transcript. Application preferences and AI/voice preferences use separate settings entries. Typed turns remain text-only; voice turns create replayable spoken replies. Web OmniVoice replies use the configured backend TTS endpoint; browser speech synthesis is an explicitly local fallback when the endpoint is unavailable.
