# Architecture

The app handles failed deliveries (NDRs). It is one FastAPI service that serves the web UI and the API. All code is in `dellivery-ndr-rescue/`.

```mermaid
flowchart LR
    B[Browser: ops console and customer chat] --> API[FastAPI: app/main.py]
    API --> AG[Rule-based agent: app/agent.py]
    API --> DB[(SQLite: app/store.py)]
    AG --> DB
    AG -->|live mode| TMS[TMS REST API: app/tms.py]
    API --> LOCAL[data/ndr_events.jsonl]
```

## Components

| File | Role |
| --- | --- |
| `app/main.py` | HTTP routes, reminder scheduler, pending-write reconciliation |
| `app/agent.py` | Language detection, intent parsing, confirmation steps, replies |
| `app/store.py` | Conversations, messages, timeline, writes and safety events |
| `app/tms.py` | TMS client and local NDR loader |
| `app/config.py` | Settings read from environment variables |
| `static/` | Web UI |

The agent uses keyword and pattern rules. It calls no external language model. It replies in English, Hindi, Hinglish and Tamil.

## A conversation

1. The chat starts for an AWB (shipment number), and the agent sends a greeting based on the failure reason.
2. The customer replies, and the agent detects the language and the requested action.
3. For a new slot, address change, prepaid switch or return, the agent asks the customer to confirm.
4. On confirmation, live mode writes to the TMS with an idempotency key. Demo mode records the write locally.
5. If a write fails, it is queued, retried every 60 seconds and marked for human review.

STOP messages opt the customer out. Abusive messages close the chat.

## Modes and settings

| Variable | Default | Effect |
| --- | --- | --- |
| `USE_LOCAL_DATA` | `true` | Use the included data instead of the TMS |
| `TMS_API_KEY` | empty | Required for live mode |
| `TMS_BASE_URL` | hosted sandbox | TMS address |
| `ENABLE_EVAL_HOOKS` | `true` | Expose the evaluation endpoints |
| `DATABASE_PATH` | `./dellivery.db` | SQLite file |

## Deployment

Railway builds with Railpack from the `dellivery-ndr-rescue` root directory and starts:

```
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

## Limitations

- No authentication on the UI or API.
- SQLite is on the container's disk, so data is lost on redeploy.
- The chat is a web simulator, not connected to WhatsApp or SMS.
- Live TMS response formats have not been verified as part of this deployment.
