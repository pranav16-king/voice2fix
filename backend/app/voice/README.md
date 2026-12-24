# Voice2Fix speech services

With `SARVAM_API_KEY` set on the server, the Android WebSocket, mono WAV transcription and speech playback use Saaras V4 and Bulbul V4 Flash. See the [mobile release guide](RELEASE.md) for configuration, privacy and testing.

## WebRTC and alternative providers

The separate WebRTC path uses Pipecat with Gemini Live and SmallWebRTC. Without a Sarvam key the existing Gemini or Whisper recognition pipeline uses local Silero VAD at 16 kHz mono.

## Configuration

Set in `backend/.env` (never commit real secrets):

- `GEMINI_API_KEY` — required for Gemini Live, Gemini TTS, and primary Gemini STT.
- `GROQ_API_KEY` (optional) — enables automatic Whisper (`whisper-large-v3-turbo`) fallback on `POST /api/voice/transcribe`.
- `WEBRTC_ICE_SERVERS` (optional) — comma-separated STUN/TURN URLs (defaults to `stun:stun.l.google.com:19302`).

Model defaults (configurable via `backend/app/core/config.py` / env):

- Live S2S (`bidiGenerateContent`): `gemini-3.1-flash-live-preview` (fallback `gemini-3.8-live`)
- TTS (`generate_content` AUDIO modality): `gemini-3.8-flash-lite-tts` (fallback `gemini-3.1-flash-tts-preview`)
- STT / LLM: `gemini-3.5-flash-lite`
- Voice: `Aoede` (fallback `Kore`)

## Endpoints

- `GET /api/voice/status` — non-secret readiness metadata (models, voices, Silero VAD, WebRTC status, ICE servers).
- `POST /api/voice/transcribe` — authenticated verbatim multilingual STT (`mr-IN`, `hi-IN`, `en-IN`) preserving Devanagari, injecting Nanded/Category Master keyterms, with optional Groq Whisper fallback.
- `POST /api/voice/speak` — authenticated Gemini TTS returning 16 kHz mono WAV (`X-Voice-Provider: gemini`, `X-Voice-Framework: pipecat`).
- `POST /api/voice/webrtc/offer` & `PATCH /api/voice/webrtc/offer` — authenticated SmallWebRTC signaling + ICE trickle into a Pipecat `Pipeline` (`SmallWebRTCTransport` + `SileroVADAnalyzer` + `GeminiLiveLLMService`). Bounded at `MAX_WEBRTC_PEERS = 16` and SDP <= 64 KB.
- `WS /api/voice/live` — wire-compatible duplex WebSocket using server-side Silero VAD + Gemini Live bidi transcription and Gemini TTS (`stream_tts_pcm`) for spoken replies.

## Safety Guarantees

- Voice tools (`lookup_my_tickets`, `get_civic_categories`, `prepare_grievance_draft`) are strictly **read-only or draft-preparing only**.
- No voice tool or LLM path may submit, confirm, assign, or close a final grievance ticket without explicit citizen confirmation on screen.
- Raw audio, transcripts, and API keys are never logged.
