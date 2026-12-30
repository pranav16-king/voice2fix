# WhatsApp civic dialogue demo

This is an illustrative walkthrough using synthetic case data. It is not a live delivery receipt.

## Scenario — a citizen disputes a reported fix

1. Start with a citizen account containing a case in RESOLVED_PENDING_CITIZEN, for example GRV-20261229-0001.
2. In the WhatsApp conversation, send

   Reopen GRV-20261229-0001 because the water is still off

3. The assistant displays a reopen-for-review preview with the case reference and reason.
4. Send CONFIRM ACTION to request reopening. The existing grievance workflow handles the dispute.
5. Check the same case in the citizen app and officer timeline. A successful result keeps the grievance ID and records the reopened state.
6. To discard the preview instead, send CANCEL ACTION.

## Local verification

From the backend directory in the configured development environment

~~~powershell
python -m pytest tests/test_civic_dialogue.py tests/test_whatsapp_civic_flow.py tests/test_whatsapp_agent.py -q
~~~

The standalone dialogue tests passed locally. The full application integration suite still needs to be run in the project environment.

## WhatsApp entry point

Use the project's configured WhatsApp business number for a live demo. A public chat QR can be generated from that number's WhatsApp chat link. This repository does not establish a live connected number or provide a reusable connection QR. Do not use a device-linking QR as a public demo code.
