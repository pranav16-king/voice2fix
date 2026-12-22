# Voice2Fix — Sarvam AI to Pipecat Migration Report

**Date:** 2026-12-22  
**Status:** Complete across active backend, mobile, scripts, and tests (`0` remaining `sarvam|saaras|bulbul|simran` matches in `backend/app`, `backend/scripts`, `backend/tests`, `mobile/lib`, `mobile/test`, `mobile/android/app/src`, `frontend/src`).

---

## 1. Provider Evaluation (Measured vs Public Criteria)

| Provider | Marathi / Hindi / EN | Latency (Measured on User Key / Public Docs) | Cost / Free Tier | Decision |
|---|---|---|---|---|
| **Gemini Live (`gemini-3.1-flash-live-preview`)** | Native South Asian audio + verified `0.0%` round-trip WER on MR & HI; `mr-IN` auto-detection on MR+EN mix | **`839 ms`** first audio (`conn=1144 ms`, `total=2661 ms`) | Lower token pricing + AI Studio free tier; user supplied active key | **Selected (Primary Live S2S)** |
| **Gemini Live (`gemini-3.8-live`)** | Verified Marathi reply `'मी कशी मदत करू?'` | `1104 ms` first audio (`conn=1479 ms`, `total=2584 ms`) | Same project key | **Selected (Live Fallback)** |
| **Gemini Live (`gemini-2.5-flash-native-audio-latest`)** | Verified Marathi reply `'ठीक आहे.'` | `2281 ms` first audio (`conn=1041 ms`, `total=2788 ms`) | Same project key | Available fallback |
| **OpenAI Realtime API** | English-first; weaker regional Marathi/Hindi accents (no OpenAI key in `.env`) | Not benchmarked (no key) | Higher audio token cost, no free tier | **Rejected** |
| **Gemini TTS (`gemini-3.8-flash-lite-tts`)** | Native `mr-IN`, `hi-IN`, `en-IN`, `Aoede` voice | **`2.4–5.1 s`** full WAV (`audio/wav`) | Same project key | **Selected (Modular TTS)** |
| **Gemini STT (`gemini-3.5-flash-lite`)** | `0.0%` round-trip WER on MR & HI | **`2.2–5.5 s`** full utterance | Same project key | **Selected (Modular STT)** |
| **Groq `whisper-large-v3-turbo`** | Reuses existing `GROQ_API_KEY_*` pool | Not live-benchmarked | Existing project keys (zero new billing) | **Selected (STT Fallback)** |

## 2. Files Added, Modified, and Removed

### Added
- `backend/app/voice/pipecat_pipeline.py`
- `backend/app/voice/webrtc_router.py`
- `backend/tests/test_pipecat_pipeline.py`
- `mobile/lib/features/chat/web_voice_audio.dart`
- `mobile/lib/features/chat/web_voice_audio_stub.dart`
- `mobile/lib/features/chat/web_voice_audio_web.dart`

### Deleted (Sarvam-specific mobile files)
- `mobile/lib/features/chat/web_sarvam_audio.dart`
- `mobile/lib/features/chat/web_sarvam_audio_stub.dart`
- `mobile/lib/features/chat/web_sarvam_audio_web.dart`

### Modified
- Backend: `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/main.py`, `backend/app/voice/{config,provider,session,router,usage,vocabulary}.py`, `backend/app/voice/README.md`, `backend/scripts/{voice_smoke,scalability_benchmark}.py`, `backend/tests/{test_live_voice,test_realtime_voice_listening,test_streaming_and_scale}.py`
- Mobile: `mobile/lib/features/chat/{chat_provider,live_duplex_io,voice_3d_assistant_sheet}.dart`, `mobile/android/app/src/main/kotlin/com/voice2fix/civic/swag_citizen_mobile/DuplexAudio.kt` (comment only)

### Bugs Fixed During Migration
1. **TTS prompt leak (`provider.py`):** `gemini-3.8-flash-lite-tts` read aloud the meta-instruction in `contents` (inflating clips from `2.3–4.3 s` to `11.4–14.0 s`). Switched to raw `contents=text` with `speech_config.language_code`.
2. **Silent clarification on Web (`chat_provider.dart`):** `_transcribeWebVoiceWav` previously called `_speakTurn` (gated on `_duplex`, always `false` on Web). Fixed to call `readAloud(...)` on Web/non-duplex.
3. **Competing auto-relisten timers (`voice_3d_assistant_sheet.dart` + `chat_provider.dart`):** Removed duplicate `isSpeaking` timer in the 3D widget; `chat_provider.dart` is now the single owner across duplex, `readAloud`, and streaming TTS paths.

## 3. Dependency Changes
Pinned in [requirements.txt](file:///d:/hackfusion%204/backend/requirements.txt):
- `pipecat-ai[silero,webrtc]==1.19.0`
- `aiortc==1.18.0`
- `soundfile==0.13.1` (adjusted from `0.14.0` to satisfy Pipecat constraint)
- `protobuf` adjusted to `6.33.6` (note: pre-existing `librosa 0.11.0` reports missing `soxr>=0.3.2`, unrelated to Voice2Fix runtime).
- Zero new mobile `pubspec.yaml` dependencies added.

## 4. Remaining Historical Artifacts (Non-Runtime)
- `backend/.env` and `backend/.env.example` were left untouched per constraint (user can remove `SARVAM_API_KEY` and add `GEMINI_API_KEY` when ready).
- Root audio clips `simran_en-IN.mp3`, `simran_hi-IN.mp3`, `simran_mr-IN.mp3` and earlier reports (`VOICE_IMPROVEMENT_REPORT.md`, `REALTIME_VOICE_AUDIT_REPORT.md`, `docs/stt-implementation.md`) were retained as historical reference.
