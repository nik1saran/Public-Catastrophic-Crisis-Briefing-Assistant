# Live Ingestion Readiness Notes

## Current Implementation
- The live pull defines its three sources (USGS, NOAA, FEMA), their endpoints and tiers in `LIVE_SOURCES` in `src/crisis/live_evidence.py`. It fetches each source once, with a 20-second timeout, and does not retry.
- An HTTP connector with retry and exponential backoff exists in `src/crisis/connectors.py`, driven by the wider source list in `src/crisis/source_catalog.py` (which also lists GDACS and ReliefWeb). The live pull does not use either file yet.
- Source fetch errors are captured per source (for source-health monitoring).
- One-command live evidence runner: `tests/run_live_evidence.py`

## Secrets and Configuration
- Current listed sources are public endpoints and do not require credentials.
- If authenticated APIs are added, use environment variables and never hardcode secrets.
- Recommended secret keys:
  - `CRISIS_API_KEY_<SOURCE>`
  - `CRISIS_TIMEOUT_SECONDS`
  - `CRISIS_MAX_RETRIES`

## Reliability Controls
- Retry and backoff exist in the connector module but are not wired into the live pull yet (a failed source is recorded in the fetch log and the other sources still load).
- Status ceilings by source tier: Tier C can never be `confirmed`. Automatic fallback to other tiers when Tier A is unavailable is not implemented.
- Run-manifest for deterministic replay evidence.
- Dead-letter file for malformed records.
- Live fetch telemetry log with latency and status:
  - `logs/live-fetch-log.jsonl`

## Next Production Steps
1. Use the connector's retry and backoff in the live pull, and add provider-specific adapters with pagination/checkpoint support.
2. Add source uptime and latency metrics.
3. Add connector-level unit tests with mocked HTTP failures.
4. Add per-source rate-limit policy table.
