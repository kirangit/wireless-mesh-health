"""
Multi-PoP adjacency check.

Ports `detect_multipop_issues` from referenceCode/anamoly.py.

Validates that every PoP in a connected-PoPs network has OpenR adjacency with
every other PoP, using the cnMaestro remote-command API (cmd 20 =
SHOW_OPENR_ADJACENCIES).

Rate-limit strategy (these calls are the heaviest in the app):
  * POST /remote_command counts against the POST bucket (tightest tier: 3/min).
  * Polling GET on the same endpoint counts against the GET bucket.
  * Worker pool of min(3, num_pops) processes PoPs in parallel. Rate-limit
    compliance is still global — every call goes through `bucket.acquire()`.
"""

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional

from ..rate_limit import TokenBucket, buckets_from_device_count, call_with_retry
from ..services.cnmaestro import (
    get_controller_config,
    get_devices_page,
    get_links_page,
    get_node_overrides,
    get_remote_command_status,
    get_sites_page,
    post_remote_command,
    wireless_mac_to_node_mac,
)
from ..store import (
    record_item_done,
    run_store,
    set_current_item,
    set_rate_limit_wait,
    update_progress,  # used for pre-worker progress initialization
)
from ..token_refresh import ensure_fresh_token
from .antenna_misalign import _coords, _hw_model, _node_type


log = logging.getLogger("cnwavehealth.multipop")

REMOTE_CMD_SHOW_OPENR_ADJACENCIES = 20

POLL_MIN_INTERVAL_SEC = 2.0
POLL_MAX_ATTEMPTS = 20
WORKER_CONCURRENCY = 1   # sequential per-PoP: friendliest to the 3 POST/min budget

RECOMMENDATION_MISSING = (
    "Ensure all PoPs are Layer-2 adjacent and OpenR is listening on the configured PoP interface "
    "(POP_IFACE). Upstream switches must transparently bridge VLANs, allow IPv6 link-local "
    "multicast, and support a minimum MTU of 2000 bytes to enable OpenR adjacency."
)
RECOMMENDATION_IFACE_MISMATCH = (
    "Configure the Multi-PoP / Relay Port Interface setting so OpenR includes the POP_IFACE in "
    "its OPENR_IFACE_PREFIXES list."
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


def _parse_openr_neighbors(output: str, mac_to_name: Dict[str, str]) -> List[Dict[str, Any]]:
    """
    OpenR output lines look like:
        node-XX.XX.XX.XX.XX.XX  br0.70  br0.70
    Extract MAC (convert to colon form), map to a known node name if possible.
    """
    neighbors: List[Dict[str, Any]] = []
    for line in (output or "").strip().splitlines():
        m = re.match(r"node-([0-9a-fA-F.]+)\s+(\S+)\s+(\S+)", line)
        if not m:
            continue
        mac = m.group(1).replace(".", ":").upper()
        name = mac_to_name.get(mac, mac)
        neighbors.append({
            "name": name,
            "local_intf": m.group(2),
            "remote_intf": m.group(3),
        })
    return neighbors


class _RemoteCommandResult:
    """Small sentinel container for the three possible outcomes of the remote command."""
    def __init__(self, data: Optional[str], unsupported: bool = False, error: Optional[str] = None):
        self.data = data
        self.unsupported = unsupported
        self.error = error

    @staticmethod
    def ok(data: str) -> "_RemoteCommandResult":
        return _RemoteCommandResult(data)

    @staticmethod
    def unsupported_path() -> "_RemoteCommandResult":
        return _RemoteCommandResult(None, unsupported=True)

    @staticmethod
    def failed(message: str) -> "_RemoteCommandResult":
        return _RemoteCommandResult(None, error=message)


async def _run_remote_command(
    redirect_url: str,
    token: str,
    node_mac: str,
    cmd_enum: int,
    get_bucket: TokenBucket,
    post_bucket: TokenBucket,
    run_id: str,
) -> _RemoteCommandResult:
    """
    POST the command then poll until status==completed|error or max attempts.
    Both buckets are honored.
    """
    # Fire the command. `bucket=post_bucket` makes each retry re-acquire a token,
    # so 429-triggered retries don't bypass the POST/min ceiling.
    try:
        await call_with_retry(
            lambda: post_remote_command(redirect_url, token, node_mac, cmd_enum),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
            bucket=post_bucket,
        )
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        # A 404/400 usually means the cnMaestro version doesn't expose the endpoint.
        if any(code in msg for code in ("404", "405", "400")):
            return _RemoteCommandResult.unsupported_path()
        return _RemoteCommandResult.failed(msg)

    # Poll.
    for attempt in range(POLL_MAX_ATTEMPTS):
        if attempt > 0:
            await asyncio.sleep(POLL_MIN_INTERVAL_SEC)
        try:
            resp = await call_with_retry(
                lambda: get_remote_command_status(redirect_url, token, node_mac),
                on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
                bucket=get_bucket,
            )
        except Exception as e:  # noqa: BLE001
            return _RemoteCommandResult.failed(str(e))

        message = resp.get("message")
        if not isinstance(message, dict):
            # Old cnMaestro sometimes returns {"message": "<string error>"} — treat as unsupported.
            return _RemoteCommandResult.unsupported_path()

        status = message.get("status")
        if status == "completed":
            data = message.get("data")
            if not data:
                return _RemoteCommandResult.unsupported_path()
            return _RemoteCommandResult.ok(str(data))
        if status == "error":
            return _RemoteCommandResult.failed(str(message.get("data") or message.get("message") or "error"))
        if status not in ("in-progress", None):
            return _RemoteCommandResult.failed(f"unexpected status: {status}")
        # in-progress → keep polling

    return _RemoteCommandResult.failed("timed out waiting for remote command to complete")


def _empty_skipped(message: str, pop_count: int = 0) -> Dict[str, Any]:
    return {
        "status": "skipped",
        "popCount": pop_count,
        "message": message,
        "ifaceMismatches": [],
        "missing": [],
        "recommendation": None,
        "allNodes": [],
        "allLinks": [],
    }


async def run_multipop_adj(run_id: str, session_id: str, network_id: str) -> Dict[str, Any]:
    token, redirect_url = await ensure_fresh_token(session_id)

    # ---------- bootstrap devices (rate-limit tier + node lookup + PoP detection) ----------
    first_devices_page = await call_with_retry(
        lambda: get_devices_page(redirect_url, token, network_id, 0, 100),
        on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
    )
    total_devices = int(first_devices_page["paging"]["total"])
    get_bucket, post_bucket = buckets_from_device_count(total_devices)
    await get_bucket.acquire(tokens=1)

    devices: List[Dict[str, Any]] = list(first_devices_page["data"])
    offset = int(first_devices_page["paging"].get("limit") or 100)
    limit = int(first_devices_page["paging"].get("limit") or 100)
    while offset < total_devices:
        if run_store[run_id]["cancelled"]:
            return _empty_skipped("Cancelled.")
        await get_bucket.acquire()
        page = await call_with_retry(
            lambda off=offset, lim=limit: get_devices_page(redirect_url, token, network_id, off, lim),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )
        devices.extend(page["data"])
        offset += int(page["paging"].get("limit") or limit)

    # ---------- PoP detection ----------
    # cnMaestro 6.0.0+ uses `is_pop` (snake_case). Older firmware used `isPop`.
    # We accept both plus mode-based variants so we're resilient across versions.
    def _is_pop(device: Dict[str, Any]) -> bool:
        if device.get("is_pop") is True:
            return True
        raw = device.get("isPop")
        if raw is True:
            return True
        if isinstance(raw, str) and raw.lower() == "true":
            return True
        mode = device.get("mode")
        if isinstance(mode, str) and mode.upper() in ("POP", "POP DN", "POP_DN"):
            return True
        return False

    pops_by_flag = {d["name"] for d in devices if _is_pop(d)}

    # Fallback signal: any node whose override has a non-empty popParams.POP_ADDR.
    # Fetching overrides once here also serves the iface-mismatch check below.
    await get_bucket.acquire()
    try:
        overrides = await call_with_retry(
            lambda: get_node_overrides(redirect_url, token, network_id),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )
    except Exception as e:  # noqa: BLE001
        log.warning("node overrides fetch failed: %s", e)
        overrides = {}

    # Some cnMaestro versions wrap the response in {"data": {...}}. Unwrap.
    if isinstance(overrides, dict) and "data" in overrides and isinstance(overrides["data"], dict):
        overrides = overrides["data"]

    pops_by_override: set = set()
    if isinstance(overrides, dict):
        for name, cfg in overrides.items():
            pop_addr = ((cfg or {}).get("popParams") or {}).get("POP_ADDR")
            if isinstance(pop_addr, str) and pop_addr.strip():
                pops_by_override.add(name)

    pop_names_set = pops_by_flag | pops_by_override
    pops = [d for d in devices if d.get("name") in pop_names_set]
    pop_names = [p["name"] for p in pops]
    pop_count = len(pops)

    # Separate online from offline — remote commands on offline nodes always fail,
    # and an offline PoP can't realistically be anyone's OpenR neighbour. Skip them
    # entirely from the verification loop and the expected-peers set.
    online_pops = [p for p in pops if p.get("online") is True]
    offline_pop_names = sorted(p["name"] for p in pops if p.get("online") is not True)
    online_pop_names = [p["name"] for p in online_pops]

    log.info(
        "PoP detection: total_devices=%d, by is_pop=%d, by override POP_ADDR=%d, merged=%d, online=%d, offline=%d",
        len(devices), len(pops_by_flag), len(pops_by_override),
        pop_count, len(online_pops), len(offline_pop_names),
    )

    # Build map geometry once (used in every result state).
    sites = await _paginated(
        lambda off, lim: get_sites_page(redirect_url, token, network_id, off, lim),
        get_bucket, run_id,
    )
    site_by_name = {s["name"]: s for s in sites}
    links = await _paginated(
        lambda off, lim: get_links_page(redirect_url, token, network_id, off, lim),
        get_bucket, run_id,
    )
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
        {"name": l.get("name"), "nodeA": l.get("a_node_name"),
         "nodeB": l.get("z_node_name"), "flagged": False}
        for l in links
    ]

    # Progress tracks only the PoPs we actually hit remote commands against.
    items_total = max(len(online_pops), 1)
    update_progress(run_id, 0, items_total, None, None)

    # ---------- early-exit: too few PoPs to validate anything ----------
    if pop_count < 2:
        return {
            "status": "ok",
            "popCount": pop_count,
            "message": "Fewer than 2 PoP nodes in this network — no OpenR adjacency validation required.",
            "ifaceMismatches": [],
            "missing": [],
            "recommendation": None,
            "allNodes": all_nodes_out,
            "allLinks": all_links_out,
        }

    # ---------- controller config: unconnected PoPs (static config, applies to all) ----------
    await get_bucket.acquire()
    try:
        config = await call_with_retry(
            lambda: get_controller_config(redirect_url, token, network_id),
            on_wait=lambda s: set_rate_limit_wait(run_id, s > 0, s),
        )
    except Exception as e:  # noqa: BLE001
        log.warning("controller config fetch failed: %s", e)
        config = {}

    flags = (config.get("flags") or {}) if isinstance(config, dict) else {}
    broadcast_flag = str(flags.get("enable_pop_prefix_broadcast", "false")).lower() == "true"
    if broadcast_flag:
        return {
            "status": "skipped",
            "popCount": pop_count,
            "message": (
                "Network is configured for unconnected PoPs "
                "(POP prefix broadcast enabled). No adjacency validation required."
            ),
            "ifaceMismatches": [],
            "missing": [],
            "recommendation": None,
            "allNodes": all_nodes_out,
            "allLinks": all_links_out,
        }

    # ---------- interface check — static config, applies to all PoPs (online + offline) ----------
    iface_mismatches: List[Dict[str, Any]] = []
    if isinstance(overrides, dict):
        for pop_name in pop_names:
            ovr = overrides.get(pop_name) or {}
            pop_iface = ((ovr.get("popParams") or {}).get("POP_IFACE"))
            prefixes = ((ovr.get("envParams") or {}).get("OPENR_IFACE_PREFIXES")) or ""
            if not pop_iface or not prefixes:
                continue
            allowed = [p.strip() for p in prefixes.split(",") if p.strip()]
            if pop_iface not in allowed:
                iface_mismatches.append({
                    "popNode": pop_name,
                    "popIface": pop_iface,
                    "openrIfacePrefixes": allowed,
                })

    if iface_mismatches:
        return {
            "status": "iface_mismatch",
            "popCount": pop_count,
            "message": (
                f"{len(iface_mismatches)} PoP{'s' if len(iface_mismatches) > 1 else ''} "
                "not listening on POP_IFACE for OpenR."
            ),
            "ifaceMismatches": iface_mismatches,
            "missing": [],
            "recommendation": RECOMMENDATION_IFACE_MISMATCH,
            "allNodes": all_nodes_out,
            "allLinks": all_links_out,
        }

    # ---------- now gate remote-command verification on online count ----------
    if len(online_pops) < 2:
        offline_msg = (
            f" ({len(offline_pop_names)} PoP{'s' if len(offline_pop_names) > 1 else ''} offline: "
            f"{', '.join(offline_pop_names)})"
            if offline_pop_names else ""
        )
        return {
            "status": "skipped",
            "popCount": pop_count,
            "message": (
                f"Configuration checks passed, but fewer than 2 PoPs are online — OpenR adjacency "
                f"cannot be verified{offline_msg}."
            ),
            "ifaceMismatches": [],
            "missing": [],
            "recommendation": None,
            "allNodes": all_nodes_out,
            "allLinks": all_links_out,
        }

    # ---------- remote command per PoP ----------
    # Map for OpenR output -> node name. Node MACs (not wireless) are what OpenR reports.
    mac_to_name = {
        (d["mac"] or "").upper(): d["name"]
        for d in devices
        if d.get("mac") and d.get("name")
    }

    adjacency_map: Dict[str, Optional[set]] = {}  # pop_name -> set of peer names, or None if failed
    unsupported_count = 0
    failed_pops: List[str] = []     # pops whose command didn't complete successfully
    processed = 0

    queue: asyncio.Queue = asyncio.Queue()
    for pop in online_pops:
        queue.put_nowait(pop)

    async def worker() -> None:
        nonlocal processed, unsupported_count
        while True:
            try:
                pop = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            if run_store[run_id]["cancelled"]:
                return

            pop_name = pop["name"]
            # Tell the UI we're actively working on this pop (not last-completed).
            set_current_item(run_id, pop_name)

            pop_mac = pop.get("mac")
            node_mac = wireless_mac_to_node_mac(pop_mac) if pop_mac else None

            if not node_mac:
                adjacency_map[pop_name] = None
                failed_pops.append(pop_name)
                processed += 1
                record_item_done(run_id, processed, items_total, pop_name, True)
                continue

            rc = await _run_remote_command(
                redirect_url, token, node_mac, REMOTE_CMD_SHOW_OPENR_ADJACENCIES,
                get_bucket, post_bucket, run_id,
            )

            if rc.unsupported:
                unsupported_count += 1
                adjacency_map[pop_name] = None
                failed_pops.append(pop_name)
            elif rc.error:
                log.warning("multipop remote command failed for %s: %s", pop_name, rc.error)
                adjacency_map[pop_name] = None
                failed_pops.append(pop_name)
            else:
                neighbors = _parse_openr_neighbors(rc.data or "", mac_to_name)
                valid = {
                    n["name"]
                    for n in neighbors
                    if re.fullmatch(r"br0(\.\d+)?", n["local_intf"])
                }
                adjacency_map[pop_name] = valid
                log.info(
                    "remote command OK for %s: %d raw neighbours, %d valid on br0/br0.VLAN: %s",
                    pop_name, len(neighbors), len(valid), sorted(valid),
                )

            processed += 1
            # flagged log entry if the remote command failed for this PoP.
            flagged_progress = adjacency_map[pop_name] is None
            record_item_done(run_id, processed, items_total, pop_name, flagged_progress)

    n_workers = min(WORKER_CONCURRENCY, pop_count)
    workers = [asyncio.create_task(worker()) for _ in range(n_workers)]
    await asyncio.gather(*workers, return_exceptions=True)

    # All workers done — clear "currently processing" so the UI doesn't show a stale value.
    set_current_item(run_id, None)

    # If cnMaestro doesn't expose the remote-command path at all, every online PoP will be unsupported.
    if unsupported_count > 0 and unsupported_count == len(online_pops):
        return {
            "status": "skipped",
            "popCount": pop_count,
            "message": "This cnMaestro version does not support remote debug commands; OpenR adjacency cannot be verified.",
            "ifaceMismatches": [],
            "missing": [],
            "recommendation": None,
            "allNodes": all_nodes_out,
            "allLinks": all_links_out,
        }

    # ---------- compute missing adjacencies ----------
    # Expected peers for any online PoP = the set of OTHER ONLINE PoPs.
    # Offline PoPs are excluded from expectations since they can't realistically peer.
    online_set = set(online_pop_names)
    missing_entries: List[Dict[str, Any]] = []
    for pop_name in online_pop_names:
        seen = adjacency_map.get(pop_name)
        if seen is None:
            continue  # remote command couldn't run for this PoP — skip rather than guess
        expected = online_set - {pop_name}
        gap = expected - seen
        if gap:
            missing_entries.append({
                "popNode": pop_name,
                "missingNeighbors": sorted(gap),
            })

    # Build a neat summary of online/offline/failed split.
    def _offline_suffix() -> str:
        if not offline_pop_names:
            return ""
        return (
            f" {len(offline_pop_names)} PoP{'s' if len(offline_pop_names) > 1 else ''} offline "
            f"({', '.join(offline_pop_names)})."
        )

    verified_count = len(online_pops) - len(failed_pops)
    partial_verified = len(failed_pops) > 0

    if not missing_entries:
        if partial_verified:
            return {
                "status": "ok",
                "popCount": pop_count,
                "message": (
                    f"{verified_count} of {len(online_pops)} online PoPs verified as OpenR neighbors of each other. "
                    f"Could not verify {', '.join(failed_pops)} (remote command failed)."
                    + _offline_suffix()
                ),
                "ifaceMismatches": [],
                "missing": [],
                "recommendation": None,
                "allNodes": all_nodes_out,
                "allLinks": all_links_out,
            }
        return {
            "status": "ok",
            "popCount": pop_count,
            "message": (
                (f"All {len(online_pops)} online PoPs are OpenR neighbors of each other."
                 if offline_pop_names else
                 f"All {pop_count} PoPs are OpenR neighbors of each other.")
                + _offline_suffix()
            ),
            "ifaceMismatches": [],
            "missing": [],
            "recommendation": None,
            "allNodes": all_nodes_out,
            "allLinks": all_links_out,
        }

    return {
        "status": "missing_adjacencies",
        "popCount": pop_count,
        "message": (
            f"{len(missing_entries)} online PoP{'s' if len(missing_entries) > 1 else ''} "
            "missing expected OpenR adjacencies."
            + _offline_suffix()
        ),
        "ifaceMismatches": [],
        "missing": missing_entries,
        "recommendation": RECOMMENDATION_MISSING,
        "allNodes": all_nodes_out,
        "allLinks": all_links_out,
    }
