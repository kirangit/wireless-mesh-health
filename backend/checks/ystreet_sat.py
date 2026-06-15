"""
Y-Street saturation check.

Ports `detect_y_street_anomaly` from referenceCode/anamoly.py.

A Y-Street occurs when one DN has 2+ peer DNs connected on the *same sector*.
Sector is inferred from the wireless MAC's first octet (cnMaestro convention):
  12 → Sector-1, 22 → Sector-2, 42 → Sector-1 (single-sector platforms).
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from ..rate_limit import TokenBucket, buckets_from_device_count, call_with_retry
from ..services.cnmaestro import (
    get_devices_page,
    get_links_page,
    get_sites_page,
)
from ..store import run_store, set_rate_limit_wait, update_progress
from ..token_refresh import ensure_fresh_token
from .antenna_misalign import _coords, _hw_model, _node_type


log = logging.getLogger("cnwavehealth.ystreet")

RECOMMENDATION = "Consider adding an intermediate node with a wired link."
EXPLANATION = (
    "A Y-Street occurs when one DN connects to 2 or more peer DNs on the same sector, "
    "creating a shared path bottleneck that halves bidirectional throughput."
)


def _sector_from_wireless_mac(mac: Optional[str]) -> str:
    """First octet of the wireless MAC encodes the sector."""
    if not mac:
        return "Unknown"
    first = mac.lower().replace("-", ":").split(":")[0]
    if first == "12":
        return "Sector-1"
    if first == "22":
        return "Sector-2"
    if first == "42":
        return "Sector-1"   # V1000/V2000/V3000 single-sector platforms
    return "Unknown"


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
    return {
        "totalDns": 0,
        "affectedDns": 0,
        "anomalies": [],
        "allNodes": [],
        "allLinks": [],
        "recommendation": RECOMMENDATION,
        "explanation": EXPLANATION,
    }


async def run_ystreet_sat(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    # ---------- bootstrap: devices (for rate-limit tier + lookup) ----------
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
    # Treat both explicit "DN" mode and POP DNs (isPop + mode=="DN") identically,
    # matching reference behavior (reference filters on mode == "DN" only, and
    # POP DNs have mode="DN" too).
    name_to_mode = {n["name"]: n.get("mode") for n in devices}

    # Sites (for map coords)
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

    # Adjacency map: node_name → [link, ...]
    links_by_node: Dict[str, List[Dict[str, Any]]] = {}
    for link in links:
        for key in ("a_node_name", "z_node_name"):
            name = link.get(key)
            if name:
                links_by_node.setdefault(name, []).append(link)

    # ---------- iterate DNs and classify sectors ----------
    dns = [d for d in devices if (d.get("mode") or "") == "DN"]
    items_total = max(len(dns), 1)
    update_progress(run_id, 0, items_total, None, None)

    anomalies: List[Dict[str, Any]] = []
    flagged_link_names: Set[str] = set()

    for idx, dn in enumerate(dns):
        if run_store[run_id]["cancelled"]:
            break
        dn_name = dn["name"]
        node_links = links_by_node.get(dn_name, [])

        sector_pairs: Dict[str, Set[Tuple[str, str]]] = {}  # sector -> {(remote_dn, link_name), ...}

        for link in node_links:
            ltype = (link.get("type") or "Wireless").lower()
            if ltype == "wired":
                continue

            a_name = link.get("a_node_name")
            z_name = link.get("z_node_name")
            a_mac = link.get("a_node_mac")
            z_mac = link.get("z_node_mac")
            link_name = link.get("name")

            if a_name == dn_name:
                remote_name, our_mac = z_name, a_mac
            elif z_name == dn_name:
                remote_name, our_mac = a_name, z_mac
            else:
                continue

            # Only DN↔DN contributes to Y-Street.
            if name_to_mode.get(remote_name) != "DN":
                continue
            if not our_mac:
                continue

            sector = _sector_from_wireless_mac(our_mac)
            if sector == "Unknown":
                continue

            bucket_set = sector_pairs.setdefault(sector, set())
            bucket_set.add((remote_name, link_name))

        node_flagged = False
        for sector, pairs in sector_pairs.items():
            peers = {p[0] for p in pairs}
            if len(peers) > 1:
                node_flagged = True
                anomalies.append({
                    "dn": dn_name,
                    "sector": sector,
                    "uniquePeers": sorted(peers),
                    "links": [
                        {"remoteDn": rdn, "linkName": ln}
                        for rdn, ln in sorted(pairs)
                    ],
                })
                for _, ln in pairs:
                    flagged_link_names.add(ln)

        update_progress(run_id, idx + 1, items_total, dn_name, node_flagged)

    # ---------- map geometry ----------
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

    all_links_out = [
        {
            "name": l.get("name"),
            "nodeA": l.get("a_node_name"),
            "nodeB": l.get("z_node_name"),
            "flagged": l.get("name") in flagged_link_names,
        }
        for l in links
    ]

    return {
        "totalDns": len(dns),
        "affectedDns": len({a["dn"] for a in anomalies}),
        "anomalies": anomalies,
        "allNodes": all_nodes_out,
        "allLinks": all_links_out,
        "recommendation": RECOMMENDATION,
        "explanation": EXPLANATION,
    }
