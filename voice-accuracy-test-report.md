# Voice2Fix — Voice Accuracy Test Report

**Date:** 2026-12-22  
**Important:** Synthetic TTS→STT round-trip tests below verify language routing, Devanagari fidelity, and pipeline wiring. They do **not** replace human-speaker field WER/CER recordings in noisy environments.

---

## 1. Live Gemini Round-Trip Accuracy (`gemini-3.8-flash-lite-tts` → `gemini-3.5-flash-lite`)

Measured directly in `task-10407` after fixing the TTS prompt-leak bug:

| Input Mode | Reference Text | Detected Locale | Round-Trip Transcript | WER | CER |
|---|---|---|---|---:|---:|
| `mr-IN` | `नमस्कार, सिडको भागात तीन दिवसांपासून पाणीपुरवठा बंद आहे.` | `mr-IN` | `नमस्कार, सिडको भागात तीन दिवसांपासून पाणीपुरवठा बंद आहे.` | **`0.0%`** | **`0.0%`** |
| `hi-IN` | `नमस्ते, शिवाजी नगर में स्ट्रीट लाइट खराब है।` | `hi-IN` | `नमस्ते, शिवाजी नगर में स्ट्रीट लाइट खराब है।` | **`0.0%`** | **`0.0%`** |
| `en-IN` | `There is a water leakage near Vazirabad in Nanded for 3 days.` | `en-IN` | `There is a water leakage near Wazirabad in Nanded for three days.` | `16.7%` | `12.2%` |
| `auto` (MR+EN) | `माझ्या ward मध्ये drainage blocked आहे.` | **`mr-IN`** | `माझ्या वॉर्डमध्ये ड्रेनेज ब्लॉक आहे.` | `66.7%`* | `60.6%`* |

*\*Script mismatch only: `auto` reference mixed Latin (`ward`, `drainage`, `blocked`), while Gemini emitted accurate native Marathi Devanagari (`वॉर्डमध्ये ड्रेनेज ब्लॉक`).*  
*Note on `en-IN`: `correction.py` deterministically normalizes `Wazirabad → Vazirabad` while preserving `verbatim_transcript` separately; `three` vs `3` is semantically equivalent.*

## 2. Offline Guarded Correction, Hallucination & DSP Accuracy

- **Guarded transcript correction (`test_realtime_voice_listening.py`):**
  - `सिड़को भागात 4 दिवसांपासून पाणी पुरवठा बंद आहे, वॉर्ड 12.` → `सिडको भागात 4 दिवसांपासून पाणीपुरवठा बंद आहे, वॉर्ड 12.` (digits `4`, `12` preserved; verbatim kept separate).
  - `Water leak near wazirabad and shivajinagar, 3 days` → `Water leak near Vazirabad and Shivaji Nagar, 3 days`.
  - Devanagari digits (`३`) preserved untouched.
- **Silence hallucination filter:** Blocks `"Thank you for watching. Please subscribe..."`, `"देखने के लिए धन्यवाद।"`, `"बघितल्याबद्दल धन्यवाद."`.
- **Clarification prompts:** Flags `[inaudible]`, `<unk>`, `confidence < 0.45` with polite `mr`/`hi`/`en` repeat prompts (now also audible on Web!).
- **Synthetic DSP VAD (`DuplexAudio.kt` + `web_voice_audio_web.dart`):** Low-freq hum (`80/120 Hz`), fan (`60/100/150 Hz`), and broadband white noise false triggers dropped to **`0 / 50`** while quiet speech stayed **`50 / 50`** (`4.95×` soft-knee boost, `0` clipped frames).
- **Pipecat Silero VAD (`test_pipecat_pipeline.py`):** Verified real 16 kHz / 512-sample ONNX inference.

## 3. Unmeasured Field Criteria (Pending Physical Device & Native Listeners)
- Real human speech WER/CER across quiet, distant, low-volume, crowded, fan, and traffic conditions: **Unmeasured**
- Native-speaker blind MOS (`>= 4/5` target) for `Aoede` across `mr-IN`, `hi-IN`, `en-IN`: **Unmeasured**
- Critical grievance detail preservation rate on real citizen calls: **Unmeasured**
