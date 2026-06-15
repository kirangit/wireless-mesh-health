import asyncio
import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException

from ..checks.runner import CHECK_MAP, execute_check
from ..models import CancelRequest, CreateRunRequest, CreateRunResponse, RunStatus, LogItem, RunResults
from ..store import create_run, require_session, run_store, touch_session
from .checks import CHECK_DEFINITIONS


router = APIRouter(prefix="/api/runs", tags=["runs"])
log = logging.getLogger("cnwavehealth.runs")


_ENABLED_CHECK_IDS = {c.id for c in CHECK_DEFINITIONS if c.enabled}


@router.post("", response_model=CreateRunResponse)
async def start_run(body: CreateRunRequest, background_tasks: BackgroundTasks) -> CreateRunResponse:
    try:
        require_session(body.sessionId)
    except KeyError:
        raise HTTPException(status_code=401, detail="Session not found")

    if body.checkId not in _ENABLED_CHECK_IDS:
        raise HTTPException(status_code=400, detail=f"check '{body.checkId}' is not available")
    if body.checkId not in CHECK_MAP:
        raise HTTPException(status_code=500, detail=f"check '{body.checkId}' not registered")

    run_id = create_run(body.sessionId, body.networkId, body.networkName, body.checkId)
    background_tasks.add_task(execute_check, run_id, body.sessionId, body.networkId, body.checkId)
    return CreateRunResponse(runId=run_id)


@router.get("/{runId}/status", response_model=RunStatus)
async def get_status(runId: str, sessionId: str) -> RunStatus:
    run = run_store.get(runId)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run["sessionId"] != sessionId:
        raise HTTPException(status_code=403, detail="Run does not belong to this session")
    touch_session(sessionId)

    # Refresh elapsed while still running
    if run["status"] == "running":
        run["elapsedSeconds"] = int(time.time() - run["startedAt"])

    return RunStatus(
        runId=run["runId"],
        checkId=run["checkId"],
        networkName=run["networkName"],
        status=run["status"],
        itemsCompleted=run["itemsCompleted"],
        itemsTotal=run["itemsTotal"],
        currentItem=run.get("currentItem"),
        elapsedSeconds=run["elapsedSeconds"],
        flaggedCount=run["flaggedCount"],
        log=[LogItem(**entry) for entry in run["log"]],
        rateLimitWaiting=run.get("rateLimitWaiting", False),
        rateLimitWaitSeconds=run.get("rateLimitWaitSeconds", 0),
        error=run.get("error"),
    )


@router.get("/{runId}/results", response_model=RunResults)
async def get_results(runId: str, sessionId: str) -> RunResults:
    run = run_store.get(runId)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run["sessionId"] != sessionId:
        raise HTTPException(status_code=403, detail="Run does not belong to this session")
    if run["status"] != "completed":
        raise HTTPException(status_code=400, detail=f"Run status is '{run['status']}', not completed")
    touch_session(sessionId)

    completed_at = run.get("completedAt") or time.time()
    return RunResults(
        runId=run["runId"],
        checkId=run["checkId"],
        networkId=run["networkId"],
        networkName=run["networkName"],
        completedAt=datetime.fromtimestamp(completed_at, tz=timezone.utc).isoformat(),
        result=run["result"] or {},
    )


@router.post("/{runId}/cancel")
async def cancel_run(runId: str, body: CancelRequest) -> dict:
    run = run_store.get(runId)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run["sessionId"] != body.sessionId:
        raise HTTPException(status_code=403, detail="Run does not belong to this session")
    run["cancelled"] = True
    touch_session(body.sessionId)
    return {"ok": True}
