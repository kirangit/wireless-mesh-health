# cnWaveHealth — Claude Code Master Spec
## Architecture: React (Firebase Hosting) + Python FastAPI (Cloud Run)

---

## App Overview
cnWaveHealth is a cnWave network health check tool for operators.
Frontend: React SPA hosted on Firebase Hosting (Spark plan — free).
Backend: Python FastAPI hosted on Google Cloud Run (free tier).

Browser holds only a sessionId. All secrets, logic, and external
API calls live entirely on the backend. The browser never sees
cnMaestro credentials, Link Planner keys, or raw API responses.

---

## Tech Stack

### Frontend (src/)
- React 18 + Vite + TypeScript
- Firebase Hosting (Spark plan — free)
- React Context for session state (sessionId + UI state only)
- React Query (@tanstack/react-query) for API calls to backend
- Tailwind CSS for styling
- Leaflet.js for maps (OpenStreetMap tiles, no API key)
- Axios for HTTP calls to backend

### Backend (backend/)
- Python 3.11+
- FastAPI
- httpx for async HTTP calls to cnMaestro + Link Planner
- Pydantic for request/response models
- uvicorn as ASGI server
- Google Cloud Run for hosting
- In-memory stores for sessions and runs (Phase 1)

NO Firestore, NO Firebase Functions, NO localStorage, NO browser secrets.

---

## Security Model
```
Browser stores:     sessionId only (UUID string)
Backend stores:     { sessionId → { token, instanceUrl,
                                    clientId, clientSecret, expiresAt } }
                    { runId → { status, log, results, ... } }

cnMaestro credentials: never leave the backend
Link Planner key:      environment variable on Cloud Run, never sent to browser
All API calls:         backend → cnMaestro / Link Planner (server-to-server)
Token refresh:         handled silently by backend, browser never knows
```

---

## Design System
- Accent color: #1a7de8 (blue — Cambium branding Phase 2)
- All screens share: topbar + 4-step stepper + action bar shell
- Stepper steps: Auth → Network → Checks → Results
- Step states: idle (gray) | active (blue) | done (green tick)
- Network name shown as pill in topbar from Step 2 onwards
- Reference HTML wireframes in /wireframes/ for exact layout

Key colors:
  accent:         #1a7de8
  background:     #ffffff
  surface:        #fafaf9
  border:         #e5e5e4
  text-primary:   #1a1a1a
  text-secondary: #57534e
  text-muted:     #78716c
  text-hint:      #a8a29e
  green-tick:     #16a34a
  red-expander:   #dc2626

---

## Session State (React Context — frontend only)
```typescript
interface AppSession {
  sessionId: string        // only secret-adjacent value in browser
  instanceUrl: string      // echoed from backend for display only
  networkId: string        // selected network ID
  networkName: string      // selected network display name
  selectedChecks: string[] // check IDs queued to run
  runIds: Record<string, string>   // checkId → runId
  results: Record<string, any>     // checkId → result data
}
```
State in memory only. Page refresh = start from Auth. Intentional.

---

## Backend API Contract

Base URL (local dev):   http://localhost:8000
Base URL (production):  https://cnwavehealth-xxx.run.app
Stored in frontend as:  VITE_API_URL environment variable

All requests use JSON body or query params as specified.
All responses are JSON.

---

### SESSION

#### POST /api/session
Create a session. Backend exchanges credentials for cnMaestro token.

Request body:
```json
{
  "instanceUrl": "https://cloud.cambiumnetworks.com",
  "clientId": "xxx",
  "clientSecret": "xxx"
}
```

Success response (200):
```json
{
  "sessionId": "uuid-v4-string",
  "instanceUrl": "https://cloud.cambiumnetworks.com",
  "expiresAt": "2024-01-15T15:00:00Z"
}
```

Error responses:
- 401: Invalid credentials
- 503: Cannot reach cnMaestro instance
- 422: Missing or invalid fields

Backend behavior:
- Normalize instanceUrl: strip trailing slash, prepend https:// if missing
- Call cnMaestro OAuth2: POST {instanceUrl}/api/v2/access/token
- Store in session_store: { sessionId → { token, instanceUrl, clientId, clientSecret, expiresAt } }
- Return only sessionId + instanceUrl + expiresAt — never return the token

---

#### GET /api/session/me
Validate session is still active.

Query params: sessionId

Success response (200):
```json
{
  "sessionId": "...",
  "instanceUrl": "...",
  "expiresAt": "..."
}
```

Error: 401 if sessionId not found or expired

---

#### DELETE /api/session/{sessionId}
Logout — remove session from store.

Success response (200): `{ "ok": true }`

---

### NETWORKS

#### GET /api/networks
List all networks for the session.

Query params: sessionId

Success response (200):
```json
{
  "networks": [
    { "id": "net-123", "name": "Bangalore-Central" },
    { "id": "net-456", "name": "Mumbai-West" }
  ]
}
```

Backend behavior:
- Look up session by sessionId
- Call ensureFreshToken() before API call
- GET {instanceUrl}/api/v2/networks with Bearer token
- Map to { id, name } only — no other fields

---

### CHECKS

#### GET /api/checks
Return static check definitions. No params needed.

Success response (200):
```json
{
  "checks": [
    { "id": "sw_version",       "name": "Software version",      "est": 30, "lp": false },
    { "id": "antenna_misalign", "name": "Antenna misalignment",  "est": 60, "lp": true  },
    { "id": "rf_reflection",    "name": "RF reflection risk",     "est": 45, "lp": true  },
    { "id": "ystreet_sat",      "name": "Y-Street saturation",   "est": 40, "lp": false },
    { "id": "signal_fluct",     "name": "Signal fluctuations",   "est": 50, "lp": false },
    { "id": "recv_sat",         "name": "Receiver saturation",   "est": 25, "lp": false },
    { "id": "multipop_adj",     "name": "Multi-PoP adjacency",   "est": 35, "lp": false }
  ]
}
```

---

### RUNS

One run = one health check on one network.
Browser runs checks sequentially by starting one run at a time.

#### POST /api/runs
Start a health check run. Returns immediately with runId.
Backend executes the check as a background task.

Request body:
```json
{
  "sessionId": "...",
  "networkId": "net-123",
  "networkName": "Bangalore-Central",
  "checkId": "sw_version"
}
```

Success response (200):
```json
{
  "runId": "uuid-v4-string"
}
```

Backend behavior:
- Validate sessionId exists
- Create run entry in run_store
- Start background task: execute_check(runId, sessionId, networkId, checkId)
- Return runId immediately — do not wait for check to complete

---

#### GET /api/runs/{runId}/status
Poll for check progress. Browser calls this every 2 seconds.

Query params: sessionId

Success response (200):
```json
{
  "runId": "...",
  "checkId": "sw_version",
  "networkName": "Bangalore-Central",
  "status": "running",
  "itemsCompleted": 7,
  "itemsTotal": 18,
  "currentItem": "DN-BLR-012",
  "elapsedSeconds": 21,
  "flaggedCount": 2,
  "log": [
    { "name": "DN-BLR-022", "flagged": false },
    { "name": "DN-BLR-019", "flagged": true  }
  ]
}
```

Status values: "running" | "completed" | "cancelled" | "failed"

When status = "completed" or "failed": browser stops polling.
When status = "completed": browser calls GET /api/runs/{runId}/results.

Log: last 50 items maximum, newest first.

---

#### GET /api/runs/{runId}/results
Fetch full results after run is completed.

Query params: sessionId

Success response (200):
```json
{
  "runId": "...",
  "checkId": "sw_version",
  "networkId": "...",
  "networkName": "...",
  "completedAt": "2024-01-15T14:32:00Z",
  "result": {
    ... check-specific result object (see Result Schemas below)
  }
}
```

Error: 404 if run not found, 400 if run not yet completed

---

#### POST /api/runs/{runId}/cancel
Cancel a running check.

Request body: `{ "sessionId": "..." }`

Success response (200): `{ "ok": true }`

Backend behavior:
- Set cancelled flag in run_store
- Background task checks flag before each item and stops cleanly

---

## Result Schemas

### sw_version result
```python
class SwVersionResult(BaseModel):
    controllerVersion: str
    totalNodes: int
    groups: List[NodeGroup]

class NodeGroup(BaseModel):
    type: Literal["POP", "DN", "CN"]
    total: int
    mismatched: int
    nodes: List[MismatchedNode]   # only mismatched nodes listed

class MismatchedNode(BaseModel):
    name: str
    version: str
```

### antenna_misalign result
```python
class AntennaResult(BaseModel):
    totalLinks: int
    flaggedLinks: List[FlaggedLink]
    allNodes: List[NodeMapMarker]   # for map display
    allLinks: List[LinkMapLine]     # for map display

class FlaggedLink(BaseModel):
    name: str
    reasons: List[Reason]
    recommendation: str
    meta: LinkMeta
    directions: List[Direction]

class Reason(BaseModel):
    metric: Literal["LFM Gap", "RSSI Gap"]
    value: str
    threshold: str

class LinkMeta(BaseModel):
    distance: str
    modelA: str
    modelB: str

class Direction(BaseModel):
    label: str
    stats: List[StatRow]

class StatRow(BaseModel):
    metric: Literal["RSSI", "LFM", "EIRP"]
    live: str
    predicted: str
    gap: Optional[str]     # None if not breached
    breached: bool

class NodeMapMarker(BaseModel):
    name: str
    type: Literal["POP", "DN", "CN"]
    model: str
    lat: float
    lng: float

class LinkMapLine(BaseModel):
    name: str
    nodeA: str
    nodeB: str
    flagged: bool
```

---

## Thresholds — DO NOT CHANGE
Validated against production cnWave data.
```
Antenna misalignment:
  fade_margin_gap: 6.0 dB
  rssi_gap:        4.0 dB
```

## Recommendations — DO NOT CHANGE
Exact strings from validated agent code.
```
fade_margin_gap: "Check for antenna misalignment or non-line-of-sight obstructions."
rssi_gap:        "Check for antenna misalignment or localized interference sources."
```

---

## Backend Folder Structure
```
backend/
  main.py                  ← FastAPI app, CORS, router registration
  models.py                ← all Pydantic request/response models
  store.py                 ← in-memory session_store and run_store
  token_refresh.py         ← ensureFreshToken() helper

  routers/
    session.py             ← POST /api/session, GET /me, DELETE
    networks.py            ← GET /api/networks
    checks.py              ← GET /api/checks
    runs.py                ← POST, GET status, GET results, POST cancel

  services/
    cnmaestro.py           ← all cnMaestro HTTP calls (clean, fresh code)
    linkplanner.py         ← all Link Planner HTTP calls (clean, fresh code)

  checks/
    sw_version.py          ← software version check logic
    antenna_misalign.py    ← antenna misalignment check logic
    rf_reflection.py       ← RF reflection check logic
    ystreet_sat.py         ← Y-Street saturation check logic
    signal_fluct.py        ← signal fluctuations check logic
    recv_sat.py            ← receiver saturation check logic
    multipop_adj.py        ← multi-PoP adjacency check logic
    runner.py              ← routes checkId to correct check function

  requirements.txt
  Dockerfile
  .env.example             ← LINKPLANNER_API_KEY=your_key_here
```

---

## Backend Key Patterns

### In-memory stores (store.py)
```python
from typing import Dict, Any
import asyncio

session_store: Dict[str, Any] = {}
# { sessionId: { token, instanceUrl, clientId, clientSecret, expiresAt } }

run_store: Dict[str, Any] = {}
# { runId: { status, checkId, networkId, networkName, sessionId,
#            itemsCompleted, itemsTotal, currentItem, elapsedSeconds,
#            flaggedCount, log, result, cancelled, startedAt } }
```

### Token refresh (token_refresh.py)
```python
REFRESH_THRESHOLD = 5 * 60  # 5 minutes in seconds

async def ensureFreshToken(sessionId: str) -> str:
    session = session_store[sessionId]
    if session["expiresAt"] - time.time() < REFRESH_THRESHOLD:
        # Refresh silently
        new_token, new_expiry = await exchange_token(
            session["instanceUrl"],
            session["clientId"],
            session["clientSecret"]
        )
        session["token"] = new_token
        session["expiresAt"] = new_expiry
    return session["token"]
```

### Check runner pattern (checks/runner.py)
```python
async def execute_check(runId: str, sessionId: str, networkId: str, checkId: str):
    run = run_store[runId]
    try:
        check_fn = CHECK_MAP[checkId]
        await check_fn(runId, sessionId, networkId)
        run["status"] = "completed"
    except Exception as e:
        run["status"] = "failed"
        run["error"] = str(e)

# Each check function updates run_store[runId] after each item:
async def update_progress(runId, itemsCompleted, itemsTotal, itemName, flagged):
    run = run_store[runId]
    run["itemsCompleted"] = itemsCompleted
    run["itemsTotal"] = itemsTotal
    run["currentItem"] = itemName
    run["flaggedCount"] += 1 if flagged else 0
    run["log"].insert(0, { "name": itemName, "flagged": flagged })
    if len(run["log"]) > 50:
        run["log"] = run["log"][:50]
    run["elapsedSeconds"] = int(time.time() - run["startedAt"])
```

### CORS (main.py)
```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",          # Vite dev
        "https://cnwavehealth.web.app",   # Firebase production
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

---

## Frontend Folder Structure
```
src/
  context/
    AppContext.tsx          ← sessionId + UI state only

  pages/
    AuthPage.tsx
    NetworkPage.tsx
    ChecksPage.tsx
    ProgressPage.tsx
    ResultsPage.tsx

  components/
    shell/
      Topbar.tsx
      Stepper.tsx
      ActionBar.tsx
    network/
      NetworkPills.tsx
    checks/
      CheckCard.tsx
    progress/
      ProgressBar.tsx
      LinkLog.tsx
    results/
      SwVersionResults.tsx
      AntennaResults.tsx
      ResultsMap.tsx
      StatsModal.tsx

  services/
    api.ts                 ← all calls to backend API (one file)

  hooks/
    useRun.ts              ← polling hook for run status
    useChecks.ts           ← fetch check definitions

  types/
    index.ts               ← all TypeScript interfaces

  constants/
    checks.ts              ← local fallback if /api/checks fails
```

---

## Frontend API Service (src/services/api.ts)

Single file for all backend calls. Uses VITE_API_URL env variable.

```typescript
const BASE = import.meta.env.VITE_API_URL

// Session
createSession(instanceUrl, clientId, clientSecret) → { sessionId, instanceUrl, expiresAt }
validateSession(sessionId) → { sessionId, instanceUrl, expiresAt }
logout(sessionId) → void

// Networks
getNetworks(sessionId) → { networks: Network[] }

// Checks
getChecks() → { checks: CheckDefinition[] }

// Runs
createRun(sessionId, networkId, networkName, checkId) → { runId }
getRunStatus(runId, sessionId) → RunStatus
getRunResults(runId, sessionId) → RunResults
cancelRun(runId, sessionId) → void
```

---

## Frontend Polling Hook (src/hooks/useRun.ts)

```typescript
function useRun(runId: string, sessionId: string) {
  // Poll GET /api/runs/{runId}/status every 2 seconds
  // Stop polling when status === 'completed' | 'cancelled' | 'failed'
  // Return: { status, itemsCompleted, itemsTotal, currentItem,
  //           elapsedSeconds, flaggedCount, log }
}
```

---

## Progress Screen Flow (frontend)

```
ProgressPage mounts
  → reads selectedChecks[] from context (e.g. ["sw_version", "antenna_misalign"])
  → currentCheckIndex = 0

For each check:
  1. POST /api/runs { sessionId, networkId, networkName, checkId }
     → get runId, store in context.runIds[checkId]

  2. Start polling GET /api/runs/{runId}/status every 2 seconds
     → update progress bar, log, ETA, currentItem in real time

  3. When status === "completed":
     → GET /api/runs/{runId}/results
     → store in context.results[checkId]
     → currentCheckIndex++
     → if more checks remain: repeat from step 1
     → if all done: navigate to /results

  4. If status === "failed":
     → show error for this check
     → offer "Skip" (continue to next) or "Cancel all"

  5. Cancel button:
     → POST /api/runs/{runId}/cancel
     → stop polling
     → navigate to /checks
```

---

## Results Screen Flow (frontend)

```
ResultsPage mounts
  → reads context.results (all completed check results)
  → currentCheckIndex = 0

Renders:
  - Header: "Check N of M — [Check Name]"
  - Navigation: [← Previous] [Next →]
  - Result component for currentCheckIndex

Result components:
  sw_version       → SwVersionResults.tsx
  antenna_misalign → AntennaResults.tsx  (with map tab)
  rf_reflection    → RfReflectionResults.tsx
  ystreet_sat      → YStreetResults.tsx
  signal_fluct     → SignalFluctResults.tsx
  recv_sat         → ReceiverSatResults.tsx
  multipop_adj     → MultiPopResults.tsx

Each result component has:
  - Save report button (client-side HTML generation)
  - "← Run another" button (navigate to /checks)
```

---

## Network Selection Rules
- GET /api/networks on mount using sessionId
- Display as pill buttons in wrapping flex layout
- Show search input only if networks.length > 10
- Filter client-side, case-insensitive
- Networks with (Build), (New), (Pilot), (BUILD): 50% opacity
- Single network selection in Phase 1
- Selected shown as removable chip below pills
- Continue disabled until selection made

---

## Results — Software Version
- Controller version bar at top
- Summary: "N of X nodes do not match controller version"
- Groups: POP / DN / CN — render only groups that exist
- Green tick if mismatched === 0 (not clickable)
- Red expander if mismatched > 0
- Expanded: node name + current version (monospace)

## Results — Antenna Misalignment
- Summary: "N probable misalignments detected"
- Flagged links only — clean links not listed
- Red expander → reasons + recommendation + "View full stats →"
- Modal: distance, models, per-direction RSSI/LFM/EIRP table
  Gap shown only for breached metrics (red), "—" for clean
- Two tabs: List view | Map view
- Map: Leaflet + OpenStreetMap
  Flagged: red (#dc2626) weight 3.5
  Clean: gray (#94a3b8) weight 1.5 opacity 0.5
  POP: red r=9, DN: blue r=7, CN: green r=6

---

## Save Report
- Client-side HTML generation — no server call
- Filename: cnwavehealth-{checkId}-{networkName}-{YYYYMMDD}.html
- Implemented for all checks

---

## Environment Variables

### Backend (Cloud Run)
```
LINKPLANNER_API_KEY=xxx     ← never sent to browser
CORS_ORIGINS=https://cnwavehealth.web.app,http://localhost:5173
```

### Frontend (.env.local for dev, .env.production for deploy)
```
VITE_API_URL=http://localhost:8000        ← dev
VITE_API_URL=https://cnwavehealth-xxx.run.app  ← production
```

---

## Firebase Config (firebase.json)
```json
{
  "hosting": {
    "public": "dist",
    "ignore": ["firebase.json", "**/.*", "**/node_modules/**"],
    "rewrites": [{ "source": "**", "destination": "/index.html" }]
  }
}
```

---

## cnMaestro Rate Limit Handling

cnMaestro APIs enforce per-minute rate limits that scale with network size.
The agent reference code does not handle this — it simply fails on 429.
The web app must handle it gracefully with proactive pacing.

### Rate limit table (per token, per minute)
```python
# (max_devices, GET/min, POST/min)
RATE_LIMIT_TABLE = [
    (100,         10,  3),
    (500,         10,  3),
    (1000,        24,  3),
    (2000,        47,  5),
    (4000,        92, 10),
    (float('inf'),163, 17),
]

def get_rate_limits(total_devices: int) -> tuple[int, int]:
    for threshold, get_rpm, post_rpm in RATE_LIMIT_TABLE:
        if total_devices <= threshold:
            return get_rpm, post_rpm
    return 163, 17
```

### Proactive pacing (primary strategy)
At the start of every check, calculate the safe interval between GET calls:

```python
get_rpm, post_rpm = get_rate_limits(total_devices)
get_interval = 60.0 / get_rpm    # seconds between GET calls
post_interval = 60.0 / post_rpm  # seconds between POST calls

# Then in the check loop, before every API call:
await asyncio.sleep(get_interval)   # for GET calls
await asyncio.sleep(post_interval)  # for POST calls
```

total_devices comes from paging.total in the get_devices response.
This is known after the first API call, before the check loop starts.

### Retry on 429 (safety net)
Even with pacing, 429 can occur. Handle it:

```python
class RateLimitError(Exception):
    def __init__(self, retry_after: int = None):
        self.retry_after = retry_after

async def call_with_retry(fn, max_retries: int = 3):
    for attempt in range(max_retries):
        try:
            return await fn()
        except RateLimitError as e:
            if attempt == max_retries - 1:
                raise
            wait = e.retry_after if e.retry_after else (2 ** attempt * 5)
            # wait: 5s → 10s → 20s (or Retry-After header value)
            await asyncio.sleep(wait)
```

Raise RateLimitError when cnMaestro returns HTTP 429:
```python
if response.status_code == 429:
    retry_after = response.headers.get("Retry-After")
    raise RateLimitError(retry_after=int(retry_after) if retry_after else None)
```

### Progress screen during rate limit wait
When waiting due to 429, update run_store so browser shows status:
```python
run["rateLimitWaiting"] = True
run["rateLimitWaitSeconds"] = wait
await asyncio.sleep(wait)
run["rateLimitWaiting"] = False
```
Frontend shows: "⏳ Rate limited — waiting Xs before continuing"

### Rate limit scope assumption
Rate limits are assumed to be per token/session.
Each operator session gets its own quota.
Pacing is based on own calls only.
Revisit if 429s occur during multi-user testing in Phase 2.

---

## cnMaestro API — Confirmed Response Structure

### GET /api/v2/devices response
```json
{
  "paging": {
    "offset": 0,
    "limit": 100,
    "total": 2387
  },
  "warnings": [...],
  "data": [
    { "name": "ABQ1-POP01-1", ... },
    ...
  ]
}
```

Key points:
- Response is paginated — default limit is 100 devices per page
- paging.total = total device count for the account/network
- paging.total is used to determine rate limit tier
- Must paginate through all pages to get complete device list

### Pagination pattern for get_devices
```python
async def get_devices(instanceUrl, token, networkId):
    all_devices = []
    offset = 0
    limit = 100
    total = None
    while True:
        response = await call_with_retry(lambda: httpx_get(
            f"{instanceUrl}/api/v2/devices",
            params={"network_id": networkId,
                    "offset": offset, "limit": limit},
            headers={"Authorization": token}
        ))
        data = response.json()
        all_devices.extend(data["data"])
        total = data["paging"]["total"]
        if offset + limit >= total:
            break
        offset += limit
    return all_devices, total
    # total used immediately to set pacing interval
```

### Deprecated fields — DO NOT USE
As of cnMaestro 5.2.0 these fields are removed:
```
'status'        → use 'online' instead
'ap_group'      → use 'profile_attached' instead
'location.type' → removed, no replacement
```
Claude Code must never reference these deprecated field names.
Location: /referenceCode/
Files:
  agent_checks.py      ← understand check logic + thresholds
  cnmaestro_api.py     ← understand endpoints + field names
  linkplanner_api.py   ← understand LP API calls

Rules:
- Read to understand logic, endpoints, field names
- Generate fresh clean code in backend/ — do not copy-paste
- Use exact same thresholds and field names
- Do not use auth patterns from reference — we have a session model now
- Do not copy API keys or credentials

IMPORTANT — Cache Layer in cnmaestro_api.py:
The reference code contains a name→MAC cache layer.
This exists because the AI agent works conversationally —
humans refer to devices by name, but cnMaestro APIs use
MAC address as the device identifier for all device-level calls.
The cache was built specifically for the agent's needs.
Understand this context when reading the reference code
and decide the appropriate pattern for the web app backend.

---

## Key Rules for Claude Code
1. Browser never holds credentials — only sessionId
2. All cnMaestro + Link Planner calls happen in backend only
3. LINKPLANNER_API_KEY is a backend env variable — never in frontend
4. Token refresh handled silently by backend (ensureFreshToken)
5. One run = one check. Browser loops for multiple checks.
6. Poll status every 2 seconds — stop when completed/failed/cancelled
7. Do not invent API field names — confirm from referenceCode first
8. Do not change thresholds — production validated
9. Do not change recommendation strings — exact agent wording
10. Map uses OpenStreetMap only — no Google Maps, no Mapbox
11. In-memory stores for Phase 1 — no database needed
12. Read this file at the start of EVERY session
14. Every time a new Python package is pip installed, immediately update
    backend/requirements.txt. Never leave requirements.txt out of sync
    with what is actually installed. Run pip freeze > requirements.txt
    after any new install to capture exact versions.

---

## Phase 2 (out of scope now)
- Cambium branding: magenta #E8006D, diamond logo mark
- Multiple network selection
- Persistent storage: Redis or Firestore for sessions + runs
- PDF export
- LLM narratives via Anthropic API
- Scheduled auto-runs
- Run history per network

---

## Session Log
_Claude Code: append decisions, confirmed API fields, deviations from spec._
