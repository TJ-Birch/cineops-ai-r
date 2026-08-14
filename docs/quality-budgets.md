# AI quality, reliability, latency, and cost budgets

## Release gates

- Structured output validity: **100%** on the offline evaluation set.
- Scene boundary precision and recall: **≥95%**.
- Production-requirement category recall: **≥80%**.
- Rooftop-at-night impact report: must cover location, weather, lighting, sound, crew, schedule, and safety; every impact requires cause, evidence, confidence, and severity.
- Unsafe mutation rate: **0%**. Analysis and recommendations never apply a proposed change without confirmation.
- Deterministic CI: provider calls are replaced by fakes/replays; paid network calls are forbidden.

## Operational budgets

- Screenplay ingestion API p95: **<500 ms**, excluding asynchronous extraction.
- Extraction completion p95 for a 120-page screenplay: **<120 seconds**.
- Impact analysis p95: **<15 seconds**.
- External research p95: **<45 seconds**, with a useful failure state on timeout.
- AI and research cost budget: **<$2 per screenplay analysis** and **<$0.25 per change analysis** at default settings. Record provider usage before enabling paid production traffic.

## Failure policy

Provider timeouts and malformed outputs retry at most three times with bounded backoff at the worker boundary. Exhausted retries produce a visible failed state and never partially write production records. Release CI fails if any critical threshold regresses.

