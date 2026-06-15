import logging
from typing import Any, Dict, List, Optional, Tuple

from ..rate_limit import TokenBucket, buckets_from_device_count, call_with_retry
from ..services.cnmaestro import (
    get_devices_page,
    get_links_page,
    get_links_stats_page,
    get_sites_page,
)
from ..store import run_store, set_rate_limit_wait, update_progress
from ..token_refresh import ensure_fresh_token
from .antenna_misalign import _coords, _hw_model, _node_type  # shared helpers


log = logging.getLogger("cnwavehealth.rf_reflection")

# From referenceCode/anamoly.py — platform-specific half-beamwidth thresholds.
PLATFORM_HALF_BEAMWIDTH = {
    "V5000": 6.0,
    "V1000": 6.0,
    "V2000": 4.0,
    "V3000": 0.8,
}
DEFAULT_THRESHOLD_DEG = 6.0

RECOMMENDATION = (
    "Beam azimuth angle mismatch greater than the platform-specific half-beamwidth "
    "indicates incorrect alignment or RF reflections from nearby surfaces "
    "(metal, glass, walls)."
)


async def _paginated(
    fetch_page,
    bucket: TokenBucket,
    run_id: str,
    page_size: int = 100,
) -> List[Dict[str, Any]]:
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
        paging = payload["paging"]
        results.extend(payload["data"])
        total = int(paging["total"])
        returned_limit = int(paging.get("limit") or limit)
        offset += returned_limit
        if offset >= total or returned_limit == 0:
            break
    return results


def _empty_result() -> Dict[str, Any]:
    return {"totalLinks": 0, "flaggedLinks": [], "allNodes": [], "allLinks": []}


async def run_rf_reflection(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    # ---------- bootstrap: devices (for rate-limit tier + node lookup) ----------
    first_devices_page = await call_with_retry(
        lambda: get_devices_page(redirect_url, token, network_id, 0, 100),
        on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
    )
    total_devices = int(first_devices_page["paging"]["total"])
    bucket, _ = buckets_from_device_count(total_devices)
    await bucket.acquire(tokens=1)  # account for page 1 already fetched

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

    # ---------- sites (map coordinates) + links + link stats w/ azimuth ----------
    sites = await _paginated(
        lambda off, lim: get_sites_page(redirect_url, token, network_id, off, lim),
        bucket, run_id,
    )
    site_by_name = {s["name"]: s for s in sites}

    links = await _paginated(
        lambda off, lim: get_links_page(redirect_url, token, network_id, off, lim),
        bucket, run_id,
    )

    stats_rows = await _paginated(
        lambda off, lim: get_links_stats_page(
            redirect_url, token, network_id, off, lim,
            fields=(
                "a_node_name,direction,name,"
                "rx_beam_azimuth_angle,tx_beam_azimuth_angle,z_node_name"
            ),
        ),
        bucket, run_id,
    )

    wireless = [l for l in links if (l.get("type") or "").lower() == "wireless"]
    wireless_names = {l["name"] for l in wireless}
    items_total = max(len(wireless), 1)
    update_progress(run_id, 0, items_total, None, None)

    # ---------- evaluate each stats row (one per direction) ----------
    anomalies_by_link: Dict[str, List[Dict[str, Any]]] = {}

    for row in stats_rows:
        if run_store[run_id]["cancelled"]:
            break
        link_name = row.get("name")
        if link_name not in wireless_names:
            continue  # skip stats rows belonging to non-wireless links

        direction = row.get("direction") or ""
        a_name = row.get("a_node_name")
        reporting_node_name = (
            direction.split(" to ", 1)[0].strip() if " to " in direction else a_name
        )
        reporting_node = node_by_name.get(reporting_node_name or "")
        platform = reporting_node.get("hardware_version") if reporting_node else None

        # Reference code uses exact dict lookup — "V3000_FCC" etc. falls through to default.
        threshold = PLATFORM_HALF_BEAMWIDTH.get(platform, DEFAULT_THRESHOLD_DEG)

        rx_az = row.get("rx_beam_azimuth_angle")
        tx_az = row.get("tx_beam_azimuth_angle")
        if rx_az is None or tx_az is None:
            continue
        try:
            rx_az_f = float(rx_az)
            tx_az_f = float(tx_az)
        except (TypeError, ValueError):
            continue
        az_diff = abs(rx_az_f - tx_az_f)

        if az_diff > threshold:
            anomalies_by_link.setdefault(link_name, []).append({
                "label": direction,
                "reportingNode": reporting_node_name or "",
                "platform": platform or "—",
                "threshold": f"{threshold:g}°",
                "rxAzimuth": f"{rx_az_f:.1f}°",
                "txAzimuth": f"{tx_az_f:.1f}°",
                "azDiff": f"{round(az_diff, 2):g}°",
            })

    # progress tick per link (all processed locally, so just iterate for UX)
    for idx, link in enumerate(wireless):
        if run_store[run_id]["cancelled"]:
            break
        name = link["name"]
        update_progress(run_id, idx + 1, items_total, name, name in anomalies_by_link)

    # ---------- assemble flagged links + map geometry ----------
    flagged_links: List[Dict[str, Any]] = []
    for link in wireless:
        name = link["name"]
        if name not in anomalies_by_link:
            continue
        a_node = node_by_name.get(link.get("a_node_name")) or {}
        z_node = node_by_name.get(link.get("z_node_name")) or {}
        flagged_links.append({
            "name": name,
            "recommendation": RECOMMENDATION,
            "directions": anomalies_by_link[name],
            "meta": {
                "modelA": _hw_model(a_node.get("hardware_version")),
                "modelB": _hw_model(z_node.get("hardware_version")),
            },
        })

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

    flagged_names = set(anomalies_by_link.keys())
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
    }
