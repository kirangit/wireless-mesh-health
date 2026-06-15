import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .checks.runner import register_checks
from .routers import checks as checks_router
from .routers import networks as networks_router
from .routers import runs as runs_router
from .routers import session as session_router
from .store import purge_expired_runs, purge_idle_sessions


# Load backend/.env regardless of where uvicorn was launched from.
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
# Silence per-request chatter from httpx and uvicorn. Warnings still surface.
for noisy in ("httpx", "httpcore", "uvicorn.access"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("cnwavehealth")


def _origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,https://cnwavehealth.web.app")
    return [o.strip() for o in raw.split(",") if o.strip()]


async def _cleanup_loop() -> None:
    while True:
        try:
            purged_runs = purge_expired_runs()
            purged_sessions = purge_idle_sessions()
            if purged_runs or purged_sessions:
                log.debug("purged %d expired runs, %d idle sessions", purged_runs, purged_sessions)
        except Exception:
            log.exception("cleanup loop error")
        await asyncio.sleep(5 * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    register_checks()
    task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="cnWaveHealth API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(session_router.router)
app.include_router(networks_router.router)
app.include_router(checks_router.router)
app.include_router(runs_router.router)


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}
