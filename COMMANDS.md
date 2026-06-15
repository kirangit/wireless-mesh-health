# cnWaveHealth — Commands Cheatsheet

Quick-reference for local dev and deployment. All commands assume PowerShell on Windows
and are run from the repo root unless stated otherwise.

Repo root: `C:\Users\kav001\gitviews\webapps\cnwavehealth`

Cloud Run API URL (prod):  `https://cnwavehealth-api-990273167151.us-central1.run.app`
Firebase Hosting URL:      `https://cnwavehealth.web.app`

---

## 1. Local development

Run in two separate terminals. Both hot-reload on save.

### Prerequisite files (one-time)

- `backend\.env` — copy from `backend\.env.example` and keep the default Link Planner
  URL and API key.
- `web\.env.local` — create if missing, containing:
  ```
  VITE_API_URL=http://localhost:8010
  ```

### Terminal 1 — Backend (from repo root)

```powershell
cd C:\Users\kav001\gitviews\webapps\cnwavehealth
backend\.venv\Scripts\activate
uvicorn backend.main:app --reload --port 8010
```

Health check:

```powershell
Invoke-RestMethod http://localhost:8010/api/health
# Expect: ok : True
```

### Terminal 2 — Web (from web/)

```powershell
cd C:\Users\kav001\gitviews\webapps\cnwavehealth\web
npm run dev
```

Open http://localhost:5173 in a browser. Auth with real cnMaestro credentials.

---

## 2. Deploy to production

Run these after verifying locally. Backend first; it prints the URL you may need.

### Backend → Cloud Run

```powershell
cd C:\Users\kav001\gitviews\webapps\cnwavehealth
gcloud run deploy cnwavehealth-api --source ./backend --region us-central1 --project cnwavehealth
```

- No flags needed — Cloud Run reuses env vars, secrets, `min/max=1`, `cpu=1`,
  `memory=1Gi`, `no-cpu-throttling` from the initial deploy.
- Build takes ~2 min on subsequent deploys (Docker layers cache).
- Confirm after deploy:
  ```powershell
  Invoke-RestMethod https://cnwavehealth-api-990273167151.us-central1.run.app/api/health
  ```

### Frontend → Firebase Hosting

```powershell
cd C:\Users\kav001\gitviews\webapps\cnwavehealth\web
npm run build
firebase deploy --only hosting
```

- `web\.env.production` should already contain the prod API URL:
  ```
  VITE_API_URL=https://cnwavehealth-api-990273167151.us-central1.run.app
  ```
- Firebase prints `Hosting URL: https://cnwavehealth.web.app` at the end.

---

## 3. Diagnostics

### Backend logs on Cloud Run

```powershell
gcloud run services logs read cnwavehealth-api --region us-central1 --project cnwavehealth --limit 100
```

Follow live:

```powershell
gcloud run services logs tail cnwavehealth-api --region us-central1 --project cnwavehealth
```

### Service details (confirm min/max/instance config)

```powershell
gcloud run services describe cnwavehealth-api --region us-central1 --project cnwavehealth
```

### Force a new revision without changing config

```powershell
gcloud run services update cnwavehealth-api --region us-central1 --project cnwavehealth
```

---

## 4. Secrets (rarely needed)

List:

```powershell
gcloud secrets versions list linkplanner-api-key --project cnwavehealth
```

Rotate (write without trailing newline — PowerShell adds one unless `-NoNewline`):

```powershell
Set-Content -Path "lpkey.txt" -Value "NEW_KEY_VALUE_HERE" -NoNewline -Encoding ascii
gcloud secrets versions add linkplanner-api-key --data-file="lpkey.txt" --project=cnwavehealth
Remove-Item lpkey.txt
gcloud run deploy cnwavehealth-api --source ./backend --region us-central1 --project cnwavehealth
```

---

## 5. Common gotchas

- **Port 8010, not 8000.** Windows blocks 8000 on some boxes (Hyper-V excluded ports).
- **Must run uvicorn from the repo root**, not from `backend\`. Otherwise the
  import path `backend.main:app` won't resolve.
- **Env file encoding matters.** When writing secret values, use `-NoNewline` in
  `Set-Content` — a trailing CR ends up inside the LP URL and breaks requests.
- **Two terminals** for local dev. Backend runs in one, frontend in the other.
- **After changing `backend\.env`** you need to Ctrl-C and restart uvicorn;
  `--reload` catches code changes but not env-file changes.
