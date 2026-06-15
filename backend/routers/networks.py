import logging

import httpx
from fastapi import APIRouter, HTTPException

from ..models import Network, NetworksResponse
from ..services.cnmaestro import get_networks
from ..token_refresh import ensure_fresh_token


router = APIRouter(prefix="/api/networks", tags=["networks"])
log = logging.getLogger("cnwavehealth.networks")


@router.get("", response_model=NetworksResponse)
async def list_networks(sessionId: str) -> NetworksResponse:
    try:
        token, redirect_url = await ensure_fresh_token(sessionId)
    except KeyError:
        raise HTTPException(status_code=401, detail="Session not found")

    try:
        raw = await get_networks(redirect_url, token)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            raise HTTPException(status_code=401, detail="Session expired")
        raise HTTPException(status_code=503, detail=f"cnMaestro error {e.response.status_code}")
    except httpx.RequestError as e:
        log.warning("networks fetch failed: %s", e)
        raise HTTPException(status_code=503, detail="Cannot reach cnMaestro instance")

    networks = [Network(id=n["id"], name=n["name"]) for n in raw if "id" in n and "name" in n]
    return NetworksResponse(networks=networks)
