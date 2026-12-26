# Voice2Fix — Voice Pipeline Latency Report

> All figures below are **actually measured** on this workstation (Windows 11, Python 3.11 `.venv`, offline `mongomock`). External network/device metrics marked **Pending device measurement** require a real Android device and live network.

## 1. Measured Backend Pipeline Latency (17-Case Mixed-Language Run)

| Scenario | Sample Count | Median | p95 | Notes |
|---|---|---|---|---|
| Offline language detection + normalization + Category Master match (`nlp.py`, no external translate/LLM) | 17 | **3.7 ms** | **5.7 ms** | Deterministic local execution (`T01` cold run hit GoogleTranslator 429 at `3927.8 ms` before switching to offline fallback). |
| Cold live run with external `GoogleTranslator` 429 + `GROQ_API_KEY_FALLBACK` RPD limit (100/100) | 17 | **635.7 ms** | **1403.6 ms** | First request `6564.6 ms` due to external 429 backoff; subsequent calls `270–1404 ms`. |

### Operational Bottleneck Observed
- During live test execution on `2026-12-25 17:18 IST`, `GoogleTranslator` returned `TooManyRequests` (5 req/s cap) and `GROQ_API_KEY_FALLBACK` (`openai/gpt-oss-20b`) returned HTTP `429` (`RPD 100/100`), forcing failover to `GROQ_API_KEY_EXTRA`.
- Fast local deterministic detection + keeping `POST /api/chat/stream` persistent reduces avoidable turn overhead.

## 2. Configured Client Timing Constants (Engineered Targets, Not Acoustic Measurements)

| Stage | Configured Value | File |
|---|---|---|
| AEC barge-in capture frame | 20 ms (320 samples @ 16 kHz mono PCM16) | `DuplexAudio.kt` |
| Adaptive speaker-bleed warmup | 300 ms (15 frames) | `DuplexAudio.kt` |
| Sustained speech trigger for barge-in | 180 ms (9 consecutive frames ≥ `max(2.8 × floor, 1250 RMS)`) | `DuplexAudio.kt` |
| Post-interruption STT restart delay | 80 ms | `chat_provider.dart` |
| Post-TTS residual echo cooldown | 2200 ms (transcript echo filter only) | `chat_provider.dart` |
| Post-TTS STT auto-resume delay | 320 ms | `chat_provider.dart` |

## 3. Metrics Pending Real Android Hardware Benchmarking

The following cannot be measured accurately in headless desktop unit tests and remain **Pending device measurement**:
- Acoustic VAD onset latency (target: 50–150 ms)
- Speaker-to-TTS-stop interruption latency (target: 100–300 ms)
- First partial STT transcript latency on Wi-Fi / 4G / 5G (target: 100–300 ms)
- Final transcript latency after end-of-speech (target: 300–800 ms)
- First AI response token over live Railway deployment (target: 300–800 ms)
- First audible `flutter_tts` audio frame (target: 700–1,500 ms)
- Measured self-listening rate during 10-minute silent loudspeaker playback (target: 0)
