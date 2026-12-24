# Voice2Fix Android voice release

## Configuration

Set `SARVAM_API_KEY` only in the backend service's secret store. Restart the service with the new backend code. Check `/api/voice/status` for `stt_active_provider=sarvam` and `tts_model=bulbul:v4-flash`. Configuration is visible without a paid operation. This endpoint cannot verify the credit balance or prove live connectivity. Check billing in the Sarvam console, then use a signed-in test citizen for a short, budgeted call.

The Android client uses the authenticated `/api/voice/live` WebSocket. Saaras V4 receives 16 kHz mono PCM in 100 ms batches. Each connection negotiates 16 or 24 kHz playback. Marathi defaults to Ishita. Hindi and English default to Simran. When the requested persona is unavailable the other persona is tried for a speaker or empty response error. The phone uses its installed voices during a cloud outage. The separate WebRTC pipeline still needs Gemini credentials.

An ambiguous close code 1003 raises a warning. Check billing, permissions and rate limits before changing keys. Transport failures get one short reconnect, then Android speech. The client waits 12 seconds before trying cloud speech on another turn after transient failures. Explicit quota, model or credential failures have a longer cooldown.

Place hints come from public names in `places.json`, the Nanded locality glossary and the civic master. The 16 centres were copied from `frontend/src/pages/cmd/nandedTalukas.json`. Extend the file with reviewed public ward and landmark centres in the same format. When the same signed-in citizen has a current, non-sensitive draft with a GPS fix, the service sorts names by distance. Coordinates and draft descriptions are excluded from the vocabulary request. Ranking cannot determine the citizen's actual address.

## Privacy and measurement

Default retention of raw voice recordings in this feature is zero. Streaming frames and temporary WAV buffers are discarded at the end of processing. Chat and draft text remain subject to the application's record policy. Do not log provider frames, credentials, transcripts, identity data or exact coordinates. The service still sends speech to a processor. Confirm vendor retention settings and the notice, access, withdrawal and deletion process with the operator before public rollout. No consented recording collection is enabled.

For an optional human evaluation, obtain specific, informed, revocable consent in the participant's language before recording. Provide a separate opt-out and withdrawal contact. Use only pseudonymous evaluation IDs. Keep encrypted files and the consent register separate from the repository, restrict access and delete on withdrawal or by the approved deadline. A proposed maximum is 30 days, subject to the operator's privacy review. Preserve only aggregate results after deletion. Review the [official DPDP material](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf?v=20260611065933#page=24) with the operator.

Use the same 200 or more consented samples across Marathi, Hindi, English and mixed speech for both versions. Include low-cost phones, soft speech, pauses, traffic and loudspeaker echo. Label the text, place, ward, category and numbers independently. Compare another recognizer only with authorization covering the processor and its cost.

Run `python scripts/voice_accuracy.py PATH_TO_PRIVATE_JSONL` from the backend directory. Each JSON line requires an anonymous unique `id`, `consent` set to true, `language` in `mr/hi/en/mixed`, and three objects named `reference`, `before` and `after`. Each object has `text` plus applicable `place`, `ward`, `category` and `numbers` string labels. Use a space-separated string for ordered numbers. Exclude fields that genuinely do not apply from the reference. The script emits aggregate scores only. It rejects missing consent and duplicate IDs. Target WER is below 8% in Hindi and English and below 12% in Marathi. Place and category accuracy must each exceed 90%. Check per-language coverage and the ward and number scores separately.

## Mobile release checks

Use the private directory selected by `VOICE2FIX_SIGNING_DIR` or the Android user's `.android/voice2fix-signing` directory. It contains `voice2fix-upload.p12` and `upload.properties`. Keep the keystore and recovery credentials in separate, protected off-device storage. Keep versioned Dart symbols and the Android R8 mapping file for each artifact in restricted storage. A debug-signed build must be removed before installing a differently signed build under the same application ID. Sync any local-only work first.

The build supports `--dart-define=SENTRY_DSN=...`. Leave it unset until a reporting project and privacy settings have been approved. Flutter and platform errors use error type and stack. Voice telemetry contains event names, provider, language, interrupt mode, error category, draft edit events and timing. Time from final transcript to playback excludes endpoint detection and device audio latency. Measure actual speech end to first audible reply separately on devices against the 1.5 second goal.

Before rollout, test Android before and after API 34, three explicit languages and Auto, incoming calls, Bluetooth changes, speaker interruption on and off, all three pause settings, revoked mic permission, sign-out and account switch, airplane mode, and reconnect. Check that a flagged emergency prompts a call to [112](https://www.incredibleindia.gov.in/en/emergency) before submission. A citizen must still explicitly confirm the draft. Check that an uncertain command cannot submit a draft. Confirm delivery of notifications only to the authenticated citizen.
