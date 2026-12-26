# Voice2Fix — Real-Time Multilingual Voice Implementation

> **Scope:** Existing FastAPI + Flutter + Android Kotlin voice pipeline (`lib/`, `android/`, `backend/app/`). Zero UI redesign, zero Sarvam AI dependencies, zero new paid services, MongoDB Atlas primary store.

## 1. Identified Root Causes

1. **Sequential voice / blocked barge-in:** `readAloud()` and `_tryStreamConversationalTurn.drainPlaybackQueue()` paused Android `SpeechRecognizer` during TTS playback to prevent speaker echo, with no separate barge-in detector, forcing citizens to wait until speech finished or tap `X`.
2. **Self-listening / feedback loops:**
   - `_tryStreamConversationalTurn.drainPlaybackQueue()` previously cleared `_activeSpokenReply` without setting `_ttsEchoCooldownUntil`, did not track `_lastSpokenReply`, and did not pause non-duplex Android `SpeechRecognizer` or suppress Web STT during TTS.
   - `DuplexAudio.kt` disabled `NoiseSuppressor` and `AutomaticGainControl` (`effect.enabled = effect is AcousticEchoCanceler && bargeIn`).
3. **Defaulting to English on Marathi/Hindi & Romanized speech:**
   - `multilingual.py` missed common Roman Marathi/Hindi words and ASR misrecognitions (e.g., `"magic grievance history ka"` for `"majhi..."`, `"Majhi complaint history dakhav"`, `"Meri complaint ka status batao"`), and blocked switching back to English when `hint` was `mr`/`hi`.
   - `intake/agent.py` did not preserve the last reliably detected citizen language across turns on `/api/chat/stream` and `process_intake_message`.
   - `live_speech_channel.dart` passed `displayLanguage` (UI locale, often `'en'`) in `auto` mode instead of honoring the last reliably detected citizen language (`_liveLanguage`).
4. **Silent English TTS fallback:** `voice_hardware_service.dart` fell back to `en-IN` and retried `'en'` when a Marathi/Hindi voice pack was missing without notifying the citizen.
5. **Delayed stale response interference:** Async responses and queued TTS playback lacked a monotonic `_responseGenId` turn-ownership guard.
6. **Mixed-language Category Master collisions:** `nlp.py` matched bare `"child"`/`"बच्चों"` as `C018` ahead of `C020` (school infrastructure) and `C010` (electrical hazard), and lacked explicit phrases for `C017` harassment and `C030` confidential medical complaints.
7. **Draft ↔ submitted priority drift (`DRF-20261225-0002` → `GRV-20261225-0002`):** Draft displayed `draft.urgency` (`MEDIUM`), while confirm ran `compute_holistic_priority()` (`66.3`, `HIGH`, clamped to `C003.default_priority`) **after** calling `policy.evaluate_policy(db, ticket, None, ...)` before RAG retrieval (`rag=0.50` → `0.88 × 0.875 = 0.77`). `summary_en` also copied `description_en` verbatim.

## 2. Modified Files

### Backend (`d:\hackfusion 4\backend\`)
- [multilingual.py](file:///d:/hackfusion%204/backend/app/core/multilingual.py) — Expanded Roman Marathi/Hindi markers, contextual ASR rule (`magic grievance/complaint/...`), sentence-final vs mid-sentence `ka`, tie-breaking shared Indic vocabulary, and English-switch guard.
- [priority.py](file:///d:/hackfusion%204/backend/app/core/priority.py) — New centralized priority engine (`priority-engine-v2`, configurable `35 / 60 / 80` thresholds matching `commandCentre.ts`/`department.ts`/`nandedGeo.ts`), `build_operational_summary()`, and `build_analysis_snapshot()`.
- [models.py](file:///d:/hackfusion%204/backend/app/db/models.py) — Added `Ticket.analysis_snapshot_json`.
- [policy/agent.py](file:///d:/hackfusion%204/backend/app/agents/policy/agent.py) — Delegates to `compute_priority`, preserves reviewed draft snapshot priority (only reassessing on policy version change or genuine `CRITICAL` safety trigger), removed silent `max(default_priority, band)` clamp, exposes `priority_reassessed` and `previous_priority`.
- [intake/agent.py](file:///d:/hackfusion%204/backend/app/agents/intake/agent.py) — Added `_last_established_citizen_language()`, `_detect_explicit_response_language()`, `_sync_draft_analysis_snapshot()`, updated multilingual conversational prompts, runs `rag.retrieve_evidence()` **before** `policy.evaluate_policy()`, and persists authoritative draft/ticket snapshot + concise operational `ai_summary`.
- [draft_commands.py](file:///d:/hackfusion%204/backend/app/agents/intake/draft_commands.py) — Added `stop speaking`/`थांब`/`रुको` negation guards and explicit Hindi/Marathi confirmation phrase support.
- [nlp.py](file:///d:/hackfusion%204/backend/app/core/nlp.py) — Resolved `C018`/`C020`/`C010`/`C017`/`C030` keyword collisions.
- [chat.py](file:///d:/hackfusion%204/backend/app/api/chat.py), [grievances.py](file:///d:/hackfusion%204/backend/app/api/grievances.py), [operations.py](file:///d:/hackfusion%204/backend/app/api/operations.py) — Consistent snapshot, `detected_speech_language`, `ai_summary`, `severity`, `safety_risk`, `priority_reasons`, `unknown_factors`.

### Mobile (`d:\hackfusion 4\mobile\`)
- [DuplexAudio.kt](file:///d:/hackfusion%204/mobile/android/app/src/main/kotlin/com/voice2fix/civic/swag_citizen_mobile/DuplexAudio.kt) — Fixed AEC/NS/AGC enabling; added lightweight hardware-AEC `startBargeInMonitor()` / `stopBargeInMonitor()` (16 kHz `VOICE_COMMUNICATION`, 300 ms adaptive bleed-floor warmup, 180 ms sustained-speech trigger, zero disk writes, zero audio routed to `SpeechRecognizer`).
- [live_speech_channel.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_speech_channel.dart) — Bridged `barge_in` and `barge_in_level` events with zero-overhead `_bargeInActive` gating.
- [voice_hardware_service.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/voice_hardware_service.dart) — Added `lastVoiceFallbackNotice`; stopped silently substituting English TTS for missing Marathi/Hindi voice packs.
- [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart) — Added `VoiceConversationPhase.interrupted`, `_responseGenId`, `filterEchoTranscript()`, `isEchoedDraftCommand()`, `isShortAcknowledgement()`, `isStopSpeakingCommand()`, `detectExplicitResponseLanguageCommand()`, centralized `interruptForBargeIn()`, barge-in monitor lifecycle in both `readAloud()` and streaming `drainPlaybackQueue()`, `2200 ms` echo cooldown, and `_liveLanguage` continuity on `start`/`done`.
- [voice_3d_assistant_sheet.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/voice_3d_assistant_sheet.dart) — Mapped `VoiceConversationPhase.interrupted`.
- [chat_models.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_models.dart), [draft_card_widget.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/draft_card_widget.dart) — Parsed `priority`/`priority_score`/`severity`/`safety_risk`/`ai_summary` and rendered canonical `draft.displayPriority`.

### Web Command Centre (`d:\hackfusion 4\frontend\`)
- [types.ts](file:///d:/hackfusion%204/frontend/src/api/types.ts), [model.ts](file:///d:/hackfusion%204/frontend/src/pages/cmd/case/model.ts), [Overview.tsx](file:///d:/hackfusion%204/frontend/src/pages/cmd/case/Overview.tsx), [Analysis.tsx](file:///d:/hackfusion%204/frontend/src/pages/cmd/case/Analysis.tsx) — Displayed distinct `Policy confidence · estimate`, `Intake confidence`, `Category check`, `RAG support`, `Issue severity`, `Safety risk`, v2 priority factor weights, `priority_reasons`, `unknown_factors`, and `policy_version`.

## 3. Architecture & Provider Reality

- **No Sarvam AI, no LiveKit/WebRTC media server:** `backend/app/api/voice.py` was removed previously per user instruction, and `mobile/pubspec.yaml` contains no `flutter_webrtc` or `livekit_client`.
- **Active voice transport:** Android native `LiveSpeechBridge` (`SpeechRecognizer` with API 34+ multi-language detection/switching) + `DuplexAudio.startBargeInMonitor()` (`AudioRecord` `VOICE_COMMUNICATION` with hardware AEC/NS/AGC for speaker-on barge-in detection only) + FastAPI `POST /api/chat/stream` NDJSON (`SentenceChunker`) + on-device ranked female `flutter_tts` (`mr-IN`, `hi-IN`, `en-IN`).
- **Known platform limitations:**
  1. Android `< 14` (API `< 34`) does not support dynamic multi-language switching inside a single `SpeechRecognizer` session; using explicit language chips or Android 14+ improves Devanagari accuracy.
  2. Because Android `SpeechRecognizer` cannot ingest pre-roll PCM buffers captured by `AudioRecord`, the initial ~150–250 ms syllable spoken right at interruption triggers TTS stop + STT restart cleanly but may need brief continuation. True zero-loss pre-roll duplex would require adding a cloud streaming STT/WebRTC transport (e.g., LiveKit + Gemini Live).
  3. On devices missing an installed `mr-IN` or `hi-IN` TTS voice pack, the assistant preserves the Marathi/Hindi written reply and shows a clear availability notice instead of speaking English.
  4. Physical speakerphone and Bluetooth hardware acceptance tests require an actual Android/iOS device (not available in this CI/desktop session).
