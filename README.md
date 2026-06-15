# cnWaveHealth

cnWave network-health check tool for operators. Phase 1 implements **Software version**
and **Antenna misalignment** checks end-to-end; five more checks are visible but
disabled until Phase 2.

- Frontend: React 18 + Vite + TypeScript + Tailwind + React Query + Leaflet
- Backend: FastAPI + httpx + Pydantic on Python 3.11+
- Session and run state live in backend memory only; the browser holds a session id.

---

## Repo layout

```
cnwavehealth/
  backend/         FastAPI service
  web/             React SPA
  referenceCode/   reference Python (read-only, do not edit)
  wireframes/      HTML wireframes (read-only, do not edit)
```

## Prerequisites

- Python 3.11 or newer
- Node.js 18 or newer (npm comes with it)

## Local dev — one-time setup

### Backend

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # on Windows: copy .env.example .env
```

Edit `backend/.env` if you need to change the Link Planner endpoint or CORS origins.
The default LP endpoint and secret are the test values from `referenceCode/link_planner.py`.

### Web

```bash
cd web
npm install
cp .env.example .env.local    # on Windows: copy .env.example .env.local
```

`web/.env.local` should contain `VITE_API_URL=http://localhost:8000`.

## Running locally (two terminals)

Open two terminals. Run **Terminal 1** from the repo root and **Terminal 2** from `web/`.

**Terminal 1 — backend** (run from the repo root `cnwavehealth/`, not inside `backend/`)

```bash
# Windows
backend\.venv\Scripts\activate
uvicorn backend.main:app --reload --port 8000

# macOS / Linux
source backend/.venv/bin/activate
uvicorn backend.main:app --reload --port 8000
```

Why the repo root: the import path is `backend.main:app`, so uvicorn needs the `backend/` package directory visible on its current working directory.

Health check: open http://localhost:8000/api/health → `{"ok": true}`.

**Terminal 2 — web** (run from `cnwavehealth/web/`)

```bash
cd web
npm run dev
```

Open http://localhost:5173.

## Using the app

1. Auth page: enter cnMaestro `clientId`, `clientSecret`, and instance URL (default is `https://cloud.cambiumnetworks.com`).
2. Network page: pick one network. The search box appears only when there are more than 10 networks.
3. Checks page: select one or more checks. Only **Software version** and **Antenna misalignment** are enabled in Phase 1; the others are visibly disabled.
4. Progress page: shows per-item progress, elapsed time, ETA, and the last 50 items. Cancel is available between items.
5. Results page: navigate with Prev/Next across all completed checks. Save report generates a self-contained HTML file client-side.

## Notes

- The browser never holds cnMaestro credentials, bearer tokens, or the Link Planner secret. All external calls happen in the backend.
- Session and run state are kept in process memory. Stopping the backend throws them away, which is intentional for Phase 1.
- Browser refresh returns you to Auth — session id is not persisted.
- Rate limiting: the backend paces cnMaestro calls based on network size (per `paging.total`) and retries on 429 with `Retry-After` honored.

### Session and run lifetime safeguards

Even if the operator never clicks Sign out (tab left open, browser crashed, laptop
closed) the backend still reclaims state automatically.

| What | Default | Env var | Behavior |
|---|---|---|---|
| Session idle TTL | 30 min | `SESSION_IDLE_TTL_SECONDS` | Session is dropped if nothing touches it for this long. Every authenticated call (networks list, run create, run status poll, results fetch, cancel, `/session/me`) resets the timer. |
| Session max TTL | 2 h | `SESSION_MAX_TTL_SECONDS` | Hard cutoff regardless of activity. Even an active operator must re-authenticate after this. |
| Completed-run retention | 24 hours | (hard-coded) | Completed/failed/cancelled runs are purged this long after they finish. |
| Cleanup sweep interval | 5 minutes | (hard-coded) | The background coroutine that runs the two purges. |

When a purged-out session is used from the browser, the backend returns 401. An axios
interceptor catches that, dispatches a `cnwh:session-expired` event, and `AppProvider`
clears the React context. The route guards then redirect back to the Auth page. The tab
also revalidates the session via `GET /api/session/me` whenever it regains visibility,
so a laptop left open overnight shows Auth on next wake-up instead of stale data.

For Cloud Run specifically this is what keeps the always-warm single instance from
accumulating old client secrets in memory.

## Deploy

### Backend — Google Cloud Run

The backend keeps session and run state in process memory, so horizontal scaling
would break a user's session mid-flight. For Phase 1 we pin a single always-warm
instance. This handles 2–3 concurrent operators easily (FastAPI is async, each
user has their own cnMaestro token, rate limits are per-token).

**One-time project setup:**

```bash
# Set your values
PROJECT_ID=your-gcp-project-id
REGION=us-central1
SERVICE=cnwavehealth-api

# Enable APIs (one-time)
gcloud services enable run.googleapis.com cloudbuild.googleapis.com --project=$PROJECT_ID
```

**Deploy (from the repo root):**

```bash
gcloud run deploy $SERVICE \
  --source ./backend \
  --region $REGION \
  --platform managed \
  --allow-unauthenticated \
  --min-instances 1 \
  --max-instances 1 \
  --cpu 1 \
  --memory 1Gi \
  --no-cpu-throttling \
  --timeout 600 \
  --set-env-vars LINKPLANNER_URL=https://apitest.lp.cambiumnetworks.com/cnmaestro/v1/ptp_performance,CORS_ORIGINS=https://cnwavehealth.web.app \
  --set-secrets LINKPLANNER_API_KEY=linkplanner-api-key:latest \
  --project $PROJECT_ID
```

Notes on flags:
- `--min-instances 1 --max-instances 1`: required. In-memory state model.
- `--no-cpu-throttling`: keeps CPU allocated between requests so background tasks (the check runner and the periodic cleanup loop) keep running.
- `--cpu 1 --memory 1Gi`: headroom for 2–3 concurrent LP-heavy runs.
- `--timeout 600`: caps any single HTTP request at 10 min. Runs execute as background tasks, so only the initial POST /api/runs counts — we return the runId fast.
- `--set-secrets LINKPLANNER_API_KEY=...`: store the LP key in Secret Manager, not as a plaintext env var. One-time setup:
  ```bash
  echo -n "366201e83fb14e6d6827fdc2fe7276b2" | \
    gcloud secrets create linkplanner-api-key --data-file=- --project=$PROJECT_ID
  ```

When you want to raise beyond 2–3 operators, the fix is **not** `--max-instances=N`
— that would break cross-instance session lookups. Instead move `session_store` and
`run_store` to Redis/Firestore (Phase 2). Until then keep min=max=1.

### Frontend — Firebase Hosting

```bash
cd web
npm run build
# One-time
firebase login
firebase init hosting    # pick existing project, public dir = dist, SPA rewrites = yes
# Every deploy
firebase deploy --only hosting
```

Set `web/.env.production` before building:

```
VITE_API_URL=https://cnwavehealth-api-xxxxx-uc.a.run.app
```

(Get the Cloud Run URL from `gcloud run services describe $SERVICE --region $REGION --format='value(status.url)'` after the first deploy.)

After the Firebase deploy, update the backend's `CORS_ORIGINS` to include the final hosting URL (`https://<project>.web.app`) and redeploy the backend.
