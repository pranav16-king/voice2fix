# Voice2Fix — Real-Time Voice Listening Audit & Incident Report

**Date:** 2026-12-21  
**Scope:** Existing Flutter (`mobile/`) + FastAPI (`backend/`) real-time voice listening & Sarvam AI pipeline  
**Constraints respected:** Zero `.env` edits, zero new paid APIs, zero unapproved heavy dependencies, zero UI/theme/navigation redesign, all 6 AI agents & confirmation gates preserved.

---

## 1. Incident Fix: Chrome DevTools `504 /api/voice/speak` & `503 /api/voice/transcribe`

**Evidence from backend log (`task-10042.log` at 18:47:48–18:48:02 IST):**

```text
18:47:48 opentelemetry.exporter.otlp.proto.http.trace_exporter: Failed to export spans batch due to timeout
18:47:54 tts_rest_error code=timeout lang=mr-IN speaker=simran_hi_conversation -> 504 Gateway Timeout
18:47:55 tts_rest_error code=timeout lang=mr-IN speaker=simran_hi_conversation -> 504 Gateway Timeout
18:48:02 POST /api/voice/transcribe -> 503 Service Unavailable (x2, no HTTP status log -> transport error)
```

### Root causes & fixes applied
1. **Fresh TLS + WebSocket handshake on every sentence (`POST /api/voice/speak`):**
   - Each streamed turn fired 3–4 separate `POST /api/voice/speak` calls. Each call opened a brand-new `wss://api.sarvam.ai/text-to-speech/ws` connection (`open_timeout=6`, `receive=10s`), causing concurrent handshake timeouts (`504`).
   - **Fix ([provider.py](file:///d:/hackfusion%204/backend/app/voice/provider.py)):** Added a bounded per-event-loop warm `PersistentSynthesizer` pool (`_REST_TTS_POOL_SIZE = 4`) reused by `synthesize_rest_wav()`, raised `open_timeout` `6 → 8s` and synthesis `receive` `10 → 18s`, and preserved the single retry-on-reconnect inside `PersistentSynthesizer.stream()`.
2. **Zero retry & silent exception swallowing on `POST /api/voice/transcribe`:**
   - Stale keep-alive / transient `httpx.HTTPError` immediately turned into `503` without retry or diagnostic logging.
   - **Fix ([provider.py](file:///d:/hackfusion%204/backend/app/voice/provider.py)):** Configured explicit `httpx.Timeout(connect=6, read=18, write=10, pool=5)`, `keepalive_expiry=30s`, `http2=False`, added 1 retry with client reset and `150 ms` backoff on transient `httpx.TimeoutException`/`httpx.HTTPError`, and logged status-free `stt_rest_transport_error type=%s attempt=%d lang=%s` (zero audio/text/key leakage).
3. **Web client timeout & cooldown guards ([chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart)):**
   - Added explicit `receiveTimeout: 12s` on streaming `POST /api/voice/speak`, marked cooldown on unexpected exceptions (triggering automatic local TTS fallback immediately), and gated Web `onUtterance` uploads on `_isSarvamSttAvailable` to stop sending wasted uploads during cooldown.

---

## 2. Real-Time Voice Listening Feature Audit Matrix

| Capability | Status Before | Status After | Notes |
|---|---|---|---|
| WebRTC real-time audio streaming | Missing | Missing (documented) | No `aiortc`, `flutter_webrtc`, STUN/TURN, or `coturn` provisioned. Adding them requires new native deps & TURN infrastructure (approval required). Current transport: `WSS /api/voice/live` (Android) + REST WAV + `POST /api/chat/stream` NDJSON (Web). |
| Sarvam AI streaming STT (`saaras:v4`) | Existing | Optimized | Preserved `saaras:v4`, `stream_type=balanced`, `mode=transcribe`, `vad_threshold=0.3`, dynamic 50-term civic keyterms. Added pooled keep-alive + 1 transient retry. |
| Voice Activity Detection (VAD) | Partial (RMS-only) | Upgraded | Added 1st-order DC-blocking high-pass (`fc ~260–265 Hz`), spectral tilt (`hpRms/rawRms >= 0.55`), ZCR band (`0.025–0.50`), asymmetric floor tracking, and 2-frame onset confirmation (or strong single frame). |
| Semantic turn detection | Partial (legacy recognizer only) | Upgraded | Wired `looksSemanticallyIncompleteClause()` into both `LiveDuplex` and `WebSarvamAudio` finals (holds only on trailing clause punctuation/conjunctions; short complete greetings dispatch immediately). |
| Adaptive mic gain / AGC without clipping | Partial (HW only) | Upgraded | Added soft-knee software makeup gain (`1.0–5.5x` Android, `1.0–4.5x` Web) applied **only** to voiced frames with hard peak ceiling at `±31000` (`0.946 FS`). Noise/hum frames remain at `1.0x`. |
| Acoustic Echo Cancellation (AEC) & NS | Existing | Preserved | Hardware `AcousticEchoCanceler`, `NoiseSuppressor`, `AutomaticGainControl` on Android; `echoCancellation`/`noiseSuppression`/`autoGainControl` on Web; plus `looksLikeSelfEcho()`. |
| Full-duplex audio & barge-in | Existing | Optimized | Continuous listening with `allow_interruptions` honored on server & client. Android framing cut from 40 ms (`640` samples / `1284 B`) to **20 ms (`320` samples / `644 B`)**; Web buffer cut from `4096` (~85 ms) to **`1024` (~21 ms at 48 kHz)**. Backend accepts **both** `644 B` and legacy `1284 B` frames. |
| Pre-roll & pause hangover buffers | Existing | Upgraded | Sized to `~360–400 ms` pre-roll and `~1200–1400 ms` hangover across 20 ms & 40 ms gates so soft sentence starts are preserved. |
| Partial & final transcript handling | Existing | Upgraded | Turn-ordered deduplication preserved; backend now emits `verbatim_transcript` and `corrected_transcript` separately plus `correction_applied`, `needs_clarification`, and `clarification_reason`. |
| Audio buffering & network recovery | Partial | Upgraded | Server jitter queue expanded to 32 frames (`640 ms` at 20 ms); client `pending` headroom adjusted to 80×20 ms (`1.6 s`); fast WS reconnect + automatic Sarvam→local fallback preserved. |
| Safe speculative read-only prep | Missing | Implemented | `speculative_warm_context()` warms keyterm/locality hints on stable `transcript.partial` (>=4 words), cancelled on revision/final. Zero DB writes, zero LLM calls, zero draft mutations. |
| Contextual transcript correction & hallucination filter | Missing | Implemented | [correction.py](file:///d:/hackfusion%204/backend/app/voice/correction.py): deterministic civic/Nanded fixes (`सिड़को`→`सिडको`, `Wazirabad`→`Vazirabad`, `पाणी पुरवठा`→`पाणीपुरवठा`) with digit-signature invariant guard (never invents/changes numbers). Filters silence hallucinations (e.g., `"Thank you for watching. Please subscribe..."`). |
| Low-confidence clarification | Partial | Upgraded | Triggers polite mr/hi/en repeat prompt on `[inaudible]`/`<unk>`/`confidence < 0.45` without fabricating complaint details. |

### Silero VAD Evaluation
- Adding on-device **Silero VAD (ONNX Runtime)** introduces roughly **12–20 MB** of native `.so` libraries per ABI (tightening headroom against the `< 50 MB` compressed APK target; current `arm64-v8a` release APK is **26.17 MB**).
- Our upgraded high-pass + spectral-tilt + ZCR + asymmetric floor + soft-knee AGC DSP adds **0 KB** of dependencies. Recommend evaluating Silero ONNX only if noisy field recordings on physical devices still show elevated false triggers after this DSP baseline.

---

## 3. Measured Offline Benchmarks (Synthetic Audio & Automated Tests)

### A. Synthetic DSP Before vs After (`DuplexAudio.kt` algorithm, 16 kHz mono, 20 ms frames)

| Signal (synthetic) | Before Triggers | After Triggers | Before Mean RMS | After Mean RMS | Mean Gain | Max Peak Before → After | Clipped Frames |
|---|---:|---:|---:|---:|---:|---|---:|
| Low-freq hum (80/120 Hz, amp 600) | 50 / 50 | **0 / 50** | 268.8 | 268.4 | 1.00× | 571.7 → 571 | 0 |
| Fan rumble (60/100/150 Hz, amp 600) | 50 / 50 | **0 / 50** | 211.9 | 211.5 | 1.00× | 519.7 → 519 | 0 |
| Broadband white noise (RMS ~50) | 20 / 50 | **0 / 50** | 50.3 | 49.9 | 1.00× | 198.3 → 198 | 0 |
| Quiet floor (RMS ~14) | 0 / 50 | **0 / 50** | 14.1 | 13.7 | 1.00× | 56.1 → 56 | 0 |
| Quiet male speech-like (130/450/1100 Hz) | 50 / 50 | **50 / 50** | 106.8 | **528.0** | **4.95×** | 267.8 → 1468 | 0 |
| Soft mid speech-like (350/700/1400 Hz) | 50 / 50 | **50 / 50** | 106.3 | **525.3** | **4.95×** | 212.0 → 1149 | 0 |
| Loud impulse peak (38k raw spike) | 25 / 25 | 25 / 25 | 9245.4 | 9159.7 | 1.00× | 38255.8 → **31000** | 25 (clamped to ceiling) |

### B. Automated Verification Results
- **Backend pytest (`test_realtime_voice_listening.py`, `test_live_voice.py`, `test_streaming_and_scale.py`, `test_multilingual_voice_acceptance.py`):** **`55 passed, 1 warning`** in `37.92s` (exit 0).
- **Flutter static analysis (`flutter analyze --no-pub --no-fatal-infos`):** **0 errors, 0 warnings** (2 pre-existing minor info lints).
- **Flutter voice suite (`voice_acceptance_test.dart`, `live_duplex_test.dart`, `live_voice_test.dart`):** **`19 / 19 passed`** in `12s` (exit 0).
- **Android APK sizes currently on disk (pre-rebuild, well below 50 MB target):**
  - `Voice2Fix-Railway-arm64-v8a.apk`: **26.17 MB** (`27,436,001 B`)
  - `Voice2Fix-Railway-armeabi-v7a.apk`: **24.04 MB** (`25,205,165 B`)
  - `Voice2Fix-Railway-x86_64.apk`: **27.64 MB** (`28,985,309 B`)

### C. Framing Latency Math (Theoretical, NOT end-to-end measured)
- Android `AudioRecord` frame wait: `40 ms → 20 ms` (**−20 ms** per frame).
- Web `ScriptProcessorNode(4096 → 1024)` at 48 kHz: `85.3 ms → 21.3 ms` (**−64 ms** local detection & barge-in step).

---

## 4. Unmeasured On-Device Targets (No Physical Android Device Attached)

`adb devices` returned empty; therefore the following **cannot** be claimed as measured yet and remain pending real hardware/field testing:
- Real-world acoustic local speech detection (50–150 ms target) & AI playback interruption (<150 ms target)
- End-to-end cellular/Wi-Fi p95 first partial transcript (200–500 ms target)
- Word Error Rate (WER), Character Error Rate (CER), low-volume real-voice recognition delta, and native MOS >= 4/5 across `mr-IN`, `hi-IN`, `en-IN`, and code-switching
- Android CPU, RAM, battery drain on low-end devices
- Updated compressed APK rebuild size after these edits (delta expected ~< 5 KB)

---

## 5. Files Changed
- [provider.py](file:///d:/hackfusion%204/backend/app/voice/provider.py)
- [correction.py](file:///d:/hackfusion%204/backend/app/voice/correction.py) (new)
- [session.py](file:///d:/hackfusion%204/backend/app/voice/session.py)
- [router.py](file:///d:/hackfusion%204/backend/app/voice/router.py)
- [DuplexAudio.kt](file:///d:/hackfusion%204/mobile/android/app/src/main/kotlin/com/voice2fix/civic/swag_citizen_mobile/DuplexAudio.kt)
- [live_duplex_io.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_io.dart)
- [live_duplex_stub.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_stub.dart)
- [web_sarvam_audio_web.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/web_sarvam_audio_web.dart)
- [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart)
- [test_realtime_voice_listening.py](file:///d:/hackfusion%204/backend/tests/test_realtime_voice_listening.py) (new)
- [live_duplex_test.dart](file:///d:/hackfusion%204/mobile/test/live_duplex_test.dart)
- [voice_acceptance_test.dart](file:///d:/hackfusion%204/mobile/test/voice_acceptance_test.dart)
