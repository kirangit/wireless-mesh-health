import asyncio
import logging
import time
from typing import Awaitable, Callable, Dict

from ..store import run_store


log = logging.getLogger("cnwavehealth.runner")


CheckFn = Callable[[str, str, str], Awaitable[Dict]]

# populated below after imports to avoid cycles
CHECK_MAP: Dict[str, CheckFn] = {}


async def execute_check(run_id: str, session_id: str, network_id: str, check_id: str) -> None:
    run = run_store.get(run_id)
    if run is None:
        return
    try:
        fn = CHECK_MAP.get(check_id)
        if fn is None:
            raise NotImplementedError(f"check '{check_id}' not implemented")
        result = await fn(run_id, session_id, network_id)
        if run["cancelled"]:
            run["status"] = "cancelled"
        else:
            run["status"] = "completed"
            run["result"] = result
    except asyncio.CancelledError:
        run["status"] = "cancelled"
        raise
    except Exception as e:  # noqa: BLE001
        log.exception("check %s failed for run %s", check_id, run_id)
        run["status"] = "failed"
        run["error"] = str(e)
    finally:
        run["completedAt"] = time.time()


def register_checks() -> None:
    from .sw_version import run_sw_version
    from .antenna_misalign import run_antenna_misalign
    from .rf_reflection import run_rf_reflection
    from .ystreet_sat import run_ystreet_sat
    from .signal_fluct import run_signal_fluct
    from .recv_sat import run_recv_sat
    from .multipop_adj import run_multipop_adj

    CHECK_MAP["sw_version"] = run_sw_version
    CHECK_MAP["antenna_misalign"] = run_antenna_misalign
    CHECK_MAP["rf_reflection"] = run_rf_reflection
    CHECK_MAP["ystreet_sat"] = run_ystreet_sat
    CHECK_MAP["signal_fluct"] = run_signal_fluct
    CHECK_MAP["recv_sat"] = run_recv_sat
    CHECK_MAP["multipop_adj"] = run_multipop_adj
