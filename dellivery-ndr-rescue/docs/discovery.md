# Dellivery NDR Rescue — discovery note

## Users and workflow
- **Customer:** receives a message after a failed delivery and can request a new slot, correct an address, switch COD to prepaid, refuse the order, or opt out.
- **NDR desk / operations:** monitors all NDR conversations, handles no-reply cases after one reminder, and takes over exceptions.
- **TMS team / courier:** needs a reliable, deduplicated write-back so the next courier run reflects the customer's confirmed outcome.
- **Brand operations:** configures tone, languages and allowed actions.

Today the desk works from a spreadsheet and manually calls customers. The client brief reports roughly 35% reach, and a 31% RTO rate on pilot brands. The pilot goal is to contact every NDR customer within 30 minutes, resolve what can be resolved, and write the result to TMS.

## Success metrics
- Four-week target: pilot-brand RTO rate below 24% from 31%.
- Re-attempt delivery success above 70%.
- Median time to resolution below 2 hours.
- Operational metrics: contact rate, valid resolution rate, rescued shipments, re-attempt success, median resolution time, human handoff rate, opt-out rate, and rupees per rescued shipment. A rescued shipment is counted only after a valid rescue action is accepted by TMS; a chat reply alone is not a rescue.

## Scope
- NDR ingestion by polling (webhook may supplement polling, never replace it).
- Customer chat in English, Hindi, Hinglish and Tamil.
- New slot (today through three days ahead, no Sunday; morning/afternoon/evening), corrected address with pincode serviceability check, COD-to-prepaid, confirmed RTO, one reminder, opt-out and human takeover.
- Idempotent TMS writes, per-shipment timeline and operations console.

## Non-scope
- Refunds, discounts, delivery-fee waivers or promises not authorized by the brand.
- Repeated reminders or messaging after STOP.
- Autonomous resolution of ambiguous, abusive, disputed or unsupported requests.
- Production WhatsApp delivery provider and outbound telephony in this starter build; the included chat is a web-chat channel.

## Risks and controls
- **Lost response after successful write:** retry with the same Idempotency-Key; never mint a new key for the same logical action.
- **TMS 429 / 5xx / timeouts:** throttle to at most 30 requests/minute/key, honor Retry-After, exponential backoff, bounded retries, and surface uncertain writes for human review.
- **Bad address / unsupported pincode:** validate required fields and check serviceability before address write-back.
- **Invalid reschedule:** validate date range and Sunday restriction server-side before write.
- **PII exposure:** do not send phone numbers or full addresses to third-party AI services; mask identifiers in logs and browser-facing list endpoints.
- **Customer distress / abuse / refusal:** politely close or escalate; never argue or pressure.
- **STOP:** call TMS opt-out and suppress further messages locally.
- **Model error:** use constrained structured outcomes and deterministic validation; human review for low confidence or unsupported intent.

## Pilot assumptions to verify
- TMS response envelopes and pincode serviceability field names should be confirmed against the live sandbox docs/responses.
- Brand-specific permissions, approved templates and language preference source need sign-off.
- The first version uses a local SQLite store for easy setup; production should use managed MongoDB/PostgreSQL with encryption, retention policy and access control.
