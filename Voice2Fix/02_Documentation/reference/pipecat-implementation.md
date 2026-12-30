# Voice2Fix — Pipecat Real-Time Conversational AI Implementation

**Date:** 2026-12-22  
**Framework:** `pipecat-ai[silero,webrtc]==1.19.0` (reference: https://github.com/pipecat-ai/pipecat)  
**Runtime:** Python `3.11.9`, FastAPI `0.165.1`, `aiortc==1.18.0`, `google-genai==3.7.0`, `onnxruntime==1.32.0`

---

## 1. Architecture Overview

FastAPI remains the **single application backend** (no duplicate backend or database). All 6 existing grievance agents, Category Master rules, policy gates, confirmation flow, and Flutter UI remain intact.

```mermaid
flowchart LR
  M["Flutter Mobile (20 ms PCM16)"] -->|"WSS /api/voice/live"| S["Session + _GeminiLiveSttBridge"]
  W["Flutter Web (WAV / NDJSON)"] -->|"POST /api/voice/transcribe & /speak"| R["voice/router.py"]
  RTC["WebRTC Client"] -->|"POST/PATCH /api/voice/webrtc/offer"| WR["webrtc_router.py (SmallWebRTC)"]
  S --> VAD["Pipecat SileroVADAnalyzer (16 kHz / 512)"]
  VAD --> GL["Gemini Live (gemini-3.1-flash-live-preview)"]
  WR --> P["Pipecat Pipeline + LLMContextAggregatorPair"]
  P --> VAD
  P --> GL
  P --> T["Validated Read/Draft Tools"]
  T --> A1["Agent 1 (process_intake_message -> Draft only)"]
  T --> DB["Tickets & CategoryMaster (read-only)"]
  R --> STT["Gemini STT (gemini-3.5-flash-lite) -> Groq Whisper fallback"]
  R --> TTS["Gemini TTS (gemini-3.8-flash-lite-tts -> gemini-3.1-flash-tts-preview)"]
```

## 2. Core Modules

| Module | Responsibility |
|---|---|
| [config.py](file:///d:/hackfusion%204/backend/app/voice/config.py) | `VoiceConfig`, `PRIMARY_VOICE = "Aoede"`, `FALLBACK_VOICE = "Kore"`, `VOICES` (`mr-IN`, `hi-IN`, `en-IN`), `parse_ice_servers`, `clamp_silence_ms` (`500..3000`), `normalize_keyterms` (`50 × 64 chars`). |
| [provider.py](file:///d:/hackfusion%204/backend/app/voice/provider.py) | Loop-scoped `google-genai` client (`v1beta`), pure-numpy `resample_pcm16`, `audio_part_to_wav_16k`, `speakable`, `transcribe_audio_bytes` (Gemini primary + 1 transient retry + Groq `whisper-large-v3-turbo` fallback), `synthesize_wav` (`contents=text` direct, 1 fallback to `gemini-3.1-flash-tts-preview`), and `stream_tts_pcm` (<=8192 B chunks). |
| [pipecat_pipeline.py](file:///d:/hackfusion%204/backend/app/voice/pipecat_pipeline.py) | `create_silero_vad` (`set_sample_rate(16000)` -> 512-sample ONNX frames), `build_system_instruction`, `build_civic_tools`, `create_gemini_live_service` (`GeminiLiveLLMService.Settings`), and `build_webrtc_pipeline` (`SmallWebRTCTransport`, `VADUserTurnStartStrategy`, `SpeechTimeoutUserTurnStopStrategy`, `realtime_service_mode=True`). |
| [webrtc_router.py](file:///d:/hackfusion%204/backend/app/voice/webrtc_router.py) | Authenticated `POST /api/voice/webrtc/offer` and `PATCH /api/voice/webrtc/offer` (ICE trickle via `aiortc.sdp.candidate_from_sdp`), `MAX_WEBRTC_PEERS = 16`, SDP <= 64 KB, session/peer ownership checks, `get_budget(user_id)` admission, disconnect cleanup. |
| [session.py](file:///d:/hackfusion%204/backend/app/voice/session.py) | Wire-compatible `/api/voice/live` `Session` (`644 B` 20 ms & `1284 B` 40 ms PCM16 frames, `session.ready`, `audio.ack`, `state.changed`, `transcript.partial`, `transcript.final`, `audio.chunk`, `audio.end`, `audio.error`, `settings.update`, `language.set`, `playback.interrupt`, `assistant.chunk`, `assistant.final`, `playback_only`). Server-side Silero VAD + `_GeminiLiveSttBridge` + `stream_tts_pcm`. |
| [router.py](file:///d:/hackfusion%204/backend/app/voice/router.py) | Mounts `webrtc_router`, exposes `GET /api/voice/status`, `POST /api/voice/transcribe`, `POST /api/voice/speak` (`X-Voice-Provider: gemini`, `X-Voice-Framework: pipecat`), and `WS /api/voice/live`. |
| [correction.py](file:///d:/hackfusion%204/backend/app/voice/correction.py) | Deterministic civic compound/locality fixes preserving `verbatim_transcript` separate from `corrected_transcript` (digit-signature invariant), silence-hallucination filter, quality/clarification detection, and cancellable read-only `speculative_warm_context`. |
| [vocabulary.py](file:///d:/hackfusion%204/backend/app/voice/vocabulary.py) | 10-min cached DB keyterms (`Department` + `CategoryMaster`, <=50 terms) injected into Gemini Live and STT prompts. |

## 3. Preserved Six-Agent Boundaries & Safety

`build_civic_tools(user_id, session_id)` registers **only 3 validated tools**:
1. `lookup_my_tickets(limit)` — caller-scoped DB lookup (redacts restricted summaries).
2. `get_civic_categories()` — read-only live `CategoryMaster`.
3. `prepare_grievance_draft(description, location, language)` — delegates to `process_intake_message(...)` to create/update an editable `Draft` only.

No `submit_ticket`, `confirm_draft`, `assign_ticket`, or `close_ticket` tool exists in the Pipecat tool schema. Final submission runs strictly through `POST /api/drafts/{draft_id}/confirm` -> `confirm_draft_and_run_pipeline` (Agents `3 -> 4 -> 2 -> 6 -> 5`) with per-draft locking and `IntegrityError` idempotency.

## 4. Required Configuration (No `.env` Overwritten)

`backend/.env` was **not** modified. Add these keys in `backend/.env` and Railway Variables:
- `GEMINI_API_KEY=<your-google-ai-studio-key>` (required for Gemini Live/STT/TTS)
- Optional overrides (defaults already wired in [config.py](file:///d:/hackfusion%204/backend/app/core/config.py)):
  - `GEMINI_MODEL=gemini-3.5-flash-lite` *(note: `gemini-2.5-flash` returned 404 "no longer available to new users" on the tested project)*
  - `GEMINI_LIVE_MODEL=gemini-3.1-flash-live-preview`
  - `GEMINI_LIVE_FALLBACK_MODEL=gemini-3.8-live`
  - `GEMINI_TTS_MODEL=gemini-3.8-flash-lite-tts`
  - `GEMINI_TTS_FALLBACK_MODEL=gemini-3.1-flash-tts-preview`
  - `GEMINI_STT_MODEL=gemini-3.5-flash-lite`
  - `GEMINI_VOICE_NAME=Aoede`
  - `WEBRTC_ICE_SERVERS=stun:stun.l.google.com:19302` *(add TURN URLs before symmetric-NAT production traffic)*

## 5. Pipecat 1.19 Compatibility Notes
- Used `GeminiLiveLLMService.Settings` (avoids deprecated `InputParams`).
- Wired `SileroVADAnalyzer` on `LLMUserAggregatorParams` with `VADUserTurnStartStrategy(enable_interruptions=...)` and `SpeechTimeoutUserTurnStopStrategy(..., wait_for_transcript=False)` + `realtime_service_mode=True`.
- `PipelineTask` and `PipelineRunner` emit deprecation notices targeting Pipecat `2.0.0` (`PipelineWorker` / `WorkerRunner`); functional and tested in `1.19.0`.
- Flutter community plugin `minhtri1401/pipecat_flutter` (`pipecat`) was **not** added: it lacks Web support, adds native `libjingle_peerconnection_so.so` weight, and risks AGP `9.1.0` / Gradle `9.3.1` / `compileSdk 37` breakage. Flutter reuses our lightweight `LiveDuplex` + `WebVoiceAudio` adapters against the exact same wire contracts.
