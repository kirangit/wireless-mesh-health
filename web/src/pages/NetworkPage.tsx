import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { Shell } from '../components/shell/Shell'
import { useApp } from '../context/AppContext'
import { getNetworks } from '../services/api'

const MUTE_PATTERNS = [/\(Build\)/i, /\(New\)/i, /\(Pilot\)/i, /\(BUILD\)/i]

function isMuted(name: string) {
  return MUTE_PATTERNS.some((p) => p.test(name))
}

export function NetworkPage() {
  const { sessionId, setNetwork, networkId, networkName } = useApp()
  const navigate = useNavigate()
  const [filter, setFilter] = useState('')

  const { data: rawNetworks, isLoading, isError, error } = useQuery({
    queryKey: ['networks', sessionId],
    queryFn: () => getNetworks(sessionId!),
    enabled: !!sessionId,
  })

  // Dedupe by id (and fall back to name when id is missing). cnMaestro occasionally
  // returns the same network on multiple pages under multi-account setups.
  const networks = useMemo(() => {
    if (!rawNetworks) return []
    const seen = new Set<string>()
    const out: typeof rawNetworks = []
    for (const n of rawNetworks) {
      if (!n || typeof n.name !== 'string') continue
      const key = n.id ? `id:${n.id}` : `name:${n.name}`
      if (seen.has(key)) continue
      seen.add(key)
      out.push(n)
    }
    return out
  }, [rawNetworks])

  const filtered = useMemo(() => {
    const q = filter.toLowerCase().trim()
    if (!q) return networks
    return networks.filter((n) => (n.name || '').toLowerCase().includes(q))
  }, [networks, filter])

  const total = networks.length
  const showSearch = total > 10

  const selected = networkId && networkName ? { id: networkId, name: networkName } : null

  const actionBar = (
    <>
      <div className="flex flex-1 items-center gap-2">
        <span className="text-[11px] text-text-hint">Selected:</span>
        {selected ? (
          <span className="inline-flex items-center gap-[6px] rounded-full border border-[#93c5fd] bg-[#dbeafe] px-[10px] py-1 text-xs font-medium text-[#1a4fd8]">
            {selected.name}
            <button
              onClick={() => setNetwork(null)}
              className="cursor-pointer text-[13px] opacity-60 hover:opacity-100"
              aria-label="clear selection"
            >
              ✕
            </button>
          </span>
        ) : (
          <span className="text-xs italic text-text-hint">none</span>
        )}
      </div>
      <button
        className="btn-primary"
        disabled={!selected}
        onClick={() => navigate('/checks')}
      >
        Continue →
      </button>
    </>
  )

  return (
    <Shell step={2} actionBar={actionBar}>
      <div className="mb-1 text-base font-semibold">Select network</div>
      <div className="mb-4 text-xs text-text-muted">Choose the E2E network to run health checks on</div>

      {isLoading && <div className="py-8 text-center text-sm text-text-muted">Loading networks…</div>}
      {isError && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {(error as Error).message || 'Failed to load networks'}
        </div>
      )}

      {!isLoading && !isError && networks && (
        <>
          {showSearch && (
            <div className="relative mb-3">
              <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-text-hint">⌕</span>
              <input
                className="input pl-9 pr-14"
                placeholder="Filter networks..."
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
              <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[10px] text-text-hint">
                {filter ? `${filtered.length} of ${total}` : `${total} networks`}
              </span>
            </div>
          )}

          <div className="mb-4 flex max-h-[240px] flex-wrap gap-[6px] overflow-y-auto p-[2px]">
            {filtered.length === 0 ? (
              <div className="w-full py-5 text-center text-xs text-text-hint">No networks match your search</div>
            ) : (
              filtered.map((n, i) => {
                // Require both sides to have a real id — otherwise missing-id networks
                // would all match each other and light up together.
                const sel = !!selected?.id && !!n.id && selected.id === n.id
                const muted = isMuted(n.name)
                const key = n.id ? `id:${n.id}` : `name:${n.name}:${i}`
                return (
                  <button
                    key={key}
                    onClick={() => setNetwork(sel ? null : { id: n.id, name: n.name })}
                    className={
                      'select-none rounded-full border px-3 py-[6px] text-xs transition ' +
                      (sel
                        ? 'border-accent bg-accent font-medium text-white'
                        : 'border-border bg-white text-text-primary hover:border-accent hover:bg-[#f0f6ff] hover:text-accent') +
                      (muted && !sel ? ' opacity-50' : '')
                    }
                  >
                    {n.name}
                  </button>
                )
              })
            )}
          </div>

          <div className="h-px bg-border" />
        </>
      )}
    </Shell>
  )
}
