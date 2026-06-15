import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Shell } from '../components/shell/Shell'
import { useApp } from '../context/AppContext'
import { useRun } from '../hooks/useRun'
import { cancelRun, createRun, getRunResults } from '../services/api'

function fmt(seconds: number): string {
  if (seconds < 60) return `${seconds}s`
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`
}

export function ProgressPage() {
  const navigate = useNavigate()
  const {
    sessionId,
    networkId,
    networkName,
    selectedChecks,
    recordRunId,
    recordResult,
    runIds,
  } = useApp()

  const [currentIndex, setCurrentIndex] = useState(0)
  const [currentRunId, setCurrentRunId] = useState<string | null>(null)
  const [startError, setStartError] = useState<string | null>(null)
  const processedRunId = useRef<string | null>(null)

  const currentCheckId = selectedChecks[currentIndex]
  const { status } = useRun(currentRunId, sessionId)

  useEffect(() => {
    if (!sessionId || !networkId || !networkName) {
      navigate('/')
      return
    }
    if (selectedChecks.length === 0) {
      navigate('/checks')
      return
    }
  }, [sessionId, networkId, networkName, selectedChecks, navigate])

  // Start current check
  useEffect(() => {
    let cancelled = false
    async function start() {
      if (!sessionId || !networkId || !networkName || !currentCheckId) return
      if (runIds[currentCheckId]) {
        if (!cancelled) setCurrentRunId(runIds[currentCheckId])
        return
      }
      try {
        const runId = await createRun(sessionId, networkId, networkName, currentCheckId)
        if (cancelled) return
        recordRunId(currentCheckId, runId)
        setCurrentRunId(runId)
      } catch (e) {
        if (cancelled) return
        setStartError((e as Error).message)
      }
    }
    setCurrentRunId(null)
    setStartError(null)
    start()
    return () => { cancelled = true }

  }, [currentCheckId, sessionId, networkId, networkName])

  // Advance when current check completes.
  // Guard against stale status (status from the previous run still visible in the first
  // render after currentIndex changes) and double-processing of the same run.
  useEffect(() => {
    if (!status || !currentCheckId || !currentRunId || !sessionId) return
    if (status.runId !== currentRunId) return
    if (processedRunId.current === currentRunId) return

    if (status.status === 'completed') {
      processedRunId.current = currentRunId
      const runIdForFetch = currentRunId
      const checkIdForStore = currentCheckId
      ;(async () => {
        try {
          const r = await getRunResults(runIdForFetch, sessionId)
          recordResult(checkIdForStore, r.result)
        } catch {
          // ignore — user can retry via /checks if needed
        }
        if (currentIndex + 1 < selectedChecks.length) {
          setCurrentIndex(currentIndex + 1)
        } else {
          navigate('/results')
        }
      })()
    }
  }, [status?.status, status?.runId, currentCheckId, currentRunId])

  async function onCancel() {
    if (currentRunId && sessionId) {
      try { await cancelRun(currentRunId, sessionId) } catch { /* swallow */ }
    }
    navigate('/checks')
  }

  const checkDisplayName = useMemo(() => {
    const map: Record<string, string> = {
      sw_version: 'Software version',
      antenna_misalign: 'Antenna misalignment',
      rf_reflection: 'RF reflection risk',
      ystreet_sat: 'Y-Street saturation',
      signal_fluct: 'Signal fluctuations',
      recv_sat: 'Receiver saturation',
      multipop_adj: 'Multi-PoP adjacency',
    }
    return currentCheckId ? map[currentCheckId] || currentCheckId : ''
  }, [currentCheckId])

  const itemsTotal = status?.itemsTotal ?? 0
  const itemsCompleted = status?.itemsCompleted ?? 0
  const pct = itemsTotal > 0 ? Math.min(100, Math.round((itemsCompleted / itemsTotal) * 100)) : 0
  const elapsed = status?.elapsedSeconds ?? 0
  const avg = itemsCompleted > 0 ? elapsed / itemsCompleted : 0
  const remaining = itemsTotal > 0 && avg > 0 ? Math.round(avg * (itemsTotal - itemsCompleted)) : 0

  const actionBar = (
    <>
      <button className="btn-secondary" onClick={onCancel}>Cancel</button>
      <div className="text-xs text-text-muted">
        Check {currentIndex + 1} of {selectedChecks.length}
      </div>
    </>
  )

  return (
    <Shell step={4} networkName={networkName} actionBar={actionBar}>
      <div className="mb-6 border-b border-border pb-4">
        <div className="mb-[3px] text-base font-semibold">{checkDisplayName}</div>
        <div className="text-xs text-text-muted">
          {networkName} · {itemsTotal === 0
            ? (status?.currentItem || 'preparing…')
            : 'analysing items sequentially'}
        </div>
      </div>

      {startError && (
        <div className="mb-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {startError}
        </div>
      )}

      <div className="mb-3 flex items-end gap-[6px]">
        <div className="font-mono text-4xl font-semibold leading-none">{itemsCompleted}</div>
        <div className="mb-[6px] text-base text-text-hint">/ {itemsTotal || '—'} items</div>
      </div>

      <div className="mb-2 h-[7px] overflow-hidden rounded border border-border bg-[#f5f5f4]">
        <div className="h-full rounded bg-accent transition-all duration-500" style={{ width: `${pct}%` }} />
      </div>

      <div className="mb-6 flex justify-between text-[11px] text-text-hint">
        <span>⏱ Elapsed: <strong className="text-text-primary">{fmt(elapsed)}</strong></span>
        <span>ETA: <strong className="text-text-primary">{remaining > 0 ? `~${fmt(remaining)}` : status?.status === 'completed' ? 'Done' : '—'}</strong></span>
      </div>

      {status?.rateLimitWaiting && status.rateLimitWaitSeconds > 0 && (
        <div className="mb-4 rounded-md border border-yellow-200 bg-yellow-50 px-3 py-2 text-xs text-yellow-800">
          ⏳ cnMaestro API rate limit hit — waiting {status.rateLimitWaitSeconds}s before continuing
        </div>
      )}

      {(status?.currentItem || status?.status === 'running') && status?.status === 'running' && (
        <div className="mb-6">
          <div className="mb-[7px] text-[10px] uppercase tracking-wider text-text-hint">
            {itemsTotal === 0 ? 'Preparing' : 'Processing now'}
          </div>
          <div className="flex items-center gap-3 rounded-lg border border-border bg-surface px-4 py-3">
            <div className="h-4 w-4 flex-shrink-0 animate-spin rounded-full border-2 border-border border-t-accent" />
            <div className="flex-1 truncate font-mono text-xs font-medium">
              {status.currentItem || 'Starting…'}
            </div>
          </div>
        </div>
      )}

      {status?.log && status.log.length > 0 && (
        <div>
          <div className="mb-[7px] text-[10px] uppercase tracking-wider text-text-hint">Completed items</div>
          <div className="flex max-h-[170px] flex-col gap-1 overflow-y-auto">
            {status.log.map((entry, i) => (
              <div key={`${entry.name}-${i}`} className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-[6px]">
                <div className={'h-2 w-2 flex-shrink-0 rounded-full ' + (entry.flagged ? 'bg-red-expander' : 'bg-[#22c55e]')} />
                <div className="flex-1 truncate font-mono text-[11px]">{entry.name}</div>
                <div className={'flex-shrink-0 text-[11px] ' + (entry.flagged ? 'text-red-expander' : 'text-green-tick')}>
                  {entry.flagged ? '⚠ flagged' : '✓ ok'}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {status?.status === 'failed' && (
        <div className="mt-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          Failed: {status.error || 'unknown error'}
        </div>
      )}
    </Shell>
  )
}
