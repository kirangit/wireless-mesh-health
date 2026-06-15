import logging
import time

import httpx
from fastapi import APIRouter, HTTPException

from ..models import CreateSessionRequest, SessionResponse
from ..store import drop_session, new_session_id, session_store, touch_session
from ..token_refresh import exchange_credentials, normalize_instance_url


router = APIRouter(prefix="/api/session", tags=["session"])
log = logging.getLogger("cnwavehealth.session")


@router.post("", response_model=SessionResponse)
async def create_session(body: CreateSessionRequest) -> SessionResponse:
    try:
        instance_url = normalize_instance_url(body.instanceUrl)
    except ValueError:
        raise HTTPException(status_code=422, detail="instanceUrl is required")

    try:
        exchanged = await exchange_credentials(instance_url, body.clientId, body.clientSecret)
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code in (400, 401, 403):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        raise HTTPException(status_code=503, detail=f"cnMaestro error {code}")
    except httpx.RequestError as e:
        log.warning("cannot reach cnMaestro at %s: %s", instance_url, e)
        raise HTTPException(status_code=503, detail="Cannot reach cnMaestro instance")

    session_id = new_session_id()
    now = time.time()
    session_store[session_id] = {
        "token": exchanged["token"],
        "redirectUrl": exchanged["redirectUrl"],
        "instanceUrl": instance_url,
        "clientId": body.clientId,
        "clientSecret": body.clientSecret,
        "expiresAt": exchanged["expiresAt"],
        "createdAt": now,
        "lastUsedAt": now,
    }
    return SessionResponse(
        sessionId=session_id,
        instanceUrl=instance_url,
        expiresAt=exchanged["expiresAt"],
    )


@router.get("/me", response_model=SessionResponse)
async def validate_session(sessionId: str) -> SessionResponse:
    session = session_store.get(sessionId)
    if session is None:
        raise HTTPException(status_code=401, detail="Session not found")
    touch_session(sessionId)
    return SessionResponse(
        sessionId=sessionId,
        instanceUrl=session["instanceUrl"],
        expiresAt=session["expiresAt"],
    )


@router.delete("/{sessionId}")
async def logout(sessionId: str) -> dict:
    drop_session(sessionId)
    return {"ok": True}
