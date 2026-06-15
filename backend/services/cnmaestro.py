from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import quote

import httpx

from ..rate_limit import RateLimitError, TransientServerError


DEFAULT_TIMEOUT = 30.0


async def _get(redirect_url: str, token: str, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    url = f"{redirect_url}/api/v2/{path.lstrip('/')}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "*/*"}
    async with httpx.AsyncClient(verify=False, timeout=DEFAULT_TIMEOUT) as client:
        resp = await client.get(url, headers=headers, params=params)
    if resp.status_code == 429:
        retry_after = resp.headers.get("Retry-After")
        raise RateLimitError(retry_after=int(retry_after) if retry_after and retry_after.isdigit() else None)
    if 500 <= resp.status_code < 600:
        raise TransientServerError(resp.status_code)
    resp.raise_for_status()
    return resp.json()


async def _post(redirect_url: str, token: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    url = f"{redirect_url}/api/v2/{path.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "*/*",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(verify=False, timeout=DEFAULT_TIMEOUT) as client:
        resp = await client.post(url, headers=headers, json=payload or {})
    if resp.status_code == 429:
        retry_after = resp.headers.get("Retry-After")
        raise RateLimitError(retry_after=int(retry_after) if retry_after and retry_after.isdigit() else None)
    if 500 <= resp.status_code < 600:
        raise TransientServerError(resp.status_code)
    resp.raise_for_status()
    try:
        return resp.json()
    except ValueError:
        return {}


async def paginate(
    fetch: Callable[[int, int], Awaitable[Dict[str, Any]]],
    *,
    page_size: int = 100,
    on_page: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> List[Dict[str, Any]]:
    """
    Paginate through a cnMaestro endpoint. `fetch(offset, limit)` returns the raw
    response dict. Follows paging.total and honors paging.limit returned by the server.
    """
    results: List[Dict[str, Any]] = []
    offset = 0
    limit = page_size
    while True:
        payload = await fetch(offset, limit)
        if not isinstance(payload, dict) or "data" not in payload or "paging" not in payload:
            raise RuntimeError(f"unexpected cnMaestro response shape: {payload!r}")
        paging = payload["paging"]
        results.extend(payload["data"])
        if on_page:
            on_page(payload)
        total = int(paging["total"])
        returned_limit = int(paging.get("limit") or limit)
        offset += returned_limit
        if offset >= total or returned_limit == 0:
            break
    return results


# ---------- specific endpoints ----------

async def get_networks(redirect_url: str, token: str) -> List[Dict[str, Any]]:
    async def fetch(offset: int, limit: int) -> Dict[str, Any]:
        return await _get(redirect_url, token, "networks", {"offset": offset, "limit": limit})

    return await paginate(fetch)


async def get_devices_page(redirect_url: str, token: str, network_id: str, offset: int, limit: int) -> Dict[str, Any]:
    return await _get(
        redirect_url,
        token,
        "devices",
        {"network": network_id, "type": "cnwave60", "offset": offset, "limit": limit},
    )


async def get_controller(redirect_url: str, token: str, network_id: str) -> Dict[str, Any]:
    return await _get(redirect_url, token, f"cnwave60/networks/{network_id}/controller")


async def get_links_page(redirect_url: str, token: str, network_id: str, offset: int, limit: int) -> Dict[str, Any]:
    return await _get(
        redirect_url,
        token,
        f"cnwave60/networks/{network_id}/links",
        {"offset": offset, "limit": limit},
    )


async def get_links_stats_page(
    redirect_url: str,
    token: str,
    network_id: str,
    offset: int,
    limit: int,
    fields: Optional[str] = None,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {"offset": offset, "limit": limit}
    if fields:
        params["fields"] = fields
    return await _get(
        redirect_url,
        token,
        f"cnwave60/networks/{network_id}/links/statistics",
        params,
    )


async def get_sites_page(redirect_url: str, token: str, network_id: str, offset: int, limit: int) -> Dict[str, Any]:
    return await _get(
        redirect_url,
        token,
        f"networks/{network_id}/sites",
        {"offset": offset, "limit": limit},
    )


def wireless_mac_to_node_mac(wireless_mac: Optional[str]) -> Optional[str]:
    """
    cnMaestro device-level endpoints are keyed on the NODE MAC. The link table,
    however, gives us the WIRELESS MAC (first octet encodes the sector).
    Convert: 12/22 → 00, 42 → 30. Leave the rest unchanged.
    """
    if not wireless_mac:
        return wireless_mac
    parts = wireless_mac.lower().replace("-", ":").split(":")
    if len(parts) != 6:
        return wireless_mac
    first = parts[0]
    if first in ("12", "22"):
        parts[0] = "00"
    elif first == "42":
        parts[0] = "30"
    return ":".join(parts)


async def get_controller_config(redirect_url: str, token: str, network_id: str) -> Dict[str, Any]:
    """cnwave60 controller configuration (contains flags like enable_pop_prefix_broadcast)."""
    return await _get(redirect_url, token, f"cnwave60/networks/{network_id}/controller/configuration")


async def get_node_overrides(redirect_url: str, token: str, network_id: str, names: Optional[str] = None) -> Dict[str, Any]:
    """
    cnwave60 per-node overrides. Returns dict keyed by node name.
    `names` is an optional comma-joined filter.
    """
    params = {"name": names} if names else None
    return await _get(
        redirect_url,
        token,
        f"cnwave60/networks/{network_id}/devices/overrides",
        params,
    )


async def post_remote_command(redirect_url: str, token: str, node_mac: str, cmd_enum: int) -> Dict[str, Any]:
    """Kick off a remote debug command against a specific node. Returns raw JSON.

    NOTE: node_mac is URL-encoded (colons → %3A) to match the shape Swagger/cnMaestro
    uses. Some cnMaestro routers treat unencoded colons differently for debug endpoints.
    """
    return await _post(
        redirect_url,
        token,
        f"cnwave60/devices/{quote(node_mac, safe='')}/remote_command",
        {"cmd": cmd_enum},
    )


async def get_remote_command_status(redirect_url: str, token: str, node_mac: str) -> Dict[str, Any]:
    """Poll the remote command endpoint for the last fired command's status/result."""
    return await _get(
        redirect_url,
        token,
        f"cnwave60/devices/{quote(node_mac, safe='')}/remote_command",
    )


async def get_node_link_performance_page(
    redirect_url: str,
    token: str,
    node_mac: str,
    link_name: str,
    start_time: str,
    stop_time: str,
    offset: int,
    limit: int,
) -> Dict[str, Any]:
    """
    24h-window per-link performance samples, paginated. Each sample has a timestamp
    and bidirectional MAC markers so the caller can split by direction.
    """
    return await _get(
        redirect_url,
        token,
        f"cnwave60/devices/{node_mac}/links/{quote(link_name, safe='')}/performance",
        {
            "start_time": start_time,
            "stop_time": stop_time,
            "offset": offset,
            "limit": limit,
        },
    )
