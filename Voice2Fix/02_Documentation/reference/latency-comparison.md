# Voice2Fix — Latency Comparison Report

**Date:** 2026-12-22  
**Important:** Only values directly measured during this session are reported below. Unmeasured hardware/network targets are marked **Unmeasured**.

---

## 1. Measured Gemini Live Native-Audio (`bidiGenerateContent`, Marathi prompt)

Measured directly via `task-10334` using the user's Gemini API key (`v1beta`, `Aoede` voice):

| Model | WebSocket Connect | First Audio (TTFA) | Total Turn | Audio Bytes | Marathi Output |
|---|---:|---:|---:|---:|---|
| **`gemini-3.1-flash-live-preview`** | `1,144 ms` | **`839 ms`** | `2,661 ms` | `92,642 B` | `'ठीक आहे. काय म्हणताय?'` |
| `gemini-3.8-live` | `1,479 ms` | `1,104 ms` | **`2,584 ms`** | `72,000 B` | `'मी कशी मदत करू?'` |
| `gemini-2.5-flash-native-audio-latest` | `1,041 ms` | `2,281 ms` | `2,788 ms` | `30,720 B` | `'ठीक आहे.'` |

## 2. Measured Modular TTS Fix (Before vs After Prompt-Leak Fix)

Before (`task-10390`, meta-instruction leaked into `contents`) vs After (`task-10407`, raw `contents=text` + `speech_config.language_code`), model `gemini-3.8-flash-lite-tts` (`Aoede`):

| Locale | Clip Duration (Before → After) | TTS Latency (Before → After) | STT Latency (`gemini-3.5-flash-lite`) |
|---|---:|---:|---:|
| `mr-IN` | `14.01 s` → **`4.31 s`** | `11,604 ms` → **`5,053 ms`** | `5,453 ms` |
| `hi-IN` | `12.14 s` → **`2.96 s`** | `3,954 ms` → **`2,718 ms`** | `2,160 ms` |
| `en-IN` | `11.40 s` → **`3.80 s`** | `4,648 ms` → **`2,427 ms`** | `4,011 ms` |
| `auto` (MR+EN mix) | `13.83 s` → **`2.28 s`** | `4,303 ms` → `6,607 ms` | `3,110 ms` |

Initial TTS model comparison (`task-10334`, Marathi):
- `gemini-3.8-flash-lite-tts`: **`3,254 ms`** (`audio/wav`)
- `gemini-3.1-flash-tts-preview`: `5,176 ms` (`audio/l16; rate=24000; channels=1`)
- `gemini-2.5-flash-preview-tts`: `9,479 ms` (`audio/L16;codec=pcm;rate=24000`)

## 3. Framing & Local Pipeline Overhead (Theoretical / Offline)

| Metric | Previous Baseline | Current Pipecat / 20 ms |
|---|---|---|
| Android `AudioRecord` frame window | `40 ms` (`1284 B`) | **`20 ms`** (`644 B`) |
| Web `ScriptProcessorNode` buffer (48 kHz) | `4096` (`85.3 ms`) | **`1024`** (`21.3 ms`) |
| Server-side Silero VAD ONNX load | N/A | **`390 ms`** once per session/startup (`512` samples @ `16 kHz`) |
| Mobile UI mic-level rebuild frequency | `~14×/sec` full `VoiceChatScreen` | **`0`** screen rebuilds (`ValueNotifier` scoped to wave bars + 3D stage) |
| Progressive streaming bubble updates | Per token (`~30–60×/sec`) | Throttled to **`80 ms`** (`~12.5 fps`, flushed on `done`) |

## 4. Unmeasured End-to-End Hardware / Network Metrics
- Speech-start detection latency on physical Android device (`adb devices` empty): **Unmeasured**
- End-of-turn detection latency on real human speech/pauses: **Unmeasured**
- First partial transcript p95 over Wi-Fi / 4G / weak cellular: **Unmeasured**
- Interruption-to-speaker-stop ms on physical Android hardware: **Unmeasured**
- Wi-Fi ↔ cellular switch / ICE restart recovery time: **Unmeasured**
- CPU, RAM, battery drain, and per-conversation billed cost: **Unmeasured**
