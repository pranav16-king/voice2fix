# Voice2Fix — Final Production Verification

**Date:** 2026-12-22

---

## 1. Automated Verification Summary

| Check | Result | Notes |
|---|---|---|
| Full-repo Sarvam grep (`backend/app`, `backend/scripts`, `backend/tests`, `mobile/lib`, `mobile/test`, `mobile/android/app/src`, `frontend/src`) | **PASS (`0` matches)** | All `sarvam`, `saaras`, `bulbul`, `simran` references removed from active code. |
| Backend `pytest` (`test_pipecat_pipeline.py`, `test_live_voice.py`, `test_realtime_voice_listening.py`, `test_streaming_and_scale.py`, `test_multilingual_voice_acceptance.py`) | **PASS (`57 passed, 3 warnings`, `50.20s`)** | Warnings: upstream `opentelemetry._logs` deprecation + Pipecat `PipelineTask`/`PipelineRunner` 2.0 deprecation notices. |
| Live Gemini Live (`bidiGenerateContent`) probe | **PASS** | `gemini-3.1-flash-live-preview` connected and returned Marathi audio in `839 ms` TTFA. |
| Live Gemini TTS → STT round-trip probe (`mr-IN`, `hi-IN`, `en-IN`, `auto`) | **PASS** | `0.0%` WER/CER on `mr-IN` and `hi-IN`; clean durations (`2.28–4.31 s`) after prompt-leak fix. |
| Six-agent & draft confirmation isolation | **PASS** | `build_civic_tools` exposes only `lookup_my_tickets`, `get_civic_categories`, `prepare_grievance_draft` (zero submit/confirm/assign/close tools). |
| WebRTC signaling auth & status endpoint | **PASS** | `GET /api/voice/status` returns Pipecat/Gemini/Silero metadata (no secrets); unauthenticated `POST/PATCH /api/voice/webrtc/offer` rejected with `401`/`403`. |
| Flutter analyze (`--no-pub --no-fatal-infos`) | **PASS (`0` errors, `0` warnings)** | 2 pre-existing minor info lints (`chat_provider.dart:4122`, `draft_location.dart:100`). |
| Flutter voice tests (`voice_acceptance_test.dart`, `live_duplex_test.dart`, `live_voice_test.dart`) | **PASS (`19 / 19`, `9s`)** | Covers pause sensitivity, duplex protocol, barge-in, 3D companion, draft cards, cancellation, self-echo. |

## 2. Mobile APK Size & Deployment Status
- Last built compressed split-per-ABI APKs (pre-Pipecat Dart rename; zero new Dart/native packages added so delta expected `< 10 KB`):
  - `Voice2Fix-Railway-arm64-v8a.apk`: **`26.23 MB`** (target: `< 50 MB`)
  - `Voice2Fix-Railway-armeabi-v7a.apk`: **`24.07 MB`**
  - `Voice2Fix-Railway-x86_64.apk`: **`27.71 MB`**
- **Action required before deploying to production:**
  1. Set `GEMINI_API_KEY` (and optional `WEBRTC_ICE_SERVERS` with TURN for symmetric NATs) in `backend/.env` and Railway Variables. *(Not written automatically so `.env` remains untouched.)*
  2. Rebuild and push `pranav16143/voice2fix-backend:latest` (note: Docker image size will grow due to `pipecat-ai[silero,webrtc]`, `aiortc`, `opencv-python-headless`, and `onnxruntime` — verify Railway RAM/disk budget during build).
  3. Rebuild compressed split-per-ABI APKs after Flutter verification passes.
  4. Rotate the Gemini API key and MongoDB password shared in chat.

## 3. Remaining Limitations (Honest Disclosure)
- **Physical Android device tests:** `adb devices` was empty — low-end Android CPU/RAM/battery, real-microphone acoustic WER/CER, Bluetooth/cellular handoff, ICE restart over carrier NAT, and native MOS remain unverified.
- **TURN server:** Default ICE config uses public STUN (`stun:stun.l.google.com:19302`); restrictive corporate/mobile NATs require a provisioned TURN server (`WEBRTC_ICE_SERVERS`).
- **Docker image / Railway redeploy:** Not rebuilt after the Pipecat migration yet; live Railway currently runs the prior Sarvam-based image digest (`sha256:9ffec9c3...`).
