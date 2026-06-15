import { createContext, ReactNode, useContext, useEffect, useMemo, useState } from 'react'
import { SESSION_EXPIRED_EVENT, validateSession } from '../services/api'

interface AppSession {
  sessionId: string | null
  instanceUrl: string | null
  expiresAt: number | null
  networkId: string | null
  networkName: string | null
  selectedChecks: string[]
  runIds: Record<string, string>
  results: Record<string, unknown>
}

interface AppContextValue extends AppSession {
  setSession: (s: { sessionId: string; instanceUrl: string; expiresAt: number }) => void
  clearSession: () => void
  setNetwork: (n: { id: string; name: string } | null) => void
  setSelectedChecks: (ids: string[]) => void
  recordRunId: (checkId: string, runId: string) => void
  recordResult: (checkId: string, result: unknown) => void
}

const initialState: AppSession = {
  sessionId: null,
  instanceUrl: null,
  expiresAt: null,
  networkId: null,
  networkName: null,
  selectedChecks: [],
  runIds: {},
  results: {},
}

const AppContext = createContext<AppContextValue | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppSession>(initialState)

  useEffect(() => {
    const handler = () => setState(initialState)
    window.addEventListener(SESSION_EXPIRED_EVENT, handler)
    // Revalidate the session when the tab regains focus. If the idle-TTL
    // purged the session while the tab was in the background, the 401
    // response triggers the same listener and we fall back to auth.
    const onVisible = async () => {
      if (document.visibilityState !== 'visible') return
      const sid = state.sessionId
      if (!sid) return
      try {
        await validateSession(sid)
      } catch {
        // interceptor will have dispatched SESSION_EXPIRED_EVENT on a 401
      }
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      window.removeEventListener(SESSION_EXPIRED_EVENT, handler)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [state.sessionId])

  const value = useMemo<AppContextValue>(
    () => ({
      ...state,
      setSession: (s) =>
        setState((prev) => ({
          ...prev,
          sessionId: s.sessionId,
          instanceUrl: s.instanceUrl,
          expiresAt: s.expiresAt,
        })),
      clearSession: () => setState(initialState),
      setNetwork: (n) =>
        setState((prev) => ({
          ...prev,
          networkId: n ? n.id : null,
          networkName: n ? n.name : null,
          selectedChecks: [],
          runIds: {},
          results: {},
        })),
      setSelectedChecks: (ids) =>
        setState((prev) => ({ ...prev, selectedChecks: ids, runIds: {}, results: {} })),
      recordRunId: (checkId, runId) =>
        setState((prev) => ({ ...prev, runIds: { ...prev.runIds, [checkId]: runId } })),
      recordResult: (checkId, result) =>
        setState((prev) => ({ ...prev, results: { ...prev.results, [checkId]: result } })),
    }),
    [state],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used inside AppProvider')
  return ctx
}
