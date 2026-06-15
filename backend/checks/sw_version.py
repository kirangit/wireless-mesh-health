from typing import Any, Dict, List

from packaging import version

from ..rate_limit import buckets_from_device_count, call_with_retry
from ..services.cnmaestro import get_controller, get_devices_page
from ..store import run_store, set_rate_limit_wait, update_progress
from ..token_refresh import ensure_fresh_token


def _is_semantic(v: str) -> bool:
    try:
        version.parse(v)
        return True
    except Exception:
        return False


def _classify(device_version: str, controller_version: str) -> str:
    if _is_semantic(controller_version) and _is_semantic(device_version):
        d = version.parse(device_version)
        c = version.parse(controller_version)
        if d > c:
            return "higher"
        if d < c:
            return "lower"
    return "non_standard"


def _group_for(device: Dict[str, Any]) -> str:
    # cnMaestro 6.0.0+ returns snake_case `is_pop`; older firmware used `isPop`.
    if device.get("is_pop") or device.get("isPop"):
        return "POP"
    mode = (device.get("mode") or "").upper()
    if mode == "DN":
        return "DN"
    if mode == "CN":
        return "CN"
    return "OTHER"


async def run_sw_version(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    first_page = await call_with_retry(
        lambda: get_devices_page(redirect_url, token, network_id, 0, 100),
        on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
    )
    total_devices = int(first_page["paging"]["total"])
    bucket, _ = buckets_from_device_count(total_devices)
    await bucket.acquire(tokens=1)  # account for page 1 already fetched

    devices: List[Dict[str, Any]] = list(first_page["data"])
    items_total = max(total_devices, 1)
    update_progress(run_id, len(devices), items_total, None, None)

    offset = int(first_page["paging"].get("limit") or 100)
    limit = int(first_page["paging"].get("limit") or 100)
    while offset < total_devices:
        if run_store[run_id]["cancelled"]:
            break
        await bucket.acquire()
        page = await call_with_retry(
            lambda off=offset, lim=limit: get_devices_page(redirect_url, token, network_id, off, lim),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )
        devices.extend(page["data"])
        returned_limit = int(page["paging"].get("limit") or limit)
        offset += returned_limit
        update_progress(run_id, min(len(devices), items_total), items_total, None, None)

    controller = await call_with_retry(
        lambda: get_controller(redirect_url, token, network_id),
        on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
    )
    controller_version = controller["data"]["controller"]["version"]

    groups: Dict[str, Dict[str, Any]] = {
        "POP": {"type": "POP", "total": 0, "mismatched": 0, "nodes": []},
        "DN": {"type": "DN", "total": 0, "mismatched": 0, "nodes": []},
        "CN": {"type": "CN", "total": 0, "mismatched": 0, "nodes": []},
    }

    for d in devices:
        g = _group_for(d)
        if g not in groups:
            continue
        groups[g]["total"] += 1
        dv = d.get("software_version")
        if not dv or dv == controller_version:
            update_progress(run_id, devices.index(d) + 1, items_total, d.get("name"), False)
            continue
        kind = _classify(dv, controller_version)
        groups[g]["mismatched"] += 1
        groups[g]["nodes"].append({"name": d.get("name"), "version": dv, "kind": kind})
        update_progress(run_id, devices.index(d) + 1, items_total, d.get("name"), True)

    result_groups = [g for g in groups.values() if g["total"] > 0]

    update_progress(run_id, items_total, items_total, None, None)

    return {
        "controllerVersion": controller_version,
        "totalNodes": len(devices),
        "groups": result_groups,
    }
