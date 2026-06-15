import time
from typing import Dict, Tuple

import httpx

from .store import session_store, touch_session


REFRESH_THRESHOLD_SECONDS = 5 * 60
DEFAULT_TOKEN_LIFETIME_SECONDS = 3600


def normalize_instance_url(url: str) -> str:
    url = url.strip()
    if not url:
        raise ValueError("instanceUrl is empty")
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url.rstrip("/")


async def exchange_credentials(instance_url: str, client_id: str, client_secret: str) -> Dict[str, object]:
    """
    Exchanges client credentials for a cnMaestro bearer token.

    Returns: { token, redirectUrl, expiresAt }
    Raises: httpx.HTTPStatusError on non-2xx; httpx.RequestError on network failure.
    """
    token_url = f"{instance_url}/api/v2/access/token"
    async with httpx.AsyncClient(verify=False, timeout=15.0) as client:
        resp = await client.post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    resp.raise_for_status()
    payload = resp.json()
    token = payload["access_token"]
    redirect_url = payload.get("redirect_uri") or instance_url
    expires_in = int(payload.get("expires_in") or DEFAULT_TOKEN_LIFETIME_SECONDS)
    expires_at = time.time() + expires_in
    return {"token": token, "redirectUrl": redirect_url.rstrip("/"), "expiresAt": expires_at}


async def ensure_fresh_token(session_id: str) -> Tuple[str, str]:
    """
    Returns (token, redirectUrl) for the session. Refreshes silently if within threshold.
    Marks the session as active so idle-TTL eviction doesn't drop a working session.
    Raises KeyError if session missing.
    """
    session = session_store[session_id]
    remaining = session["expiresAt"] - time.time()
    if remaining < REFRESH_THRESHOLD_SECONDS:
        refreshed = await exchange_credentials(
            session["instanceUrl"], session["clientId"], session["clientSecret"]
        )
        session["token"] = refreshed["token"]
        session["redirectUrl"] = refreshed["redirectUrl"]
        session["expiresAt"] = refreshed["expiresAt"]
    touch_session(session_id)
    return session["token"], session["redirectUrl"]
