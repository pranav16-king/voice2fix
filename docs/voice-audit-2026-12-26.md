# Voice2Fix voice implementation audit

Reviewed on 26 December 2026 against the final Dart real-time voice plan. The working tree already included voice changes on top of `6b845ad`. The verified scope is short utterances, device speech and the chat and confirmation contracts. Production duplex remains blocked.

## What works locally

| Area | Result |
| --- | --- |
| Capabilities | The app reads both nested and flat server responses. A file transcription endpoint cannot enable a WebSocket, echo cancellation or an RTC session. Missing capabilities fall back to device speech. |
| Capture | The Android canary uses the existing 16 kHz PCM channel and one in-memory recording at a time. It retains 360 ms of lead-in and suppresses capture during local playback. It rejects oversized clips. The web path uses the existing microphone. |
| Transcription | Authenticated `POST /api/stt/transcribe` accepts multipart `file`, `language` and optional `hint_text`. Audio decoding, duration, concurrency, request rate and deadlines are bounded. The response distinguishes silence, low confidence and a final utterance. |
| Conversation | Explicitly partial speech is rejected. The server uses the existing intake model to classify voice commands against the current open draft when available. The model cannot submit or cancel a ticket. The citizen must use the existing controls for these actions. |
| Review | The client sends the reviewed version and a stable operation ID. The server checks ownership, stores a minimal durable confirmation receipt and reconciles retries against the ticket. A client can check a lost response with `GET /api/voice/operations/{operation_id}`. Older confirmation requests remain compatible. |
| Replies | A visible delta and a spoken sentence are derived from the same filtered stream. Sequence gaps, malformed events, early EOF and provider failures leave a retryable incomplete turn. Playback is bounded. |
| Regression fixes | Mixed-script electrical danger retains the critical urgency guard. Duration and household tests check the current structured fields. The review fixture supplies an explicit affected count. The policy test checks that retrieved evidence reaches the policy agent and preserves sensitive-case isolation. |

## Files to inspect

- Server contracts and speech processing are in `backend/app/api/{chat,voice,stt}.py`, `backend/app/core/{streaming,nlp}.py`, `backend/app/voice/{operations,stt/groq,turn/semantic_intent}.py` and `backend/requirements.txt`.
- The client uses `mobile/lib/features/chat/{chat_provider,live_speech_channel,web_voice_audio_web}.dart`, `voice/audio/utterance_capture.dart` and `voice/core/{voice_capabilities,voice_controller}.dart`.
- Tests are in `backend/tests/voice`, `backend/tests/test_multilingual_voice_acceptance.py`, `backend/tests/test_conversational_memory_officer.py`, `backend/tests/test_intake_and_agents_p0.py` and `mobile/test/voice`.

## Verification boundary

| Check | Evidence |
| --- | --- |
| Backend | 197 distinct pytest cases passed across the broad regression run and focused reruns. The first broad run had 149 passes and three failures. The 74-case rerun covered all three, followed by 27 passing streaming and voice tests including the private-tag regression. Counts overlap. |
| Flutter | 101 tests passed with the Android canary flag, including real Dart upload and cancellation logic fed by synthetic PCM over a simulated method channel. Two additional page-flow tests passed with screenshot output redirected to temporary folders. Those tests produced 37 screenshots and warned about missing offline DM Sans assets. Typography was not verified. The page-flow API mock now advertises device fallback. |
| Static checks | `dart analyze lib test/voice` reported no issues. `git diff --check` passed. |
| Android | `flutter build apk --debug --no-pub --dart-define=VOICE_ANDROID_UTTERANCE=true --dart-define=API_BASE_URL=https://voice2fix-backend-production.up.railway.app` produced a 114,857,727-byte APK. Android SDK `apksigner verify` passed. This is a debug artifact. Gradle reported a future Kotlin plugin compatibility warning. |
| Integrity | APK SHA-256 `b697e9897b3f7d127e74cb7e9ac6bf529915a018bd9707d75489bddec4b66f08` |
| Environment | Some offline runs warned about disabled trace export. The pre-existing optional Python packages have missing `soxr` and `kernels`, and `sentence-transformers 4.1.0` conflicts with `transformers 5.26.0`. These are outside the pinned voice dependencies. No embedding library or model was replaced. |

The [case matrix](voice-validation-2026-12-26.csv) tracks the plan's 100 language and 100 functional cases. There are 15 offline passes, 30 partial checks and 155 blocked cases. Offline passes are limited to the named checks. Each language example made an exact JSON round trip through the chat request schema. No language case has been given a speech-recognition pass on that basis. Database tests used isolated MongoDB substitutes and local vector data. Provider failures and audio used synthetic fixtures. No paid speech call, live ticket submission or production write was performed.

On the hosted Railway service, `GET /api/health` returned `ok` and `GET /api/voice/capabilities` returned HTTP 404. The deployed service needs a separate rollout before the new route is available to phones. No deployment was performed.

## Release gates

1. Deploy a compatible backend to a test environment. Check authenticated transcription and reconciliation using a test account. Validate version conflicts, worker termination, simultaneous requests and notification counts on a multiworker MongoDB deployment.
2. The Android recording path is opt-in with `--dart-define=VOICE_ANDROID_UTTERANCE=true`. Omit the flag to keep the existing device recognizer. Use HTTPS outside loopback. Disable server STT to force fallback. The feature never enables automatic voice submission.
3. Complete the authenticated RTC worker and compatible remote playback route before enabling duplex. Verify physical echo cancellation, double talk, interruption, Bluetooth and focus recovery. Groq file transcription provides final results. Native streaming partials and offline Sherpa models have no verified deployment here.
4. Collect consented, held-out speech for all supported languages and code mixing. Measure word and character error, entity accuracy, P50/P95/P99, resource use, 30-minute soak and cost. Test Android and iOS hardware. No handset was connected and there was no iOS build host.
5. Keep the existing screens, platform implementations, six-agent workflow and vector collections. The legacy device recognizer still has heuristic command and language helpers. Full semantic replacement, cross-worker turn cancellation and acoustic barge-in remain open.
