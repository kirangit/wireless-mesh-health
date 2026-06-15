import os
import time
import uuid
from typing import Any, Dict, Optional


# { sessionId: { token, instanceUrl, redirectUrl, clientId, clientSecret,
#                expiresAt, lastUsedAt } }
session_store: Dict[str, Dict[str, Any]] = {}

# { runId: {
#     status, checkId, networkId, networkName, sessionId,
#     itemsCompleted, itemsTotal, currentItem, elapsedSeconds, flaggedCount,
#     log, result, cancelled, startedAt, completedAt, error,
#     rateLimitWaiting, rateLimitWaitSeconds
# } }
run_store: Dict[str, Dict[str, Any]] = {}

RUN_RETENTION_SECONDS = 24 * 60 * 60

# Idle TTL for sessions: if nothing touches the session for this many seconds
# it gets purged. Default 30 min; configurable via env.
SESSION_IDLE_TTL_SECONDS = int(os.getenv("SESSION_IDLE_TTL_SECONDS", str(30 * 60)))

# Absolute max session lifetime: hard cutoff regardless of activity.
# Default 2 h; configurable via env.
SESSION_MAX_TTL_SECONDS = int(os.getenv("SESSION_MAX_TTL_SECONDS", str(2 * 60 * 60)))


def new_session_id() -> str:
    return str(uuid.uuid4())


def new_run_id() -> str:
    return str(uuid.uuid4())


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    return session_store.get(session_id)


def require_session(session_id: str) -> Dict[str, Any]:
    session = session_store.get(session_id)
    if session is None:
        raise KeyError(session_id)
    return session


def drop_session(session_id: str) -> bool:
    return session_store.pop(session_id, None) is not None


def touch_session(session_id: str) -> None:
    """Mark a session as active. Called on every authenticated API hit."""
    session = session_store.get(session_id)
    if session is not None:
        session["lastUsedAt"] = time.time()


def purge_idle_sessions(now: Optional[float] = None) -> int:
    """
    Drop sessions that have been idle longer than SESSION_IDLE_TTL_SECONDS
    or older than SESSION_MAX_TTL_SECONDS in absolute terms.
    Returns number of sessions removed.
    """
    now = now or time.time()
    expired_ids = []
    for sid, session in session_store.items():
        last_used = session.get("lastUsedAt") or session.get("createdAt") or 0
        created = session.get("createdAt") or last_used
        idle_for = now - last_used
        age = now - created
        if idle_for > SESSION_IDLE_TTL_SECONDS or age > SESSION_MAX_TTL_SECONDS:
            expired_ids.append(sid)
    for sid in expired_ids:
        session_store.pop(sid, None)
    return len(expired_ids)


def create_run(session_id: str, network_id: str, network_name: str, check_id: str) -> str:
    run_id = new_run_id()
    run_store[run_id] = {
        "runId": run_id,
        "sessionId": session_id,
        "checkId": check_id,
        "networkId": network_id,
        "networkName": network_name,
        "status": "running",
        "itemsCompleted": 0,
        "itemsTotal": 0,
        "currentItem": None,
        "elapsedSeconds": 0,
        "flaggedCount": 0,
        "log": [],
        "cancelled": False,
        "startedAt": time.time(),
        "completedAt": None,
        "result": None,
        "error": None,
        "rateLimitWaiting": False,
        "rateLimitWaitSeconds": 0,
    }
    return run_id


def update_progress(run_id: str, items_completed: int, items_total: int,
                    item_name: Optional[str], flagged: Optional[bool]) -> None:
    run = run_store.get(run_id)
    if run is None:
        return
    run["itemsCompleted"] = items_completed
    run["itemsTotal"] = items_total
    if item_name is not None:
        run["currentItem"] = item_name
    if flagged is not None and item_name is not None:
        if flagged:
            run["flaggedCount"] += 1
        run["log"].insert(0, {"name": item_name, "flagged": bool(flagged)})
        if len(run["log"]) > 50:
            run["log"] = run["log"][:50]
    run["elapsedSeconds"] = int(time.time() - run["startedAt"])


def set_rate_limit_wait(run_id: str, waiting: bool, seconds: int = 0) -> None:
    run = run_store.get(run_id)
    if run is None:
        return
    run["rateLimitWaiting"] = waiting
    run["rateLimitWaitSeconds"] = seconds


def set_current_item(run_id: str, name: Optional[str]) -> None:
    """Mark which item is 'currently being processed'. Used by parallel worker
    pools where `update_progress` alone would race the displayed current item
    against the completion log."""
    run = run_store.get(run_id)
    if run is None:
        return
    run["currentItem"] = name
    run["elapsedSeconds"] = int(time.time() - run["startedAt"])


def record_item_done(run_id: str, items_completed: int, items_total: int,
                     name: Optional[str], flagged: bool) -> None:
    """Record completion of one item (counter + log). Does NOT touch currentItem
    — callers should manage currentItem via set_current_item themselves."""
    run = run_store.get(run_id)
    if run is None:
        return
    run["itemsCompleted"] = items_completed
    run["itemsTotal"] = items_total
    if name is not None:
        if flagged:
            run["flaggedCount"] += 1
        run["log"].insert(0, {"name": name, "flagged": bool(flagged)})
        if len(run["log"]) > 50:
            run["log"] = run["log"][:50]
    run["elapsedSeconds"] = int(time.time() - run["startedAt"])


def purge_expired_runs(now: Optional[float] = None) -> int:
    now = now or time.time()
    expired = [
        rid for rid, run in run_store.items()
        if run.get("completedAt") and (now - run["completedAt"]) > RUN_RETENTION_SECONDS
    ]
    for rid in expired:
        run_store.pop(rid, None)
    return len(expired)
