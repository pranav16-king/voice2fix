# Voice2Fix — Speech-to-Text & Voice Folder Architecture

Purpose: Current folder tree, end-to-end Mermaid architecture, platform channels, API routes, and legacy/removed file inventory for the Voice2Fix Speech-to-Text (STT) and live voice pipeline.
Last reviewed: 2026-12-26

> **Current status:** Sarvam AI (`backend/app/voice/` and `backend/app/api/voice.py`) has been **removed**. Live STT runs **on-device / in-browser** (Android `SpeechRecognizer` via `LiveSpeechBridge.kt` and Flutter Web `SpeechRecognition` via `web_speech_helper_web.dart`), paired with Android hardware-AEC barge-in monitoring (`DuplexAudio.kt`), FastAPI NDJSON streaming (`POST /api/chat/stream`), and ranked local female TTS (`flutter_tts`).

---

## 1. End-to-End Architecture Diagram

```mermaid
flowchart TD
  subgraph Android["Android Native (Kotlin)"]
    MA["MainActivity.kt"]
    LSB["LiveSpeechBridge.kt<br/>SpeechRecognizer (mr-IN / hi-IN / en-IN / auto)<br/>API 34+ dynamic language switching"]
    DA["DuplexAudio.kt<br/>AudioRecord VOICE_COMMUNICATION (16 kHz)<br/>Hardware AEC · NS · AGC<br/>startBargeInMonitor() / stopBargeInMonitor()"]
    MA --> LSB
    MA --> DA
  end

  subgraph Web["Flutter Web Fallback"]
    WSH["web_speech_helper_web.dart<br/>Browser SpeechRecognition API"]
    WVA["web_voice_audio_web.dart<br/>Web audio helper"]
  end

  subgraph Mobile["Flutter Mobile & Web App (mobile/lib/)"]
    LSC["live_speech_channel.dart<br/>MethodChannel / EventChannel bridge"]
    LD["live_duplex_io.dart (legacy WS client)<br/>Targets removed /api/voice/live"]
    CP["chat_provider.dart<br/>VoiceConversationPhase · _responseGenId<br/>filterEchoTranscript() · interruptForBargeIn()<br/>_liveLanguage continuity · 2200 ms echo cooldown"]
    VHS["voice_hardware_service.dart<br/>flutter_tts female voices (mr-IN / hi-IN / en-IN)<br/>lastVoiceFallbackNotice (no silent EN fallback)"]
    UI["voice_chat_screen.dart · voice_3d_assistant_sheet.dart<br/>draft_card_widget.dart · modify_draft_screen.dart"]
    VM["core/voice_metrics.dart<br/>Latency & event metrics"]

    LSB <-->|"com.voice2fix.civic/speech<br/>com.voice2fix.civic/speech_events"| LSC
    DA <-->|"com.voice2fix.civic/duplex<br/>(barge_in, barge_in_level)"| LSC
    LSC --> CP
    WSH --> CP
    LD -.->|"Inactive backend route"| CP
    CP --> VHS
    CP --> UI
    CP --> VM
  end

  subgraph Backend["FastAPI Backend (backend/app/)"]
    CHAT_API["api/chat.py<br/>POST /api/chat/stream (NDJSON)<br/>POST /api/chat/message · /chat/intent<br/>/drafts/* (create, patch, polish, confirm)"]
    STREAM["core/streaming.py<br/>SentenceChunker"]
    ML["core/multilingual.py<br/>detect_spoken_language()<br/>EN / MR / HI / Romanized / ASR typos"]
    NLP["core/nlp.py<br/>extract_issue_duration() · extract_people_and_households()<br/>extract_urgency() · compute_sentiment()<br/>extract_taluka_and_locality() · match_category_master()"]
    INTAKE["agents/intake/<br/>agent.py · analyzer.py · classifier.py<br/>draft_commands.py · knowledge.py<br/>memory_logic.py · progress.py"]
    PRI["core/priority.py<br/>Centralized priority-engine-v2 & snapshot"]
    MEM["services/memory.py & vector.py<br/>MongoDB Atlas + Qdrant"]

    CHAT_API --> STREAM
    CHAT_API --> INTAKE
    INTAKE --> ML
    INTAKE --> NLP
    INTAKE --> PRI
    INTAKE --> MEM
  end

  CP <-->|"HTTPS JSON / NDJSON stream<br/>(final/partial text only — no raw audio upload)"| CHAT_API
  STREAM -->|"Sentence chunks"| VHS
```

---

## 2. Folder & File Architecture Tree

```text
d:\hackfusion 4\
├── mobile/
│   ├── android/app/src/main/kotlin/com/voice2fix/civic/swag_citizen_mobile/
│   │   ├── MainActivity.kt              # Registers speech, duplex & geocode channels; lifecycle cleanup
│   │   ├── LiveSpeechBridge.kt          # Native Android SpeechRecognizer (partial/final, RMS, permissions)
│   │   └── DuplexAudio.kt               # AudioRecord hardware AEC/NS/AGC + speaker-on barge-in monitor
│   └── lib/
│       ├── core/
│       │   └── voice_metrics.dart       # Client-side voice turn & latency metrics
│       └── features/chat/
│           ├── live_speech_channel.dart # Dart bridge for speech, speech_events & duplex channels
│           ├── chat_provider.dart       # Central voice session, barge-in, echo filter, language state & API calls
│           ├── voice_hardware_service.dart  # On-device flutter_tts (mr-IN/hi-IN/en-IN), camera, GPS helpers
│           ├── voice_chat_screen.dart   # Main chat, live transcript, draft & ticket UI
│           ├── voice_3d_assistant_sheet.dart # 3D robot assistant state overlay (listening/thinking/speaking/interrupted)
│           ├── voice_guidance.dart      # Voice prompt guidance helpers
│           ├── web_speech_helper.dart   # Platform export facade
│           ├── web_speech_helper_web.dart   # Browser SpeechRecognition API implementation
│           ├── web_speech_helper_stub.dart  # Non-web stub
│           ├── web_voice_audio.dart     # Platform export facade
│           ├── web_voice_audio_web.dart # Web audio playback helper
│           ├── web_voice_audio_stub.dart    # Non-web stub
│           ├── live_duplex.dart         # Legacy duplex export facade
│           ├── live_duplex_io.dart      # Legacy WS client pointing at removed /api/voice/live
│           ├── live_duplex_stub.dart    # Non-IO stub
│           ├── chat_models.dart         # Draft, message, issue_duration & affected_people models
│           ├── draft_card_widget.dart   # Draft review card UI
│           ├── modify_draft_screen.dart # Manual & patch draft editing UI
│           ├── classification_screen.dart   # Category & routing display
│           ├── ai_agent_planning_card.dart  # Agent trace step display
│           ├── draft_location.dart      # Draft location picker/helper
│           ├── robot_web_embed*.dart    # 3D robot WebView/iframe embed (facade, web, stub)
│           └── local_3d_asset_server*.dart  # Local 3D GLB/HTML asset server (facade, io, stub)
│
├── backend/app/
│   ├── api/
│   │   └── chat.py                      # /api/chat/intent, /progress, /message, /stream, /sessions, /drafts/*
│   ├── core/
│   │   ├── streaming.py                 # SentenceChunker for incremental NDJSON → TTS playback
│   │   ├── multilingual.py              # EN/MR/HI/Romanized/ASR-typo language detection & confidence
│   │   ├── nlp.py                       # Duration, people/households, urgency (negation-safe), sentiment, locality, category match
│   │   └── priority.py                  # Single priority engine (priority-engine-v2) & analysis snapshot builder
│   ├── agents/intake/
│   │   ├── agent.py                     # Intake orchestration, persistent language, draft CRUD, confirm handoff
│   │   ├── analyzer.py                  # Live voice analysis payload & multilingual reply builder
│   │   ├── classifier.py                # Intent & category classification helpers
│   │   ├── draft_commands.py            # Voice commands (submit, stop speaking, confirm/cancel guards)
│   │   ├── knowledge.py                 # Civic knowledge helpers
│   │   ├── memory_logic.py              # Fact updates, correction history, readiness & follow-up prompts
│   │   └── progress.py                  # Streaming step progress events
│   └── services/
│       ├── memory.py                    # Draft memory persistence & MongoDB Atlas mirroring
│       └── vector.py                    # Qdrant vector store (Category Master, precedents, memory recall)
│
└── docs/
    ├── stt-implementation.md            # This file (current STT & voice folder architecture)
    ├── VOICE_IMPROVEMENT_REPORT.md      # Historical voice improvement notes
    └── voice-accuracy-test-report.md    # Historical accuracy testing notes
```

---

## 3. Active Platform Channels & Backend APIs

### Native Android ↔ Flutter Channels (`MainActivity.kt`)

| Channel Name | Type | Kotlin Class | Purpose |
| --- | --- | --- | --- |
| `com.voice2fix.civic/speech` | `MethodChannel` | `LiveSpeechBridge.kt` | Start/stop/configure `SpeechRecognizer`, permission request (`REQ_AUDIO_PERMISSION = 4401`) |
| `com.voice2fix.civic/speech_events` | `EventChannel` | `LiveSpeechBridge.kt` | Streams partial/final transcripts, RMS mic levels, language/error/state events |
| `com.voice2fix.civic/duplex` | `MethodChannel` | `DuplexAudio.kt` | Controls hardware-AEC `startBargeInMonitor()` / `stopBargeInMonitor()` and emits `barge_in` / `barge_in_level` |
| `com.voice2fix.civic/geocode` | `MethodChannel` | `MainActivity.kt` | Resolves GPS coordinates to taluka/locality via Android `Geocoder` |

### Backend Speech/Chat Endpoints (`backend/app/api/chat.py`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/chat/intent` | Lightweight intent pre-classification |
| `GET` | `/api/chat/progress` | Turn stage progress polling |
| `POST` | `/api/chat/message` | Single round-trip STT transcript → NLP/memory/draft/reply |
| `POST` | `/api/chat/stream` | NDJSON streaming conversational replies chunked by `SentenceChunker` for concurrent TTS |
| `GET` | `/api/chat/sessions`, `/api/chat/sessions/{session_id}` | Persistent chat history & transcript recall |
| `POST` / `PUT` | `/api/drafts/manual`, `/api/drafts/{draft_id}`, `/patch`, `/polish`, `/confirm`, `/cancel`, `/skip-photo` | Full draft lifecycle and confirmation gate |

---

## 4. Runtime Flow Summary

1. **Capture & STT:** User taps mic or 3D assistant button → `chat_provider.dart` starts `LiveSpeechChannel` (`LiveSpeechBridge.kt` on Android, `web_speech_helper_web.dart` on Web). Partial text updates live; final text triggers submission.
2. **Echo Protection & Barge-In:** While `flutter_tts` speaks, `DuplexAudio.kt` monitors mic energy with hardware `AcousticEchoCanceler` + `NoiseSuppressor` + `AutomaticGainControl` (300 ms adaptive bleed-floor warmup, 180 ms sustained speech trigger). On genuine interruption, `interruptForBargeIn()` stops playback, bumps `_responseGenId` to cancel stale audio/responses, sets `VoiceConversationPhase.interrupted`, and restarts listening. Non-duplex callbacks are guarded by `filterEchoTranscript()`, `isEchoedDraftCommand()`, and a `2200 ms` cooldown.
3. **Language & NLP:** `backend/app/core/multilingual.py` detects `mr`/`hi`/`en`/Romanized/code-mixed input while preserving `_liveLanguage` across turns. `nlp.py` and `agents/intake/` extract `issue_duration`, `affected_people` vs `affected_households`, urgency (word-boundary & negation-safe), sentiment (decoupled), taluka/locality, and Category Master match.
4. **Concurrent Reply & TTS:** Conversational turns stream sentence chunks via `POST /api/chat/stream` (`SentenceChunker`) directly into `voice_hardware_service.dart` (`flutter_tts` female voices for `mr-IN`, `hi-IN`, `en-IN`, surfacing `lastVoiceFallbackNotice` if a voice pack is missing rather than silently speaking English).

---

## 5. Removed / Legacy Artifacts

| Path / Artifact | Current Status |
| --- | --- |
| `backend/app/voice/` (Sarvam AI `saaras:v4` / Bulbul) | **Deleted** — no source files remain |
| `backend/app/api/voice.py` (`/api/voice/live`) | **Deleted** — no active backend WebSocket route |
| `mobile/lib/features/chat/live_duplex_io.dart` | **Legacy client still present** — references removed `/api/voice/live` (candidates for cleanup once confirmed unused) |
| `backend/app/**/__pycache__/{whisper_stt,tts,multilingual_analyzer}.cpython-311.pyc`, `backend/app/api/__pycache__/tts.cpython-311.pyc` | **Stale compiled bytecode only** — no `.py` source files exist |
| WebRTC (`aiortc` / `flutter_webrtc` / `livekit_client`) | **Not installed** in current runtime |
