from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel


# ---------- Session ----------

class CreateSessionRequest(BaseModel):
    instanceUrl: str
    clientId: str
    clientSecret: str


class SessionResponse(BaseModel):
    sessionId: str
    instanceUrl: str
    expiresAt: float  # unix seconds


# ---------- Networks ----------

class Network(BaseModel):
    id: str
    name: str


class NetworksResponse(BaseModel):
    networks: List[Network]


# ---------- Checks ----------

class CheckDefinition(BaseModel):
    id: str
    name: str
    est: int              # rough total (s), used for card display + summed estimate
    estLabel: Optional[str] = None  # if set, card shows this string instead of "~{est}s"
    lp: bool
    api: str
    enabled: bool


class ChecksResponse(BaseModel):
    checks: List[CheckDefinition]


# ---------- Runs ----------

class CreateRunRequest(BaseModel):
    sessionId: str
    networkId: str
    networkName: str
    checkId: str


class CreateRunResponse(BaseModel):
    runId: str


class LogItem(BaseModel):
    name: str
    flagged: bool


class RunStatus(BaseModel):
    runId: str
    checkId: str
    networkName: str
    status: Literal["running", "completed", "cancelled", "failed"]
    itemsCompleted: int
    itemsTotal: int
    currentItem: Optional[str] = None
    elapsedSeconds: int
    flaggedCount: int
    log: List[LogItem]
    rateLimitWaiting: bool = False
    rateLimitWaitSeconds: int = 0
    error: Optional[str] = None


class CancelRequest(BaseModel):
    sessionId: str


# ---------- sw_version result ----------

class MismatchedNode(BaseModel):
    name: str
    version: str
    kind: Literal["higher", "lower", "non_standard"]


class NodeGroup(BaseModel):
    type: Literal["POP", "DN", "CN"]
    total: int
    mismatched: int
    nodes: List[MismatchedNode]


class SwVersionResult(BaseModel):
    controllerVersion: str
    totalNodes: int
    groups: List[NodeGroup]


# ---------- antenna_misalign result ----------

class Reason(BaseModel):
    metric: Literal["LFM Gap", "RSSI Gap"]
    value: str
    threshold: str


class StatRow(BaseModel):
    metric: Literal["RSSI", "LFM", "EIRP"]
    live: str
    predicted: str
    gap: Optional[str] = None
    breached: bool


class Endpoint(BaseModel):
    node: str
    stats: List[StatRow]


class LinkMeta(BaseModel):
    distance: str
    modelA: str
    modelB: str


class FlaggedLink(BaseModel):
    name: str
    reasons: List[Reason]
    recommendation: str
    meta: LinkMeta
    endpoints: List[Endpoint]


class NodeMapMarker(BaseModel):
    name: str
    type: Literal["POP", "DN", "CN"]
    model: str
    lat: float
    lng: float


class LinkMapLine(BaseModel):
    name: str
    nodeA: str
    nodeB: str
    flagged: bool


class AntennaResult(BaseModel):
    totalLinks: int
    flaggedLinks: List[FlaggedLink]
    allNodes: List[NodeMapMarker]
    allLinks: List[LinkMapLine]


# ---------- rf_reflection result ----------

class RfReflectionDirection(BaseModel):
    label: str                 # cnMaestro direction, e.g. "DN2 to DN3"
    reportingNode: str
    platform: str              # raw hardware_version value
    threshold: str             # formatted, e.g. "6°" or "0.8°"
    rxAzimuth: str
    txAzimuth: str
    azDiff: str                # formatted, e.g. "9.8°"


class RfReflectionMeta(BaseModel):
    modelA: str
    modelB: str


class RfReflectionFlaggedLink(BaseModel):
    name: str
    recommendation: str
    directions: List[RfReflectionDirection]
    meta: RfReflectionMeta


class RfReflectionResult(BaseModel):
    totalLinks: int
    flaggedLinks: List[RfReflectionFlaggedLink]
    allNodes: List[NodeMapMarker]
    allLinks: List[LinkMapLine]


# ---------- ystreet_sat result ----------

class YStreetLink(BaseModel):
    remoteDn: str
    linkName: str


class YStreetAnomaly(BaseModel):
    dn: str
    sector: str
    uniquePeers: List[str]
    links: List[YStreetLink]


class YStreetResult(BaseModel):
    totalDns: int
    affectedDns: int
    anomalies: List[YStreetAnomaly]
    allNodes: List[NodeMapMarker]
    allLinks: List[LinkMapLine]
    recommendation: str
    explanation: str


# ---------- signal_fluct result ----------

class SignalFluctDirection(BaseModel):
    direction: str
    samples: int
    minRssi: float
    maxRssi: float
    p2pRssi: float
    rssiSpikes: int
    minSnr: float
    maxSnr: float
    p2pSnr: float
    snrSpikes: int
    issues: List[str]
    breached: bool


class SignalFluctFlaggedLink(BaseModel):
    name: str
    endpoints: List[SignalFluctDirection]
    meta: RfReflectionMeta   # reuses { modelA, modelB }


class SignalFluctResult(BaseModel):
    totalLinks: int
    flaggedLinks: List[SignalFluctFlaggedLink]
    allNodes: List[NodeMapMarker]
    allLinks: List[LinkMapLine]


# ---------- recv_sat result ----------

class RecvSatDirection(BaseModel):
    direction: str
    rssi: float


class RecvSatFlaggedLink(BaseModel):
    name: str
    distance: str
    modelA: str
    modelB: str
    directions: List[RecvSatDirection]


class RecvSatResult(BaseModel):
    totalLinks: int
    flaggedLinks: List[RecvSatFlaggedLink]
    allNodes: List[NodeMapMarker]
    allLinks: List[LinkMapLine]
    explanation: str
    recommendation: str


# ---------- multipop_adj result ----------

class MultiPopIfaceMismatch(BaseModel):
    popNode: str
    popIface: str
    openrIfacePrefixes: List[str]


class MultiPopMissing(BaseModel):
    popNode: str
    missingNeighbors: List[str]


class MultiPopResult(BaseModel):
    status: Literal["ok", "skipped", "iface_mismatch", "missing_adjacencies"]
    popCount: int
    message: str
    ifaceMismatches: List[MultiPopIfaceMismatch]
    missing: List[MultiPopMissing]
    recommendation: Optional[str]
    allNodes: List[NodeMapMarker]
    allLinks: List[LinkMapLine]


# ---------- Run results envelope ----------

class RunResults(BaseModel):
    runId: str
    checkId: str
    networkId: str
    networkName: str
    completedAt: str
    result: Dict[str, Any]
