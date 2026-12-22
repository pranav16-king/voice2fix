# Voice2Fix STT Implementation & Accuracy Guide

Purpose: Exact architecture, live `saaras:v4` Realtime Streaming configuration, domain vocabulary, selective correction design, and benchmarking plan for multilingual civic speech recognition (Marathi, Hindi, Indian English, and code-mixing).
Last reviewed: 2026-12-21

## 1. End-to-End Pipeline

```mermaid
flowchart LR
  A["Microphone (Android / Web)"] --> B["AEC · NS · AGC + Pre-roll Gate"]
  B -->|"WSS /api/voice/live (16 kHz mono linear16)"| C["FastAPI Voice Session"]
  C -->|"saaras:v4 Realtime WS"| D["Sarvam STT (balanced · transcribe)"]
  D -->|"partial / final"| E["Sequence Dedupe + Verbatim Preservation"]
  E -->|"Pass 2 (optional, gated)"| F["Selective REST Retranscription + AI Correction"]
  F --> G["Existing Chat & 6-Agent Intake Pipeline"]
```

> **Transport status:** Active production transport is **`WSS /api/voice/live`** (raw 16 kHz mono PCM16, Android `DuplexAudio.kt` with hardware `AcousticEchoCanceler`, `NoiseSuppressor`, `AutomaticGainControl`). WebRTC (`aiortc` + `flutter_webrtc` + TURN + 48↔16 kHz resampler) is **not installed yet** and requires dependency/infrastructure approval before Phase 1.

## 2. Live Sarvam `saaras:v4` Configuration

Configured in [config.py](file:///d:/hackfusion%204/backend/app/voice/config.py) with **zero `.env` changes** (reuses existing `SARVAM_API_KEY` loaded server-side).

| Parameter | Value | Why |
| --- | --- | --- |
| Endpoint | `wss://api.sarvam.ai/speech-to-text-realtime/ws` | Persistent realtime streaming socket per session |
| `model` | `saaras:v4` | Latest 23-language model with code-mixing & keyterms |
| `language_code` | Explicit `mr-IN` / `hi-IN` / `en-IN` or `auto` | Avoids auto-detection drift when user picks a language |
| `stream_type` | `balanced` | Higher recognition accuracy vs `fast` |
| `mode` | `transcribe` | Punctuation-aware output with spoken numbers → digits |
| `encoding` / `sample_rate` | `linear16` / `16000` Hz mono | Native PCM16, zero transcoding on Android WS path |
| `endpointing` | `vad` | Server-side speech boundary detection |
| `threshold` | `0.3` | Captures softer regional speech cleanly |
| `silence_duration_ms` | `1000` | Tolerates natural Marathi/Hindi pauses without cutting midway |
| `min_speech_duration_ms` | `180` | Rejects short clicks/coughs |
| `keyterms` | JSON array (max `50`, ≤ `64` chars each) | Dynamic civic vocabulary from DB |

### Language Selection Mapping

| UI Option (`speechLangCode`) | Header (`X-Speech-Language`) | Sarvam `language_code` |
| --- | --- | --- |
| `auto` | `auto` | `auto` |
| `mr` | `mr-IN` | `mr-IN` |
| `hi` | `hi-IN` | `hi-IN` |
| `en` | `en-IN` | `en-IN` |

Switching the speech language while duplex is active reconnects cleanly so `saaras:v4` uses the new `language_code` immediately. For mixed Marathi–English or Hindi–English speech, benchmark `mode=codemix` against `mode=transcribe` on matched clips before switching the default.

## 3. Domain Vocabulary (`keyterms`)

Implemented in [vocabulary.py](file:///d:/hackfusion%204/backend/app/voice/vocabulary.py) and cached in memory for 10 minutes:
- Merges canonical Marathi/Hindi/English civic seed terms (`Nanded`, `नांदेड`, `महानगरपालिका`, `पाणीपुरवठा`, `ग्रामपंचायत`, `वीजपुरवठा`, `महावितरण`, `रस्त्यावर खड्डे`, `पाणी गळती`, `कचरा गाडी`, `गटार`, `Street Light`, `Drainage`, `Water Leakage`, `Public Works Department`, `taluka`, `ward`, `grievance`) with live rows from `Department.name`, `Department.jurisdictions_json`, `CategoryMaster.category`, and `CategoryMaster.subcategory`.
- Enforces Sarvam's documented limits via `normalize_keyterms()` (`MAX_KEYTERMS = 50`, `MAX_KEYTERM_LEN = 64`, case-insensitive dedupe).
- Falls back cleanly to `DEFAULT_KEYTERMS` if the DB is unavailable.

## 4. Local Audio Gating (Android)

In [live_duplex_io.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_io.dart) (`AudioGate`):
- Pre-roll lead buffer: **8 frames** (`320 ms` at `40 ms/frame`) so initial syllables are never clipped.
- Trailing silence buffer: **30 frames** (`1200 ms`) so Sarvam receives the full `1000 ms` silence window for reliable finalization.
- Adaptive RMS floor threshold: `(_floor * 2.1).clamp(75, 750)`.
- Hardware DSP in [DuplexAudio.kt](file:///d:/hackfusion%204/mobile/android/app/src/main/kotlin/com/voice2fix/civic/swag_citizen_mobile/DuplexAudio.kt): `AudioSource.VOICE_COMMUNICATION`, `AcousticEchoCanceler`, `NoiseSuppressor`, `AutomaticGainControl`, loudspeaker default when no headset/Bluetooth is attached.

> **Web note:** Flutter Web (`kIsWeb`) currently uses the browser's `SpeechRecognition` API (`web_speech_helper_web.dart`), not Sarvam `saaras:v4`, because browsers cannot attach `api-subscription-key` headers directly and `WSS /api/voice/live` is gated to Android IO.

## 5. Dual-Pass & Context-Aware Correction (Gated Next Step)

Do **not** enable pass-2 REST retranscription or LLM post-correction unconditionally before measuring baseline WER/CER, because both add latency and API cost.

1. **Pass 1 (Live, active now):** `saaras:v4` Realtime Streaming (`balanced`, `transcribe`, explicit locale, DB keyterms) renders partial text immediately and persists the authoritative final transcript.
2. **Pass 2 (Selective, planned):** Only re-send the bounded utterance PCM buffer to Sarvam REST STT when transport recorded frame drops/backpressure, the final transcript is empty despite sustained speech energy, or explicit `[inaudible]`/`<unk>` markers appear.
3. **Context-Aware AI Correction (Planned):** Use the existing intake LLM with Category Master, departments, and taluka names strictly to fix obvious phonetic/spelling errors while storing **both**:
   - `verbatim_transcript` (immutable original STT text)
   - `corrected_transcript` (validated correction)
   - **Hard guardrail:** reject any correction that adds or alters numbers, ward IDs, dates, proper names, or locations not supported by the original audio/transcript, and always require citizen confirmation before submitting any grievance ticket.

## 6. Low-Network & Edge-Case Mitigations

| Issue | Mitigation (Current / Planned) |
| --- | --- |
| Missing first words | `8`-frame (`320 ms`) pre-roll buffer in `AudioGate` (live) |
| Words cut midway | `silence_duration_ms=1000`, `threshold=0.3`, `30`-frame tail (live) |
| Wrong script / language drift | Explicit `X-Speech-Language` header → `language_code` (live) |
| Echo / self-interruption | Android hardware AEC + `looksLikeSelfEcho` on Web/fallback STT (live) |
| Repeated transcripts | Monotonic `seq` + `turn` + `utterance_idx` dedupe in `Session` and `VoiceOrder` (live) |
| Packet loss / jitter | Opus in-band FEC + adaptive bitrate + jitter buffer (requires WebRTC approval) |
| Poor noisy utterance | Selective REST retranscription on flagged segments (planned) |

## 7. Baseline Measurements vs Proposed Targets

### Measured on 20 Dec 2026 (Legacy `fast` + `verbatim` + `auto` + 5 keyterms)
Source: [README.md](file:///d:/hackfusion%204/backend/app/voice/README.md) (single synthetic clip per row; not p95 or human accuracy):

| Clip | Fast Interim (ms) | Balanced Interim (ms) | Fast WER | Fast CER |
| --- | ---: | ---: | ---: | ---: |
| Hindi | 1172 | 1718 | 12.5% | 2.9% |
| Marathi | 1672 | 1703 | 20.0% | 2.7% |
| English | 797 | 906 | 25.0% | 15.9% |
| Mixed | 1282 | 1609 | 66.7% | 44.7% |

### Proposed Testing Targets (Not Yet Measured)

| Metric | Target |
| --- | --- |
| Clean Hindi / Marathi / English word accuracy | ≥ 95% (WER ≤ 5–10%) |
| Mixed-language word accuracy | ≥ 90% |
| Noisy environment word accuracy | ≥ 85% |
| First partial transcript | ≤ 800 ms |
| Critical detail preservation (names, wards, dates) | ≥ 99% |
| Duplicate ticket creation | 0 |

Never treat LLM confidence or language-detection probability as transcription accuracy. Measure WER, CER, and exact critical-entity match separately on consented recordings.

## 8. Root-Cause Benchmark Procedure (Before Any Paid Upgrade)

1. Record 10+ consented short clips per language (`mr-IN`, `hi-IN`, `en-IN`, code-mixed) in both quiet and noisy conditions, with verbatim human ground truth.
2. Run each exact WAV/PCM clip through:
   - **Direct Sarvam REST (`saaras:v4`)** with explicit `language_code` + `keyterms` + `transcribe` (and compare `codemix` on mixed clips).
   - **Live `WSS /api/voice/live`** pipeline using the exact same PCM frames.
3. Compare WER, CER, critical entity accuracy, and first-partial latency:
   - If direct REST is much better → root cause is client mic/gating/transport.
   - If both are weak → tune `language_code`, `mode` (`transcribe` vs `codemix`), `keyterms`, and consider gated LLM correction.
4. Keep offline contract checks passing: `pytest tests/test_live_voice.py -q` and `flutter test --no-pub test/live_duplex_test.dart`.
