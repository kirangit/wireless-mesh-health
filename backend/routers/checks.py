from fastapi import APIRouter

from ..models import CheckDefinition, ChecksResponse


router = APIRouter(prefix="/api/checks", tags=["checks"])


CHECK_DEFINITIONS = [
    CheckDefinition(id="sw_version",       name="Software version",     est=30, lp=False, api="cnMaestro",      enabled=True),
    CheckDefinition(id="antenna_misalign", name="Antenna misalignment", est=60, estLabel="~2s per link", lp=True, api="cnMaestro + LP", enabled=True),
    CheckDefinition(id="rf_reflection",    name="RF reflection risk",   est=15, lp=False, api="cnMaestro",      enabled=True),
    CheckDefinition(id="ystreet_sat",      name="Y-Street saturation",  est=10, lp=False, api="cnMaestro",      enabled=True),
    CheckDefinition(id="signal_fluct",     name="Signal fluctuations",  est=180, estLabel="~2s per link (4 in parallel)", lp=False, api="cnMaestro", enabled=True),
    CheckDefinition(id="recv_sat",         name="Receiver saturation",  est=10, lp=False, api="cnMaestro",      enabled=True),
    CheckDefinition(id="multipop_adj",     name="Multi-PoP adjacency",  est=30, estLabel="~30s per PoP", lp=False, api="cnMaestro", enabled=True),
]


@router.get("", response_model=ChecksResponse)
async def list_checks() -> ChecksResponse:
    return ChecksResponse(checks=CHECK_DEFINITIONS)
