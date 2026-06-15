"""
Signal fluctuations check.

Ports `detect_link_signal_fluctuations` from referenceCode/anamoly.py with
parallelism added. The reference iterates links sequentially; we process up to
WORKER_CONCURRENCY links in parallel. All outbound HTTP calls go through the
shared TokenBucket rate limiter, so global rate-limit compliance is preserved
regardless of how many workers are running.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from ..rate_limit import TokenBucket, buckets_from_device_count, call_with_retry
from ..services.cnmaestro import (
    get_devices_page,
    get_links_page,
    get_node_link_performance_page,
    get_sites_page,
    wireless_mac_to_node_mac,
)
from ..store import (
    record_item_done,
    run_store,
    set_current_item,
    set_rate_limit_wait,
    update_progress,
)
from ..token_refresh import ensure_fresh_token
from .antenna_misalign import _coords, _hw_model, _node_type


log = logging.getLogger("cnwavehealth.signal_fluct")

# Thresholds (verbatim from reference code).
THRESHOLDS = {
    "p2p_rssi_db": 6.0,   # max-min RSSI over 24h
    "rssi_spike_db": 4.0, # instant drop between adjacent samples
    "p2p_snr_db": 6.0,
    "snr_spike_db": 4.0,
    "min_spikes": 2,      # at least this many spikes to flag
}

WORKER_CONCURRENCY = 4     # parallel link analyses. Rate limit is still global.
WINDOW_HOURS = 23
WINDOW_MINUTES = 59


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
    return {"totalLinks": 0, "flaggedLinks": [], "allNodes": [], "allLinks": []}


def _compute_direction_stats(samples: List[Dict[str, Any]], direction: str) -> Optional[Dict[str, Any]]:
    """Returns per-direction analysis dict, or None if no usable samples."""
    rssi_values: List[float] = []
    snr_values: List[float] = []
    for s in samples:
        r = s.get("rssi")
        if isinstance(r, (int, float)):
            rssi_values.append(float(r))
        sn = s.get("snr")
        if isinstance(sn, (int, float)):
            snr_values.append(float(sn))

    if not rssi_values:
        return None

    min_rssi = min(rssi_values)
    max_rssi = max(rssi_values)
    p2p_rssi = abs(max_rssi - min_rssi)
    rssi_spikes = sum(
        1
        for i in range(1, len(rssi_values))
        if abs(rssi_values[i] - rssi_values[i - 1]) >= THRESHOLDS["rssi_spike_db"]
    )

    issues: List[str] = []
    if p2p_rssi >= THRESHOLDS["p2p_rssi_db"]:
        issues.append(f"RSSI fluctuates {p2p_rssi:.1f} dB over 24h. Possible interference or nLOS.")
    if rssi_spikes >= THRESHOLDS["min_spikes"]:
        issues.append(f"Detected {rssi_spikes} RSSI spikes over 24h. Intermittent path issues likely.")

    if snr_values:
        min_snr = min(snr_values)
        max_snr = max(snr_values)
        p2p_snr = abs(max_snr - min_snr)
        snr_spikes = sum(
            1
            for i in range(1, len(snr_values))
            if abs(snr_values[i] - snr_values[i - 1]) >= THRESHOLDS["snr_spike_db"]
        )
        if p2p_snr >= THRESHOLDS["p2p_snr_db"]:
            issues.append(f"SNR fluctuates {p2p_snr:.1f} dB over 24h. Possible interference or nLOS.")
        if snr_spikes >= THRESHOLDS["min_spikes"]:
            issues.append(f"Detected {snr_spikes} SNR spikes over 24h. Intermittent path issues likely.")
    else:
        min_snr = 0.0
        max_snr = 0.0
        p2p_snr = 0.0
        snr_spikes = 0

    return {
        "direction": direction,
        "samples": len(samples),
        "minRssi": round(min_rssi, 1),
        "maxRssi": round(max_rssi, 1),
        "p2pRssi": round(p2p_rssi, 2),
        "rssiSpikes": rssi_spikes,
        "minSnr": round(min_snr, 1),
        "maxSnr": round(max_snr, 1),
        "p2pSnr": round(p2p_snr, 2),
        "snrSpikes": snr_spikes,
        "issues": issues,
        "breached": len(issues) > 0,
    }


async def _analyze_link(
    link: Dict[str, Any],
    redirect_url: str,
    token: str,
    bucket: TokenBucket,
    run_id: str,
    start_iso: str,
    stop_iso: str,
) -> Optional[Dict[str, Any]]:
    link_name = link.get("name")
    a_name = link.get("a_node_name") or ""
    z_name = link.get("z_node_name") or ""
    a_wireless_mac = link.get("a_node_mac")
    z_wireless_mac = link.get("z_node_mac")

    if not a_wireless_mac or not link_name:
        return None

    node_mac = wireless_mac_to_node_mac(a_wireless_mac)
    if not node_mac:
        return None

    try:
        samples = await _paginated(
            lambda off, lim: get_node_link_performance_page(
                redirect_url, token, node_mac, link_name, start_iso, stop_iso, off, lim
            ),
            bucket, run_id,
        )
    except Exception as e:  # noqa: BLE001
        log.warning("performance fetch failed for %s: %s", link_name, e)
        return None

    if not samples:
        return None

    # Sort chronologically. `ts` may be ISO string, epoch int, or missing.
    samples.sort(key=lambda x: x.get("ts") or "")

    a_to_z = [
        s for s in samples
        if s.get("a_node_mac") == a_wireless_mac and s.get("z_node_mac") == z_wireless_mac
    ]
    z_to_a = [
        s for s in samples
        if s.get("a_node_mac") == z_wireless_mac and s.get("z_node_mac") == a_wireless_mac
    ]

    endpoints: List[Dict[str, Any]] = []
    for label, bucket_samples in ((f"{a_name} to {z_name}", a_to_z), (f"{z_name} to {a_name}", z_to_a)):
        stats = _compute_direction_stats(bucket_samples, label)
        if stats is not None:
            endpoints.append(stats)

    if not endpoints:
        return None

    return {
        "name": link_name,
        "endpoints": endpoints,
        "flagged": any(ep["breached"] for ep in endpoints),
    }


async def run_signal_fluct(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    # ---------- bootstrap: devices (for rate-limit tier + node lookup) ----------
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

    sites = await _paginated(
        lambda off, lim: get_sites_page(redirect_url, token, network_id, off, lim),
        bucket, run_id,
    )
    site_by_name = {s["name"]: s for s in sites}

    links = await _paginated(
        lambda off, lim: get_links_page(redirect_url, token, network_id, off, lim),
        bucket, run_id,
    )

    wireless = [l for l in links if (l.get("type") or "").lower() == "wireless"]
    items_total = max(len(wireless), 1)
    update_progress(run_id, 0, items_total, None, None)

    # ---------- 24h window ----------
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=WINDOW_HOURS, minutes=WINDOW_MINUTES)
    start_iso = start_time.isoformat(timespec="seconds")
    stop_iso = end_time.isoformat(timespec="seconds")

    # ---------- worker pool ----------
    queue: asyncio.Queue = asyncio.Queue()
    for link in wireless:
        queue.put_nowait(link)

    flagged_results: List[Dict[str, Any]] = []
    processed = 0

    async def worker() -> None:
        nonlocal processed
        while True:
            try:
                link = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            if run_store[run_id]["cancelled"]:
                return

            link_name = link.get("name")
            # Mark this worker as currently processing this link (separate from log).
            set_current_item(run_id, link_name)

            result: Optional[Dict[str, Any]] = None
            try:
                result = await _analyze_link(
                    link, redirect_url, token, bucket, run_id, start_iso, stop_iso
                )
            except Exception as e:  # noqa: BLE001
                log.warning("signal_fluct analysis failed for %s: %s", link_name, e)

            # Single-threaded asyncio → increment + append are atomic between awaits.
            processed += 1
            flagged = bool(result and result.get("flagged"))
            if flagged:
                flagged_results.append(result)  # type: ignore[arg-type]
            record_item_done(run_id, processed, items_total, link_name, flagged)

    workers = [asyncio.create_task(worker()) for _ in range(WORKER_CONCURRENCY)]
    await asyncio.gather(*workers, return_exceptions=True)

    # All workers done — clear the "processing now" indicator.
    set_current_item(run_id, None)

    # ---------- assemble flagged links with meta ----------
    flagged_links: List[Dict[str, Any]] = []
    wireless_by_name = {l["name"]: l for l in wireless}
    for result in flagged_results:
        link = wireless_by_name.get(result["name"])
        if not link:
            continue
        a_node = node_by_name.get(link.get("a_node_name")) or {}
        z_node = node_by_name.get(link.get("z_node_name")) or {}
        flagged_links.append({
            "name": result["name"],
            "endpoints": result["endpoints"],
            "meta": {
                "modelA": _hw_model(a_node.get("hardware_version")),
                "modelB": _hw_model(z_node.get("hardware_version")),
            },
        })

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

    flagged_names = {fl["name"] for fl in flagged_links}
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
