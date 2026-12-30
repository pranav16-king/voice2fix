# WhatsApp civic dialogue

The WhatsApp handler retains its existing voice, image, location and draft flows. It also recognizes explicit citizen requests for case status, filtered personal history, department lookup, resolution confirmation, disputes, feedback, escalation review, language preference and optional WhatsApp updates.

## Examples

- What is the status of GRV-20261229-0001?
- Show my overdue complaints.
- Show my open complaints older than 15 days.
- Find a department for water.
- Reopen GRV-20261229-0001 because the drain is still blocked.
- Rate GRV-20261229-0001 4.
- Change language to Marathi.
- Stop notifications.

Changes show a preview. Reply CONFIRM ACTION to apply it or CANCEL ACTION to discard it. Resolution confirmation and disputes use the existing grievance workflow. Feedback is recorded as a timeline event and does not reopen a case. An escalation request is a request for review, not a guarantee that escalation has occurred.

## Limits

Public nearby-issue summaries are unavailable in this channel. Department and administrator WhatsApp operations are not connected by this change. Feedback trend dashboards and comprehensive multilingual free-form intent coverage remain separate work. Existing mobile and web flows are unchanged.

## Verification

Run the following from the backend directory in the configured development environment.

~~~powershell
python -m pytest tests/test_civic_dialogue.py tests/test_whatsapp_civic_flow.py tests/test_whatsapp_agent.py -q
~~~

The standalone dialogue tests cover intent parsing, date filters, previews and cancellation. The integration scenarios require the project's test dependencies and fixtures.
