# Voice2Fix — Voice, Multilingual Recognition, Settings & Deployment Report

Date: 2026-12-21  
Scope: Multilingual voice recognition (Marathi, Hindi, English, mixed speech), adaptive pause aggregation, Nanded locality normalization, independent AI settings with live runtime application, Sarvam AI STT/TTS across Android and Web, Docker image push, and compressed Railway APK build.  
Hard constraints honored: zero `.env` or `.env.example` modifications, zero new Python/Dart dependencies, all 6 AI agents and Category Master/policy/sensitivity/human-review gates preserved, HealthOS UI design tokens preserved.

---

## 1. Root Cause Analysis

| Issue Reported | Verified Root Cause | Location |
| --- | --- | --- |
| Marathi speech detected/badged as English & Romanized (`"namaskar Mein Nanded se sir ko"`) | `_effectiveSpeechLang` overrode `speechLangCode='auto'` with `ui_language` (`en`), and non-duplex `web_speech_helper_web.dart` / `live_speech_channel.dart` silently collapsed `'auto'` to `'en-IN'`. | [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart), [web_speech_helper_web.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/web_speech_helper_web.dart#L29-L35), [live_speech_channel.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_speech_channel.dart#L58-L67) |
| Web / non-HTTPS did not use Sarvam AI | `LiveDuplex` compiled to a no-op stub on Web (`kIsWeb`), and `_readWithSarvam` returned `false` on Web and non-HTTPS hosts — leaving Web on Chrome `SpeechRecognition` and browser `speechSynthesis`. | [live_duplex_stub.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_stub.dart), [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart) |
| AI settings not applied at runtime | (1) `session.py` always interrupted TTS on `vad.speech_start` ignoring `allow_interruptions`; (2) `live_duplex_io.dart` always interrupted playback on `transcribing`; (3) `config.py` hardcoded `silence_duration_ms=1000`; (4) `setSpeechLanguage` did not restart active non-duplex recognizers; (5) `toggleAllowInterruptions` and `setPauseSensitivity` did not update active WS sessions; (6) no `response_language_mode`, `pause_sensitivity`, or `SharedPreferences` persistence existed. | [session.py](file:///d:/hackfusion%204/backend/app/voice/session.py), [config.py](file:///d:/hackfusion%204/backend/app/voice/config.py), [live_duplex_io.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_io.dart), [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart) |
| Marathi vs Hindi misclassification & Roman English false positive | `_MR_GRAMMAR`/`_HI_GRAMMAR` lacked core markers (`मी`, `राहतो`, `आमच्या`, `दिवसांपासून`, `आलेलं`, `घरांना`, `तुटून`, `पडली`, etc.); English phrases like `"main gate"` / `"main road"` could trigger Roman Hindi `"main"`; `hint='en'` biased ambiguous inputs. | [multilingual.py](file:///d:/hackfusion%204/backend/app/core/multilingual.py#L18-L127) |
| Incorrect locality `"Colony (Colony Mandi)"` | `_GATE_WARD_RE` matched `colony\s+[a-z]+`, `_LOCALITY_PHRASE_RE` accepted bare generic words, and Nanded Devanagari/Roman aliases (`सिडको`, `इतवारा`, `शिवाजी नगर`, `तरोडा`, `वजिराबाद`) were missing. | [nlp.py](file:///d:/hackfusion%204/backend/app/core/nlp.py#L69-L235) |
| Draft split into `v1` → `v2` during short speaking pauses | No multi-segment utterance aggregation existed; every STT final segment immediately called `/api/chat/message`. | [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart#L430-L509) |
| Draft header showed `"English"` on Marathi drafts | The bilingual toggle button sat in the header position without a separate confirmed draft language badge derived from `draft.language`. | [draft_card_widget.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/draft_card_widget.dart#L151-L221) |
| Continuation deadlock after silent stop | `_handleSilentRecognizerStop` awaited self-cancellation of `_speechSub` inside the `EventChannel` listener, blocking `isListening` reset and next-segment delivery. | [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart#L1895-L1946) |

---

## 2. Modified & Added Files

### Backend (`d:\hackfusion 4\backend`)
- [multilingual.py](file:///d:/hackfusion%204/backend/app/core/multilingual.py): expanded MR/HI Devanagari & Romanized grammar markers, weighted Marathi suffix scoring with Hindi `-ला`/`-ना` exclusions, English `"main <noun>"` guard, `detect_language_with_confidence(text, hint)`.
- [nlp.py](file:///d:/hackfusion%204/backend/app/core/nlp.py): `_NANDED_LOCALITY_ALIASES`, removed `colony\s+[a-z]+` from `_GATE_WARD_RE`, bare-generic rejection via `is_valid_locality_name`, expanded `C010`/`C004` & sensitivity cues (with contextual `_ELECTRICAL_CURRENT_RE`), `extract_duration_and_households(text)`.
- [chat.py](file:///d:/hackfusion%204/backend/app/api/chat.py): optional `response_language` and `verbatim_transcript` on `ChatMessageRequest`.
- [analyzer.py](file:///d:/hackfusion%204/backend/app/agents/intake/analyzer.py) & [agent.py](file:///d:/hackfusion%204/backend/app/agents/intake/agent.py): separate `detected_speech_language`, `confirmed_speech_language`, `response_language`, `draft_language`; immutable `verbatim_transcript`, `corrected_transcript`, `duration_text`, `affected_households`; `C004`→`D002` (SLA 5) and `C010`→`D005` (CRITICAL, SLA 1, `sensitive=True`, `identity_hiding=True`, `auto_resolution_allowed=False`) routing metadata preserved.
- [config.py](file:///d:/hackfusion%204/backend/app/voice/config.py): `saaras:v4` (`stream_type="balanced"`, `mode="transcribe"`, `threshold=0.3`, `silence_duration_ms` clamped `500..3000`, `min_speech_duration_ms=180`), `bulbul:v4-flash` Simran-only (`simran_hi_conversation` primary), `rest_recognition_locale()` (`'auto'`→`'unknown'`), `rest_stt_url`, `clamp_silence_ms()`.
- [usage.py](file:///d:/hackfusion%204/backend/app/voice/usage.py): added `get_budget(user)` so REST STT/TTS shares hourly credit limits without colliding with an active WS slot.
- [provider.py](file:///d:/hackfusion%204/backend/app/voice/provider.py): added `pcm16_to_wav`, `transcribe_rest` (`saaras:v4` REST with DB `keyterms`), `synthesize_rest_wav` (`bulbul:v4-flash` WAV), and `silence_ms`/`stt_mode` forwarding on `recognition()`.
- [session.py](file:///d:/hackfusion%204/backend/app/voice/session.py): honors `allow_interruptions` on `vad.speech_start`, forwards `silence_ms` to Sarvam `saaras:v4`, handles live `settings.update` control frames (`allow_interruptions`, `pause_ms` → `config.update`).
- [router.py](file:///d:/hackfusion%204/backend/app/voice/router.py): added authenticated `POST /api/voice/transcribe` (max 8 MB, 50 DB civic `keyterms`, `saaras:v4`) and `POST /api/voice/speak` (`bulbul:v4-flash`, `simran_hi_conversation`, 16 kHz mono WAV); loopback-only `ws://` support + first-frame JSON auth (no JWT in URLs; unauthenticated/timeout returns `unauthorized`); `X-Pause-Ms` and `X-Allow-Interruptions` headers.
- [vocabulary.py](file:///d:/hackfusion%204/backend/app/voice/vocabulary.py): 10-minute cached civic keyterms from DB (capped at `50` terms, `≤ 64` chars).
- [test_multilingual_voice_acceptance.py](file:///d:/hackfusion%204/backend/tests/test_multilingual_voice_acceptance.py) & [test_live_voice.py](file:///d:/hackfusion%204/backend/tests/test_live_voice.py): deterministic offline acceptance + REST STT/TTS + live settings tests.

### Mobile & Web (`d:\hackfusion 4\mobile`)
- [chat_models.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_models.dart): `durationText`, `affectedHouseholds`, `verbatimTranscript`, `correctedTranscript`, `confirmedLanguage` on `GrievanceDraft`.
- [chat_provider.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/chat_provider.dart): `PauseSensitivity` (`fast` 1000ms / `adaptive` 2000ms / `relaxed` 3000ms), `VoiceConversationPhase` (11 states), `SharedPreferences` persistence for all 6 settings, removed `_effectiveSpeechLang` `'auto'`→`ui_language` override, adaptive multi-segment utterance aggregation (up to 4000 ms for incomplete sentences), `finalizePendingUtterance()`, live propagation of `setSpeechLanguage` (restarts non-duplex recognizers & reconnects duplex), `toggleAllowInterruptions`, `setPauseSensitivity`, Web Sarvam mic (`POST /api/voice/transcribe`) and Web Sarvam Simran WAV playback (`POST /api/voice/speak`), bounded 120 ms token lookup and skipped unauthenticated 350 ms TTS retry.
- [web_sarvam_audio.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/web_sarvam_audio.dart), [web_sarvam_audio_stub.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/web_sarvam_audio_stub.dart), [web_sarvam_audio_web.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/web_sarvam_audio_web.dart): browser `getUserMedia` (AEC/NS/AGC) → box-averaged 16 kHz mono Int16 WAV capture with 320 ms pre-roll, dynamic `pauseMs` VAD, and Simran `audio/wav` playback (zero new packages).
- [web_speech_helper_web.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/web_speech_helper_web.dart): removed forced `'auto'`→`'en-IN'` fallback mapping.
- [live_duplex_io.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_io.dart) & [live_duplex_stub.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/live_duplex_stub.dart): `X-Pause-Ms` / `X-Allow-Interruptions` headers, loopback `ws://` allowance, live `updateSettings()`, `_allowInterruptions` barge-in guard.
- [voice_3d_assistant_sheet.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/voice_3d_assistant_sheet.dart): maps new `VoiceConversationPhase` values cleanly and displays buffered text preview during `waitingForContinuation`.
- [app_strings.dart](file:///d:/hackfusion%204/mobile/lib/core/i18n/app_strings.dart): independent AI settings, pause sensitivity, configuration summary, duration/households, and bilingual toggle strings.
- [voice_chat_screen.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/voice_chat_screen.dart#L179-L491): scrollable HealthOS lavender AI settings bottom sheet separating **Speaking language**, **AI response language**, **Voice replies**, **Continuous conversation**, **Allow interruptions**, **Speaking pause sensitivity**, **Application language**, and **Current configuration** summary.
- [draft_card_widget.dart](file:///d:/hackfusion%204/mobile/lib/features/chat/draft_card_widget.dart#L151-L461): confirmed draft language badge (`ValueKey('draft_language_badge')`), clearly separated bilingual preview toggle (`ValueKey('draft_bilingual_toggle')`), and optional `durationText` / `affectedHouseholds` fields.
- [voice_acceptance_test.dart](file:///d:/hackfusion%204/mobile/test/voice_acceptance_test.dart) & [live_voice_test.dart](file:///d:/hackfusion%204/mobile/test/live_voice_test.dart): updated assertions and adaptive pause test timing.

---

## 3. Verification Results (Executed vs Unexecuted)

### Executed & Passed Automated Checks
| Suite / Check | Result |
| --- | --- |
| Backend: `test_multilingual_voice_acceptance.py`, `test_live_voice.py`, `test_multilingual_llm_routing.py`, `test_draft_location.py`, `test_auth_security.py` (pre-REST-endpoint snapshot) | **55 passed, 1 warning** (69.05s, exit 0) |
| Backend: `test_live_voice.py` (after adding REST STT/TTS + `settings.update` + first-frame auth timeout fix) | **17/18 passed** on full run; fixed `SimpleNamespace` typo and re-ran `test_rest_transcribe_and_speak_endpoints` → **1 passed** (6.22s, exit 0) |
| Mobile full suite (after `draft_card_widget` + backend/settings integration, prior to `web_sarvam_audio_web.dart`) | `flutter analyze`: 0 errors/warnings (1 pre-existing info in `draft_location.dart:100`); `flutter test --no-pub`: **39 / 39 passed** (exit 0) |
| Mobile after `web_sarvam_audio_web.dart` + live settings apply | `flutter analyze`: 0 errors/warnings (1 pre-existing info in `draft_location.dart:100`); `voice_acceptance_test.dart` + `live_duplex_test.dart` + `live_voice_test.dart`: **19 / 19 passed** (exit 0) |
| Flutter Web build (`flutter build web --no-pub`) | **√ Built build\web** (192.0s, exit 0; Wasm notices from third-party `flutter_tts_web.dart`) |
| Docker image rebuild & push (`pranav16143/voice2fix-backend:latest`) | **Pushed** (`sha256:c910b65dc1a601ce333e27ef82a1e4b62ee40d87f3e4f1259e07b379f788d92a`) |
| Compressed Railway APKs (`--release --split-per-abi --dart-define=API_BASE_URL=https://voice2fix-backend-production.up.railway.app`) | **Built** (exit 0, 549.2s): `Voice2Fix-Railway-arm64-v8a.apk` (`27,436,001` B / `26.2 MB`), `Voice2Fix-Railway-armeabi-v7a.apk` (`25,205,165` B / `24.0 MB`), `Voice2Fix-Railway-x86_64.apk` (`28,985,309` B / `27.6 MB`) |

### Acceptance Matrix (Tests 1–7)
| Test | Automated Offline Result | Live Device / Acoustic Result |
| --- | --- | --- |
| Test 1: Marathi grievance (`C004`/`D002`, CIDCO/Nanded, `4 days`, `50` households, SLA 5) | **PASS** (`test_multilingual_voice_acceptance.py`) | Not executed (no physical Android device attached) |
| Test 2: Natural pauses (`500ms`/`1s`/`1.5s`) aggregate into 1 draft turn | **PASS** (`voice_acceptance_test.dart`) | Not executed |
| Test 3: English UI + Marathi speech keeps `draft.language=mr` & immutable `verbatim_transcript` | **PASS** (`test_multilingual_voice_acceptance.py` + `voice_acceptance_test.dart`) | Not executed |
| Test 4: Mixed Marathi–English electric hazard (`C010`/`D005`, CRITICAL, sensitive, identity-hiding, confirm gate) | **PASS** (`test_multilingual_voice_acceptance.py`) | Not executed |
| Test 5: `allowInterruptions` gates barge-in + echo guard + live WS `settings.update` | **PASS** (`voice_acceptance_test.dart` + `test_live_voice.py`) | Not executed |
| Test 6: Network recovery / reconnect | Partial (loopback duplex reconnect PASS in `live_duplex_test.dart`) | Not executed under impaired cellular/Wi-Fi |
| Test 7: Independent settings persistence across container restarts & `startNewSession()` | **PASS** (`voice_acceptance_test.dart`) | Not executed |

---

## 4. Baseline Measurements vs Proposed Targets

From [README.md](file:///d:/hackfusion%204/backend/app/voice/README.md) (measured **20 Dec 2026**, legacy `fast` + `verbatim` + `auto` + 5 keyterms, single synthetic clip per row — **not** p95 or human accuracy; no new paid Sarvam probes were run):

| Clip | Fast Interim (ms) | Balanced Interim (ms) | Fast WER | Fast CER |
| --- | ---: | ---: | ---: | ---: |
| Hindi | 1172 | 1718 | 12.5% | 2.9% |
| Marathi | 1672 | 1703 | 20.0% | 2.7% |
| English | 797 | 906 | 25.0% | 15.9% |
| Mixed | 1282 | 1609 | 66.7% | 44.7% |

Proposed targets (unverified until real consented recordings are benchmarked): clean WER ≤ 5–10% (`mr`/`hi`/`en`), mixed ≥ 90% word accuracy, noisy ≥ 85%, first partial ≤ 800 ms, critical detail preservation ≥ 99%, native MOS ≥ 4/5, duplicate tickets = 0. See [stt-implementation.md](file:///d:/hackfusion%204/docs/stt-implementation.md) for the matched REST-vs-WS benchmark procedure.

---

## 5. Remaining Limitations & Blockers
- **Railway redeploy required:** Docker Hub now hosts `sha256:c910b65dc1a601ce333e27ef82a1e4b62ee40d87f3e4f1259e07b379f788d92a`. Railway must pull/redeploy the latest image for `POST /api/voice/transcribe`, `POST /api/voice/speak`, and `settings.update` / `X-Pause-Ms` to go live.
- **No WebRTC yet:** `aiortc`, `flutter_webrtc`, `av`/resampler, and `STUN`/`TURN` credentials are not installed/provisioned. Current live streaming uses `WSS /api/voice/live` (Android) and `POST /api/voice/transcribe` + `POST /api/voice/speak` 16 kHz mono WAV (Web, with Chrome `SpeechRecognition` fallback only on 503/401).
- **Web live partials:** On Web, `WebSarvamAudio` sends uncompressed 16 kHz mono WAV per completed utterance to Sarvam `saaras:v4` for maximum accuracy (no lossy WebM/Opus artifacts), so interim partial text appears during Chrome fallback only rather than mid-sentence on Web Sarvam REST.
- **Idempotency hardening pending (audit findings):** `tickets.draft_id` lacks a `UNIQUE` DB constraint (`backend/app/db/models.py:273`), and confirm/action routes lack client idempotency keys.
- **External infra warnings observed earlier:** Qdrant Cloud hostname DNS unreachable (local Qdrant fallback active) and MongoDB Atlas TLS handshake rejected (likely Atlas IP Access List; SQLite WAL primary active).
- **Unedited duplicate-call paths:** `frontend/index.html:40` still loads `/dom-translate.js` independently of `TranslatorProvider`, and `TranslatedText` (`mobile/lib/core/widgets/common_widgets.dart:1470`) issues unbatched per-widget `/translate` requests.
- **Real-device validation pending:** No physical Android device attached (`adb devices` empty); WER, CER, latency p95, echo/barge-in acoustics, Bluetooth route changes, and native-speaker MOS remain unmeasured.
