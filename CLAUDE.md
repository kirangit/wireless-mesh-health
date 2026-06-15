# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project shape

cnWaveHealth is a cnWave network health-check tool. Operators authenticate with cnMaestro OAuth2 credentials, pick a network, run one or more of 7 health checks, and review flagged links.

- `backend/` — FastAPI + httpx, single always-warm Cloud Run instance. In-memory `session_store` and `run_store`. No database.
- `web/` — React 18 + Vite + TypeScript + Tailwind + TanStack Query + Leaflet. Firebase Hosting.
- `referenceCode/` — AI-agent Python that the checks were ported from. Read-only reference; **gitignored, do not commit or modify**.
- `wireframes/` — HTML mockups + the original master spec (`wireframes/CLAUDE.md`). Read-only reference for UI/UX decisions, thresholds, and the API contract.
- `ARCHITECTURE.html`, `README.md`, `COMMANDS.md` — top-level documentation.

## Commands

See `COMMANDS.md` for the full cheatsheet. Key ones:

### Local dev (two terminals)

```powershell
# Terminal 1 — backend, run from repo root (NOT from backend/)
backend\.venv\Scripts\activate
uvicorn backend.main:app --reload --port 8010

# Terminal 2 — web, from web/
npm run dev
```

Local backend URL is `http://localhost:8010` (port 8000 is blocked on some Windows machines by Hyper-V port exclusions). `web/.env.local` must contain `VITE_API_URL=http://localhost:8010`.

### Type-check / smoke test

```powershell
# Frontend
cd web && npx tsc -b

# Backend import graph
backend\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, '.'); from backend.checks.runner import register_checks, CHECK_MAP; register_checks(); print(sorted(CHECK_MAP.keys()))"
```

No formal test suite in Phase 1. Validation is manual against a live cnMaestro.

### Deploy

```powershell
# Backend (from repo root)
gcloud run deploy cnwavehealth-api --source ./backend --region us-central1 --project cnwavehealth

# Web (from web/)
npm run build ; firebase deploy --only hosting
```

Cloud Run URL: `https://cnwavehealth-api-990273167151.us-central1.run.app`
Firebase Hosting URL: `https://cnwavehealth.web.app`

## Architecture — non-obvious patterns

### cnMaestro base URL uses `redirectUrl`, not `instanceUrl`

The token exchange response includes `redirect_uri`; all subsequent cnMaestro calls must use it as the base URL (required for on-prem deployments). Both `instanceUrl` and `redirectUrl` are stored in `session_store`. The user-provided `instanceUrl` is kept for display and refresh only.

### Rate limiting — critical pattern

Every outbound HTTP call goes through `call_with_retry(fn, bucket=<get|post>_bucket)`. The bucket token is acquired **inside** each retry attempt, so 429/5xx retries don't burst past the limit. Two buckets per run (GET + POST) are created from `buckets_from_device_count(total_devices)` using the tier table in `rate_limit.py`.

Retry exceptions:
- `RateLimitError` on HTTP 429 (respects `Retry-After` header)
- `TransientServerError` on HTTP 5xx (same exponential backoff: 5 / 10 / 20 s)

Non-retryable HTTP errors propagate. Do not add a raw `await bucket.acquire()` outside the retry — the old code did this and caused cascading 429s.

### Node MAC vs wireless MAC

Device-level cnMaestro endpoints (`/cnwave60/devices/{mac}/...`) require the **node MAC** (first octet `00:` or `30:`). Link objects return the **wireless MAC** (first octet `12:`/`22:`/`42:`). Use `wireless_mac_to_node_mac()` in `services/cnmaestro.py` for the conversion (`12`/`22`→`00`, `42`→`30`, others unchanged). MAC values embedded in URL paths must also be URL-encoded via `quote(mac, safe='')`.

### PoP detection — field name varies across cnMaestro versions

cnMaestro 6.0.0 renamed `isPop` → `is_pop`. The helper `_is_pop()` in `multipop_adj.py` and the shared `_node_type()` / `_group_for()` helpers accept both plus a `mode == "POP"` fallback. **Never rely on `isPop` alone** — check both forms.

### Check execution shape

`checks/runner.py::execute_check` runs as a FastAPI `BackgroundTask`. Every check follows the same skeleton:

1. `token, redirect_url = await ensure_fresh_token(session_id)`
2. Fetch first devices page to determine rate-limit tier → `get_bucket, post_bucket = buckets_from_device_count(total_devices)`
3. Paginate further resources using `_paginated(fetch, bucket, run_id)`
4. Iterate items, updating progress with the correct helper (see below)
5. Return the check-specific result dict (shape in `backend/models.py`)

### Serial vs parallel progress updates

- **Serial checks** (sw_version, antenna_misalign, rf_reflection, ystreet_sat, recv_sat): call `update_progress(run_id, items_completed, items_total, item_name, flagged)`. This sets both `currentItem` and appends to `log`.
- **Parallel-worker checks** (signal_fluct, multipop_adj): use `set_current_item(run_id, name)` on worker pickup + `record_item_done(run_id, processed, items_total, name, flagged)` on completion. Do **not** use `update_progress` in parallel workers — it conflates "currently processing" with "last completed" and breaks the UI.

After `asyncio.gather()` returns in parallel checks, call `set_current_item(run_id, None)` to clear the stale marker.

### Parallel workers share the rate-limit bucket

`signal_fluct` uses `WORKER_CONCURRENCY = 4`. `multipop_adj` uses `WORKER_CONCURRENCY = 1` (deliberate — cnMaestro's remote_command POST budget is very tight, more workers cause 429s). All workers share one TokenBucket, so parallelism never violates the rate ceiling; workers just wait on `bucket.acquire()`.

### Map component + color convention

All check result pages use `web/src/components/results/LinkMap.tsx` via a pluggable `popupFor(linkName)` callback. PoP markers are **purple `#9333ea`**, not red — red is reserved for flagged-link polylines. Never change the PoP color back to red.

### Session lifetime

`purge_idle_sessions()` enforces idle TTL (default 30 min via `SESSION_IDLE_TTL_SECONDS`) and max TTL (default 2 h via `SESSION_MAX_TTL_SECONDS`). Every authenticated endpoint must reset the idle timer, either by calling `touch_session(session_id)` directly or by going through `ensure_fresh_token()` (which calls it internally). The `_cleanup_loop` in `main.py` sweeps every 5 min.

On the frontend, any 401 response from the backend dispatches a `cnwh:session-expired` event; `AppProvider` listens and resets React state → route guards send the user to Auth.

### StrictMode dedup

React 18 StrictMode double-invokes effects in dev. `services/api.ts::createRun` dedupes concurrent calls by `(sessionId, networkId, checkId)` key — otherwise every check fires twice on the backend during dev. Do **not** remove this dedup.

### Check result shape guards

`ResultsPage.tsx` routes to the right component by `checkId` **and** validates the result shape (`isSwVersionShape`, `isAntennaShape`, etc.) before rendering. When adding a new check, add both the routing branch and a shape guard.

## Preserved as-is (do not touch without validation data)

- Thresholds and recommendation strings in check files are from the validated reference agent. Changing them without cnMaestro validation is out of scope.
- `wireframes/CLAUDE.md` is the original master spec; treat as read-only reference material.
- `referenceCode/` is gitignored; keep it local for comparison, do not commit or edit.
- `RATE_LIMIT_TABLE` in `rate_limit.py` comes from cnMaestro-documented tiers; do not guess.

## Editor / reload notes

- Uvicorn `--reload` catches code changes but NOT `.env` changes — restart after editing `backend/.env`.
- Vite HMR catches most frontend changes; `.env.local` / `.env.production` require a restart of `npm run dev`.
- Uvicorn must run from the **repo root**, not from `backend/`. The import path is `backend.main:app`.
- On Windows PowerShell, when writing secrets to files use `Set-Content -NoNewline` — a trailing CRLF in Secret Manager values breaks the LP URL.
