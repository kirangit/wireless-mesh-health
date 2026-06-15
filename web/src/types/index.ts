export interface Network {
  id: string
  name: string
}

export interface CheckDefinition {
  id: string
  name: string
  est: number
  estLabel?: string | null
  lp: boolean
  api: string
  enabled: boolean
}

export interface SessionResponse {
  sessionId: string
  instanceUrl: string
  expiresAt: number
}

export interface RunStatus {
  runId: string
  checkId: string
  networkName: string
  status: 'running' | 'completed' | 'cancelled' | 'failed'
  itemsCompleted: number
  itemsTotal: number
  currentItem: string | null
  elapsedSeconds: number
  flaggedCount: number
  log: { name: string; flagged: boolean }[]
  rateLimitWaiting: boolean
  rateLimitWaitSeconds: number
  error: string | null
}

export interface RunResults<T = unknown> {
  runId: string
  checkId: string
  networkId: string
  networkName: string
  completedAt: string
  result: T
}

// ---------- sw_version ----------

export interface MismatchedNode {
  name: string
  version: string
  kind: 'higher' | 'lower' | 'non_standard'
}

export interface NodeGroup {
  type: 'POP' | 'DN' | 'CN'
  total: number
  mismatched: number
  nodes: MismatchedNode[]
}

export interface SwVersionResult {
  controllerVersion: string
  totalNodes: number
  groups: NodeGroup[]
}

// ---------- antenna_misalign ----------

export interface Reason {
  metric: 'LFM Gap' | 'RSSI Gap'
  value: string
  threshold: string
}

export interface StatRow {
  metric: 'RSSI' | 'LFM' | 'EIRP'
  live: string
  predicted: string
  gap: string | null
  breached: boolean
}

export interface Endpoint {
  node: string
  stats: StatRow[]
}

export interface LinkMeta {
  distance: string
  modelA: string
  modelB: string
}

export interface FlaggedLink {
  name: string
  reasons: Reason[]
  recommendation: string
  meta: LinkMeta
  endpoints: Endpoint[]
}

export interface NodeMapMarker {
  name: string
  type: 'POP' | 'DN' | 'CN'
  model: string
  lat: number
  lng: number
}

export interface LinkMapLine {
  name: string
  nodeA: string
  nodeB: string
  flagged: boolean
}

export interface AntennaResult {
  totalLinks: number
  flaggedLinks: FlaggedLink[]
  allNodes: NodeMapMarker[]
  allLinks: LinkMapLine[]
}

// ---------- rf_reflection ----------

export interface RfReflectionDirection {
  label: string
  reportingNode: string
  platform: string
  threshold: string
  rxAzimuth: string
  txAzimuth: string
  azDiff: string
}

export interface RfReflectionFlaggedLink {
  name: string
  recommendation: string
  directions: RfReflectionDirection[]
  meta: { modelA: string; modelB: string }
}

export interface RfReflectionResult {
  totalLinks: number
  flaggedLinks: RfReflectionFlaggedLink[]
  allNodes: NodeMapMarker[]
  allLinks: LinkMapLine[]
}

// ---------- ystreet_sat ----------

export interface YStreetLink {
  remoteDn: string
  linkName: string
}

export interface YStreetAnomaly {
  dn: string
  sector: string
  uniquePeers: string[]
  links: YStreetLink[]
}

export interface YStreetResult {
  totalDns: number
  affectedDns: number
  anomalies: YStreetAnomaly[]
  allNodes: NodeMapMarker[]
  allLinks: LinkMapLine[]
  recommendation: string
  explanation: string
}

// ---------- signal_fluct ----------

export interface SignalFluctDirection {
  direction: string
  samples: number
  minRssi: number
  maxRssi: number
  p2pRssi: number
  rssiSpikes: number
  minSnr: number
  maxSnr: number
  p2pSnr: number
  snrSpikes: number
  issues: string[]
  breached: boolean
}

export interface SignalFluctFlaggedLink {
  name: string
  endpoints: SignalFluctDirection[]
  meta: { modelA: string; modelB: string }
}

export interface SignalFluctResult {
  totalLinks: number
  flaggedLinks: SignalFluctFlaggedLink[]
  allNodes: NodeMapMarker[]
  allLinks: LinkMapLine[]
}

// ---------- recv_sat ----------

export interface RecvSatDirection {
  direction: string
  rssi: number
}

export interface RecvSatFlaggedLink {
  name: string
  distance: string
  modelA: string
  modelB: string
  directions: RecvSatDirection[]
}

export interface RecvSatResult {
  totalLinks: number
  flaggedLinks: RecvSatFlaggedLink[]
  allNodes: NodeMapMarker[]
  allLinks: LinkMapLine[]
  explanation: string
  recommendation: string
}

// ---------- multipop_adj ----------

export interface MultiPopIfaceMismatch {
  popNode: string
  popIface: string
  openrIfacePrefixes: string[]
}

export interface MultiPopMissing {
  popNode: string
  missingNeighbors: string[]
}

export interface MultiPopResult {
  status: 'ok' | 'skipped' | 'iface_mismatch' | 'missing_adjacencies'
  popCount: number
  message: string
  ifaceMismatches: MultiPopIfaceMismatch[]
  missing: MultiPopMissing[]
  recommendation: string | null
  allNodes: NodeMapMarker[]
  allLinks: LinkMapLine[]
}
