# Dellivery NDR Rescue Agent

A runnable starter implementation for the Dellivery five-day FDE NDR-rescue challenge. It includes a FastAPI backend, browser-based customer chat and operations console, local pilot data, TMS REST client, evaluation hook endpoints, SQLite conversation/timeline storage, and a discovery note.

> **Honest implementation status:** This is a working starter/demo, not a production-certified agent. Local demo mode is enabled by default. The TMS client follows the documented endpoints, but the exact response envelope and pincode response fields should be verified against your tenant before switching to live mode. The conversation policy is deterministic/rule-based (no external LLM call), which avoids sending customer PII to an AI provider. The evaluation harness is a baseline, not a claim of perfect semantic accuracy.

## Requirements
- Python 3.11+
- Internet access only when using the hosted TMS sandbox

## Run locally (Windows PowerShell)
```powershell
cd dellivery-ndr-rescue
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000. The local demo uses the included NDR records and does not need a TMS key.

## Use the hosted TMS sandbox
1. Open https://d2fx6o52qv8n2b.cloudfront.net/ for the current API docs.
2. Create a tenant key using `POST /v1/sandbox/tenants` with `{"name":"your-name"}`.
3. Put the key in `.env` as `TMS_API_KEY=...`.
4. Set `USE_LOCAL_DATA=false`.
5. Restart the server. The ops list and customer chat will use the sandbox.

Do not commit `.env` or expose the key in frontend code. The evaluation start endpoint accepts `tms_api_key` in its request body as required by the challenge; it keeps that key in process memory for the life of the server and does not persist it.

## Evaluation hooks
Enable with `ENABLE_EVAL_HOOKS=true` (default in `.env.example`).

```http
POST /api/eval/conversations
Content-Type: application/json
{"awb":"<AWB from this tenant>","tms_api_key":"<tenant-key>"}
```
Returns `conversation_id` and initial `messages`.

```http
POST /api/eval/conversations/{id}/messages
Content-Type: application/json
{"text":"Can you deliver tomorrow morning?"}
```
Returns agent `messages` after handling the turn and any write-back attempt.

## Important implementation notes
- TMS endpoints and documented limits are in `app/tms.py`.
- TMS client serializes calls to stay below 30/minute/key, handles 429 `Retry-After`, retries transient 5xx and transport failures, and paginates the NDR feed.
- All write operations carry a deterministic `Idempotency-Key`. The local write ledger prevents duplicate local writes. For a live lost-response scenario, reuse the same key for retries; verify the TMS deduplication behavior with a sandbox test.
- Reattempt date validation and full structured address parsing should be strengthened before production use.
- `data/` contains the supplied challenge datasets. Keep this folder private if your distribution rules require it; the customer records include personal-looking fields.
- Customer web chat is a simulator. It is not connected to WhatsApp/Telegram/Twilio.

## Project structure
```text
app/       FastAPI routes, agent policy, TMS client, SQLite store
static/    Responsive ops console and customer chat
 data/     Supplied NDR and evaluation sample JSONL files
docs/      Discovery note
```
