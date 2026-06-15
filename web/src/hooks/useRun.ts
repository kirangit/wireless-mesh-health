import { useEffect, useRef, useState } from 'react'
import { getRunStatus } from '../services/api'
import type { RunStatus } from '../types'

const POLL_INTERVAL_MS = 2000

export function useRun(runId: string | null, sessionId: string | null) {
  const [status, setStatus] = useState<RunStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const stoppedRef = useRef(false)

  useEffect(() => {
    stoppedRef.current = false
    setStatus(null)
    setError(null)
    if (!runId || !sessionId) return

    let cancelled = false
    let timer: number | null = null

    async function tick() {
      if (cancelled) return
      try {
        const s = await getRunStatus(runId!, sessionId!)
        if (cancelled) return
        setStatus(s)
        if (s.status === 'running') {
          timer = window.setTimeout(tick, POLL_INTERVAL_MS)
        } else {
          stoppedRef.current = true
        }
      } catch (e) {
        if (cancelled) return
        setError((e as Error).message)
        timer = window.setTimeout(tick, POLL_INTERVAL_MS)
      }
    }
    tick()

    return () => {
      cancelled = true
      if (timer) window.clearTimeout(timer)
    }
  }, [runId, sessionId])

  return { status, error }
}
