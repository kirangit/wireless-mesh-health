"""
Receiver saturation check.

Ports `detect_links_receiver_saturation` from referenceCode/anamoly.py.

A link direction is flagged when live RSSI is greater than -40 dBm (i.e. signal
too strong → receiver potentially saturated). No Link Planner call needed;
everything comes from /links/statistics.
"""

import logging
from typing import Any, Dict, List, Optional

from ..rate_limit import TokenBucket, buckets_from_device_count, call_with_retry
from ..services.cnmaestro import (
    get_devices_page,
    get_links_page,
    get_links_stats_page,
    get_sites_page,
)
from ..store import run_store, set_rate_limit_wait, update_progress
from ..token_refresh import ensure_fresh_token
from .antenna_misalign import _coords, _fmt_distance, _hw_model, _node_type


log = logging.getLogger("cnwavehealth.recv_sat")

RSSI_SATURATION_THRESHOLD_DBM = -40

EXPLANATION = (
    "RSSI above -40 dBm indicates potential receiver saturation. Strong signal at close "
    "range can push receivers beyond their linear range and degrade throughput."
)

RECOMMENDATION = (
    "Consider configuring affected nodes with 'Short Range Optimized' mode where applicable. "
    "Short-range distance guidelines:\n"
    "  < 25 m   V1000/V5000 ↔ V1000/V5000\n"
    "  < 60 m   V2000 ↔ V5000\n"
    "  < 150 m  V3000 ↔ V5000\n"
    "  < 175 m  V2000 ↔ V2000\n"
    "  < 200 m  V2000 ↔ V3000\n"
    "  < 600 m  V3000 ↔ V3000\n\n"
    "If this is a lab setup, add RF attenuation between the radios."
)


async def _paginated(fetch_page, bucket: TokenBucket, run_id: str, page_size: int = 100) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    offset = 0
    limit = page_size
    first = True
    while True:
        if not first:
            await bucket.acquire()
        first = False
        payload = await call_with_retry(
            lambda off=offset, lim=limit: fetch_page(off, lim),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )
        paging = payload.get("paging") or {}
        results.extend(payload.get("data") or [])
        total = int(paging.get("total", 0))
        returned_limit = int(paging.get("limit") or limit)
        offset += returned_limit
        if offset >= total or returned_limit == 0:
            break
    return results


def _empty_result() -> Dict[str, Any]:
    return {
        "totalLinks": 0,
        "flaggedLinks": [],
        "allNodes": [],
        "allLinks": [],
        "explanation": EXPLANATION,
        "recommendation": RECOMMENDATION,
    }


async def run_recv_sat(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    # ---------- bootstrap: devices (rate-limit tier + node lookup) ----------
    first_devices_page = await call_with_retry(
        lambda: get_devices_page(redirect_url, token, network_id, 0, 100),
        on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
    )
    total_devices = int(first_devices_page["paging"]["total"])
    bucket, _ = buckets_from_device_count(total_devices)
    await bucket.acquire(tokens=1)

    devices: List[Dict[str, Any]] = list(first_devices_page["data"])
    offset = int(first_devices_page["paging"].get("limit") or 100)
    limit = int(first_devices_page["paging"].get("limit") or 100)
    while offset < total_devices:
        if run_store[run_id]["cancelled"]:
            return _empty_result()
        await bucket.acquire()
        page = await call_with_retry(
            lambda off=offset, lim=limit: get_devices_page(redirect_url, token, network_id, off, lim),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )
        devices.extend(page["data"])
        offset += int(page["paging"].get("limit") or limit)

    node_by_name = {d["name"]: d for d in devices}

    # Sites (map coords)
    sites = await _paginated(
        lambda off, lim: get_sites_page(redirect_url, token, network_id, off, lim),
        bucket, run_id,
    )
    site_by_name = {s["name"]: s for s in sites}

    # Links
    links = await _paginated(
        lambda off, lim: get_links_page(redirect_url, token, network_id, off, lim),
        bucket, run_id,
    )

    # Link stats with RSSI + distance
    stats_rows = await _paginated(
        lambda off, lim: get_links_stats_page(
            redirect_url, token, network_id, off, lim,
            fields="a_node_mac,a_node_name,direction,distance,name,rssi,z_node_mac,z_node_name",
        ),
        bucket, run_id,
    )

    wireless = [l for l in links if (l.get("type") or "").lower() == "wireless"]
    wireless_names = {l["name"] for l in wireless}
    items_total = max(len(wireless), 1)
    update_progress(run_id, 0, items_total, None, None)

    # Iterate stats rows (each row is one direction). Flag if rssi > -40.
    saturated_by_link: Dict[str, List[Dict[str, Any]]] = {}
    distance_by_link: Dict[str, Optional[float]] = {}

    for row in stats_rows:
        if run_store[run_id]["cancelled"]:
            break
        link_name = row.get("name")
        if link_name not in wireless_names:
            continue

        rssi = row.get("rssi")
        if not isinstance(rssi, (int, float)):
            continue

        # Reference semantics: only keep rows with rssi > -40 (strictly greater).
        if rssi <= RSSI_SATURATION_THRESHOLD_DBM:
            continue

        # Skip wired rows.
        if not row.get("a_node_mac") or not row.get("z_node_mac"):
            continue

        direction = row.get("direction") or ""
        distance = row.get("distance")
        if distance_by_link.get(link_name) is None and isinstance(distance, (int, float)):
            distance_by_link[link_name] = float(distance)

        saturated_by_link.setdefault(link_name, []).append({
            "direction": direction,
            "rssi": round(float(rssi), 1),
        })

    # Progress tick per wireless link.
    for idx, link in enumerate(wireless):
        if run_store[run_id]["cancelled"]:
            break
        name = link["name"]
        update_progress(run_id, idx + 1, items_total, name, name in saturated_by_link)

    # Build flagged-link entries.
    flagged_links: List[Dict[str, Any]] = []
    for link in wireless:
        name = link["name"]
        if name not in saturated_by_link:
            continue
        a_node = node_by_name.get(link.get("a_node_name")) or {}
        z_node = node_by_name.get(link.get("z_node_name")) or {}
        flagged_links.append({
            "name": name,
            "distance": _fmt_distance(distance_by_link.get(name)),
            "modelA": _hw_model(a_node.get("hardware_version")),
            "modelB": _hw_model(z_node.get("hardware_version")),
            "directions": saturated_by_link[name],
        })

    # Map geometry.
    all_nodes_out: List[Dict[str, Any]] = []
    for d in devices:
        co = _coords(d, site_by_name)
        if co is None:
            continue
        lat, lng, _alt = co
        all_nodes_out.append({
            "name": d.get("name"),
            "type": _node_type(d),
            "model": _hw_model(d.get("hardware_version")),
            "lat": lat,
            "lng": lng,
        })

    flagged_names = set(saturated_by_link.keys())
    all_links_out = [
        {
            "name": l.get("name"),
            "nodeA": l.get("a_node_name"),
            "nodeB": l.get("z_node_name"),
            "flagged": l.get("name") in flagged_names,
        }
        for l in links
    ]

    return {
        "totalLinks": len(wireless),
        "flaggedLinks": flagged_links,
        "allNodes": all_nodes_out,
        "allLinks": all_links_out,
        "explanation": EXPLANATION,
        "recommendation": RECOMMENDATION,
    }
