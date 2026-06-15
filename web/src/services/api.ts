import axios from 'axios'
import type {
  CheckDefinition,
  Network,
  RunResults,
  RunStatus,
  SessionResponse,
} from '../types'

const BASE = (import.meta.env.VITE_API_URL as string) || 'http://localhost:8000'

export const SESSION_EXPIRED_EVENT = 'cnwh:session-expired'

const client = axios.create({ baseURL: BASE, timeout: 30000 })

// Any 401 from the backend means the session is gone (idle-TTL purge, max-TTL,
// or manual logout on another tab). Broadcast so the app context can reset.
client.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err?.response?.status === 401) {
      window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT))
    }
    return Promise.reject(err)
  },
)

export async function createSession(instanceUrl: string, clientId: string, clientSecret: string): Promise<SessionResponse> {
  const { data } = await client.post<SessionResponse>('/api/session', { instanceUrl, clientId, clientSecret })
  return data
}

export async function validateSession(sessionId: string): Promise<SessionResponse> {
  const { data } = await client.get<SessionResponse>('/api/session/me', { params: { sessionId } })
  return data
}

export async function logout(sessionId: string): Promise<void> {
  await client.delete(`/api/session/${sessionId}`)
}

export async function getNetworks(sessionId: string): Promise<Network[]> {
  const { data } = await client.get<{ networks: Network[] }>('/api/networks', { params: { sessionId } })
  return data.networks
}

export async function getChecks(): Promise<CheckDefinition[]> {
  const { data } = await client.get<{ checks: CheckDefinition[] }>('/api/checks')
  return data.checks
}

// Dedupe concurrent createRun calls for the same (session, network, check) tuple.
// React.StrictMode in dev double-invokes effects — without this, every check fires
// twice on the backend, doubling cnMaestro rate-limit pressure.
const _pendingRuns = new Map<string, Promise<string>>()

export async function createRun(sessionId: string, networkId: string, networkName: string, checkId: string): Promise<string> {
  const key = `${sessionId}|${networkId}|${checkId}`
  const existing = _pendingRuns.get(key)
  if (existing) return existing

  const promise = (async () => {
    const { data } = await client.post<{ runId: string }>('/api/runs', { sessionId, networkId, networkName, checkId })
    return data.runId
  })()
  _pendingRuns.set(key, promise)
  promise.finally(() => _pendingRuns.delete(key))
  return promise
}

export async function getRunStatus(runId: string, sessionId: string): Promise<RunStatus> {
  const { data } = await client.get<RunStatus>(`/api/runs/${runId}/status`, { params: { sessionId } })
  return data
}

export async function getRunResults<T = unknown>(runId: string, sessionId: string): Promise<RunResults<T>> {
  const { data } = await client.get<RunResults<T>>(`/api/runs/${runId}/results`, { params: { sessionId } })
  return data
}

export async function cancelRun(runId: string, sessionId: string): Promise<void> {
  await client.post(`/api/runs/${runId}/cancel`, { sessionId })
}
