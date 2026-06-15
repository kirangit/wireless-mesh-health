import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple

from ..rate_limit import TokenBucket, buckets_from_device_count, call_with_retry
from ..services import linkplanner as lp
from ..services.cnmaestro import (
    get_controller,
    get_devices_page,
    get_links_page,
    get_links_stats_page,
    get_sites_page,
)
from ..store import run_store, set_rate_limit_wait, update_progress
from ..token_refresh import ensure_fresh_token


log = logging.getLogger("cnwavehealth.antenna")

THRESHOLDS = {"fade_margin_gap": 6.0, "rssi_gap": 4.0}
RECOMMENDATIONS = {
    "fade_margin_gap": "Check for antenna misalignment or non-line-of-sight obstructions.",
    "rssi_gap": "Check for antenna misalignment or localized interference sources.",
}


def _hw_model(hardware_version: Optional[str]) -> str:
    v = (hardware_version or "").upper()
    for p in ("V5000", "V3000", "V2000", "V1000"):
        if p in v:
            return p
    return v or "OTHER"


def _node_type(device: Dict[str, Any]) -> str:
    # cnMaestro 6.0.0+ returns snake_case `is_pop`; older firmware returned
    # camelCase `isPop`. Accept both so PoPs don't get mis-classified as DN.
    if device.get("is_pop") or device.get("isPop"):
        return "POP"
    mode = (device.get("mode") or "").upper()
    if mode == "DN":
        return "DN"
    if mode == "CN":
        return "CN"
    return mode or "OTHER"


def _is_placeholder_latlng(lat: Any, lng: Any) -> bool:
    """Reject coords that are missing, non-numeric, or effectively (0,0)."""
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return True
    return abs(lat_f) < 1e-6 and abs(lng_f) < 1e-6


def _coords(device: Dict[str, Any], site_by_name: Dict[str, Dict[str, Any]]) -> Optional[Tuple[float, float, float]]:
    """
    Prefer the site's coordinates for map placement (mirrors referenceCode/map.py).
    Fall back to the device's own coordinates only if site coords are unusable.
    Returns (lat, lng, altitude) or None if nothing plottable exists.
    """
    # 1. Site first.
    site = site_by_name.get(device.get("site") or "")
    if site:
        sl = (site.get("location") or {}).get("coordinates") or []
        if len(sl) >= 2:
            lng, lat = sl[0], sl[1]
            if not _is_placeholder_latlng(lat, lng):
                alt = (
                    float(sl[2]) if len(sl) > 2 and sl[2] is not None
                    else float((site.get("location") or {}).get("altitude") or 0.0)
                )
                return float(lat), float(lng), alt

    # 2. Device location as fallback.
    loc = device.get("location") or {}
    coords = loc.get("coordinates")
    if coords and len(coords) >= 2:
        lng, lat = coords[0], coords[1]
        if not _is_placeholder_latlng(lat, lng):
            alt = float(coords[2]) if len(coords) > 2 and coords[2] is not None else 0.0
            return float(lat), float(lng), alt

    return None


def _site_altitude(device: Dict[str, Any], site_by_name: Dict[str, Dict[str, Any]]) -> float:
    site = site_by_name.get(device.get("site") or "")
    if site:
        sl = site.get("location") or {}
        alt = sl.get("altitude")
        if alt is not None:
            return float(alt)
        coords = sl.get("coordinates") or []
        if len(coords) > 2 and coords[2] is not None:
            return float(coords[2])
    return 0.0


def _fmt_distance(distance_m: Optional[float]) -> str:
    if distance_m is None:
        return "—"
    if distance_m >= 1000:
        return f"{distance_m / 1000:.1f} km"
    return f"{int(round(distance_m))} m"


def _set_stage(run_id: str, label: str) -> None:
    run = run_store.get(run_id)
    if run is not None:
        run["currentItem"] = label


async def _paginated(
    fetch_page, bucket: TokenBucket, run_id: str, *, page_size: int = 100, skip_first_acquire: bool = False
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    offset = 0
    limit = page_size
    first = True
    while True:
        if not (first and skip_first_acquire):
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


async def run_antenna_misalign(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    # ---------- Step 1: page 1 of devices to decide rate-limit tier ----------
    _set_stage(run_id, "Fetching devices…")
    first_devices_page = await call_with_retry(
        lambda: get_devices_page(redirect_url, token, network_id, 0, 100),
        on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
    )
    total_devices = int(first_devices_page["paging"]["total"])
    bucket, _ = buckets_from_device_count(total_devices)
    # Consume one token for the call we just made.
    await bucket.acquire(tokens=1)

    # ---------- Step 2: parallel prep fetches ----------
    async def remaining_devices() -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = list(first_devices_page["data"])
        offset = int(first_devices_page["paging"].get("limit") or 100)
        limit = int(first_devices_page["paging"].get("limit") or 100)
        while offset < total_devices:
            if run_store[run_id]["cancelled"]:
                break
            await bucket.acquire()
            page = await call_with_retry(
                lambda off=offset, lim=limit: get_devices_page(redirect_url, token, network_id, off, lim),
                on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
            )
            out.extend(page["data"])
            offset += int(page["paging"].get("limit") or limit)
        return out

    async def fetch_sites() -> List[Dict[str, Any]]:
        return await _paginated(
            lambda off, lim: get_sites_page(redirect_url, token, network_id, off, lim),
            bucket, run_id,
        )

    async def fetch_links() -> List[Dict[str, Any]]:
        return await _paginated(
            lambda off, lim: get_links_page(redirect_url, token, network_id, off, lim),
            bucket, run_id,
        )

    async def fetch_stats() -> List[Dict[str, Any]]:
        # Match reference apply_fields_param: forces a_node_name + z_node_name.
        # `distance` is needed for the flagged-link modal metadata.
        return await _paginated(
            lambda off, lim: get_links_stats_page(
                redirect_url, token, network_id, off, lim,
                fields="a_node_name,direction,distance,eirp,fade_margin,name,rssi,z_node_name",
            ),
            bucket, run_id,
        )

    async def fetch_controller() -> Dict[str, Any]:
        await bucket.acquire()
        return await call_with_retry(
            lambda: get_controller(redirect_url, token, network_id),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )

    _set_stage(run_id, "Fetching sites, links, stats in parallel…")
    devices, sites, links, stats_rows, controller = await asyncio.gather(
        remaining_devices(),
        fetch_sites(),
        fetch_links(),
        fetch_stats(),
        fetch_controller(),
    )

    if run_store[run_id]["cancelled"]:
        return _empty_result()

    site_by_name = {s["name"]: s for s in sites}
    node_by_name = {d["name"]: d for d in devices}
    stats_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {
        (r["name"], r["direction"]): r for r in stats_rows if "fade_margin" in r
    }
    country = lp.resolve_country(controller["data"]["controller"].get("country"))

    # Diagnostic: dump a few representative keys so mismatches are visible in the log.
    sample_stats_keys = list(stats_by_key.keys())[:3]
    log.debug(
        "antenna prep: devices=%d sites=%d links=%d stats_rows=%d stats_with_fm=%d country=%s sample_stat_keys=%s",
        len(devices), len(sites), len(links), len(stats_rows), len(stats_by_key), country, sample_stats_keys,
    )

    # ---------- Step 3: iterate wireless links ----------
    wireless = [l for l in links if (l.get("type") or "").lower() == "wireless"]
    items_total = max(len(wireless), 1)
    update_progress(run_id, 0, items_total, None, None)
    _set_stage(run_id, None)  # cleared — from now on currentItem is the link name

    flagged_links: List[Dict[str, Any]] = []
    link_map_lines: List[Dict[str, Any]] = []
    lp_attempts = 0
    lp_failures = 0
    lp_last_error: Optional[str] = None
    stats_miss_count = 0
    stats_miss_first_logged = False

    for idx, link in enumerate(wireless):
        if run_store[run_id]["cancelled"]:
            break
        link_name = link.get("name")
        a_name = link.get("a_node_name")
        z_name = link.get("z_node_name")
        a_node = node_by_name.get(a_name)
        z_node = node_by_name.get(z_name)
        if not a_node or not z_node:
            update_progress(run_id, idx + 1, items_total, link_name, False)
            link_map_lines.append({"name": link_name, "nodeA": a_name, "nodeB": z_name, "flagged": False})
            continue

        a_stats = stats_by_key.get((link_name, f"{a_name} to {z_name}"))
        z_stats = stats_by_key.get((link_name, f"{z_name} to {a_name}"))
        if a_stats is None and z_stats is None:
            stats_miss_count += 1
            if not stats_miss_first_logged:
                all_keys_for_link = [k for k in stats_by_key.keys() if k[0] == link_name]
                log.warning(
                    "no stats matched for link=%r (tried keys %r and %r); stats rows found for this link: %r",
                    link_name,
                    f"{a_name} to {z_name}",
                    f"{z_name} to {a_name}",
                    all_keys_for_link,
                )
                stats_miss_first_logged = True

        lp_attempts += 1
        try:
            request_body = {
                "local": lp.build_endpoint(a_node, country, _site_altitude(a_node, site_by_name)),
                "remote": lp.build_endpoint(z_node, country, _site_altitude(z_node, site_by_name)),
            }
            lp_response = await lp.request_prediction(request_body)
            predictions_by_node = lp.parse_prediction_per_node(lp_response, a_name, z_name)
            distance_m = lp.extract_link_distance_m(lp_response)
        except Exception as e:  # noqa: BLE001
            lp_failures += 1
            lp_last_error = str(e)
            log.warning("Link Planner call failed for %s: %s", link_name, e)
            update_progress(run_id, idx + 1, items_total, link_name, False)
            link_map_lines.append({"name": link_name, "nodeA": a_name, "nodeB": z_name, "flagged": False})
            continue

        endpoints_out: List[Dict[str, Any]] = []
        reasons: List[Dict[str, str]] = []
        flagged = False

        for node_name, stats in ((a_name, a_stats), (z_name, z_stats)):
            pred = predictions_by_node.get(node_name) or {}
            stat_rows: List[Dict[str, Any]] = []

            live_rssi = stats.get("rssi") if stats else None
            live_lfm = stats.get("fade_margin") if stats else None
            live_eirp = stats.get("eirp") if stats else None

            pred_rssi = pred.get("predicted_rssi")
            pred_lfm = pred.get("predicted_fade_margin")
            pred_eirp = pred.get("predicted_eirp")

            rssi_breached = False
            lfm_breached = False

            if live_rssi is not None and pred_rssi is not None:
                gap = pred_rssi - live_rssi
                rssi_breached = gap > THRESHOLDS["rssi_gap"]
                stat_rows.append({
                    "metric": "RSSI",
                    "live": f"{live_rssi} dBm",
                    "predicted": f"{pred_rssi} dBm",
                    "gap": f"{round(gap, 1)} dB" if rssi_breached else None,
                    "breached": rssi_breached,
                })
                if rssi_breached:
                    reasons.append({
                        "metric": "RSSI Gap",
                        "value": f"{round(gap, 1)} dB",
                        "threshold": f"{int(THRESHOLDS['rssi_gap'])} dB",
                    })

            if live_lfm is not None and pred_lfm is not None:
                gap = pred_lfm - live_lfm
                lfm_breached = gap > THRESHOLDS["fade_margin_gap"]
                stat_rows.append({
                    "metric": "LFM",
                    "live": f"{live_lfm} dB",
                    "predicted": f"{round(pred_lfm, 2)} dB",
                    "gap": f"{round(gap, 1)} dB" if lfm_breached else None,
                    "breached": lfm_breached,
                })
                if lfm_breached:
                    reasons.append({
                        "metric": "LFM Gap",
                        "value": f"{round(gap, 1)} dB",
                        "threshold": f"{int(THRESHOLDS['fade_margin_gap'])} dB",
                    })

            if live_eirp is not None and pred_eirp is not None:
                stat_rows.append({
                    "metric": "EIRP",
                    "live": f"{live_eirp} dBm",
                    "predicted": f"{round(pred_eirp, 2)} dBm",
                    "gap": None,
                    "breached": False,
                })

            endpoints_out.append({"node": node_name, "stats": stat_rows})
            if rssi_breached or lfm_breached:
                flagged = True

        link_map_lines.append({"name": link_name, "nodeA": a_name, "nodeB": z_name, "flagged": flagged})

        if flagged:
            seen = set()
            unique_reasons: List[Dict[str, str]] = []
            for r in reasons:
                key = (r["metric"], r["value"], r["threshold"])
                if key in seen:
                    continue
                seen.add(key)
                unique_reasons.append(r)

            reason_kinds = {r["metric"] for r in unique_reasons}
            rec_parts: List[str] = []
            if "LFM Gap" in reason_kinds:
                rec_parts.append(RECOMMENDATIONS["fade_margin_gap"])
            if "RSSI Gap" in reason_kinds:
                rec_parts.append(RECOMMENDATIONS["rssi_gap"])
            recommendation = " ".join(rec_parts) or RECOMMENDATIONS["fade_margin_gap"]

            flagged_links.append({
                "name": link_name,
                "reasons": unique_reasons,
                "recommendation": recommendation,
                "meta": {
                    "distance": _fmt_distance(distance_m),
                    "modelA": _hw_model(a_node.get("hardware_version")),
                    "modelB": _hw_model(z_node.get("hardware_version")),
                },
                "endpoints": endpoints_out,
            })

        update_progress(run_id, idx + 1, items_total, link_name, flagged)

    # If every LP call failed, the "clean" result is misleading — surface it as a failure.
    if lp_attempts > 0 and lp_failures == lp_attempts:
        raise RuntimeError(
            f"All {lp_failures} Link Planner calls failed (last error: {lp_last_error}). "
            "Check LINKPLANNER_API_KEY and LINKPLANNER_URL in backend/.env and the backend log."
        )
    if lp_attempts > 0 and lp_failures > 0:
        log.warning("Antenna check: %d of %d Link Planner calls failed", lp_failures, lp_attempts)
    if stats_miss_count > 0:
        log.warning(
            "Antenna check: %d of %d wireless links had no matching stats row "
            "— gap comparisons were skipped for those links",
            stats_miss_count, len(wireless),
        )

    # ---------- Step 4: build map payload ----------
    all_nodes_out: List[Dict[str, Any]] = []
    for d in devices:
        coords = _coords(d, site_by_name)
        if coords is None:
            continue
        lat, lng, _alt = coords
        all_nodes_out.append({
            "name": d.get("name"),
            "type": _node_type(d),
            "model": _hw_model(d.get("hardware_version")),
            "lat": lat,
            "lng": lng,
        })

    flagged_names = {fl["name"] for fl in flagged_links}
    all_links_out: List[Dict[str, Any]] = []
    for l in links:
        all_links_out.append({
            "name": l.get("name"),
            "nodeA": l.get("a_node_name"),
            "nodeB": l.get("z_node_name"),
            "flagged": l.get("name") in flagged_names,
        })

    return {
        "totalLinks": len(wireless),
        "flaggedLinks": flagged_links,
        "allNodes": all_nodes_out,
        "allLinks": all_links_out,
    }


def _empty_result() -> Dict[str, Any]:
    return {"totalLinks": 0, "flaggedLinks": [], "allNodes": [], "allLinks": []}
