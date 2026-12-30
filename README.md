# n8n-lead-booking-pipeline

Deterministic n8n v1 workflow for missed-call and web-form lead intake, structured JSON qualification, Cal.com slot lookup, Twilio SMS booking follow-up, CRM logging, and a local Python schema/routing validator.

## Problem

Service businesses lose warm inbound leads when missed calls and web-form submissions wait hours for a manual reply. At the same time, plugging an LLM straight into an automation flow without validation creates fragile pipelines: malformed JSON breaks downstream nodes, duplicate webhooks send repeat texts, and credential leaks happen easily when exporting n8n templates.

## Architecture

1. **Webhook Intake (`Inbound Lead Webhook`):** Accepts POST payloads from telephony missed-call hooks or website forms and returns a final JSON acknowledgement through `Respond Webhook OK`.
2. **Normalization & Idempotency Key (`Normalize and Key Lead`):** Strips formatting from phone numbers, lowercases emails, rejects payloads missing both contact channels, and builds a deterministic hourly `idempotencyKey`.
3. **Structured Qualification (`AI Lead Qualification` + `Parse Qualification JSON`):** Requests strict JSON scoring (`qualified`, `score`, `urgency`, `sms_reply`) with a deterministic safe fallback if the upstream response is malformed.
4. **Branching & Follow-Up (`Is Lead Qualified`):**
   - **True branch (`score >= 60`):** Fetches open Cal.com slots, sends a concise SMS with the booking link via Twilio, and logs the lead as qualified in the CRM.
   - **False branch (`score < 60`):** Logs low-intent or spam submissions without wasting SMS or calendar lookups.
5. **Local Python Validator (`validator.py`):** Verifies the workflow JSON graph, checks that both IF branches terminate cleanly, scans for accidental hardcoded secrets, and mirrors the JavaScript normalization/routing rules locally.

All external credentials (`openAiApi`, `CAL_EVENT_TYPE_ID`, `TWILIO_SID`, `TWILIO_FROM_NUMBER`, `CRM_WEBHOOK_URL`) are kept strictly outside the repository via n8n credential placeholders and environment variables.

## Verification

Run the local validator and automated test suite using Python 3.11+ standard library only:

```bash
python -B -X utf8 -W error -m py_compile validator.py tests/testpipeline.py
python -B -X utf8 -W error tests/testpipeline.py
```

Or with `pytest`:

```bash
pytest
```

Verified checks cover:
- 10-node n8n v1 workflow DAG integrity and complete IF true/false branching
- Secret-pattern scan on `workflow.json`
- Phone/email normalization and hourly idempotency key formatting across 3 synthetic payloads (US HVAC missed call, UK plumbing web form, SEO spam form)
- Safe fallback on malformed qualification JSON and strict error on missing contact fields

## Quickstart

1. Run local checks:

```bash
python -B -X utf8 -W error validator.py
python -B -X utf8 -W error tests/testpipeline.py
```

2. Import `workflow.json` into your n8n instance.
3. Attach your `openAiApi`, Cal.com (`httpHeaderAuth`), and Twilio (`httpBasicAuth`) credentials in the n8n UI and set `CAL_EVENT_TYPE_ID`, `TWILIO_SID`, `TWILIO_FROM_NUMBER`, `BOOKING_LINK`, and `CRM_WEBHOOK_URL` in your n8n environment.
4. Send a test POST request using an entry from `samples/lead-payloads.json`.

## License

MIT License - see [LICENSE](LICENSE).
