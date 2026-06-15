import { useQuery } from '@tanstack/react-query'
import { useMemo, useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { Shell } from '../components/shell/Shell'
import { useApp } from '../context/AppContext'
import { getChecks } from '../services/api'

const ICONS: Record<string, { icon: string; bg: string; desc: string }> = {
  sw_version:       { icon: '📦', bg: '#eef2ff', desc: 'Node firmware versions compared to E2E controller' },
  antenna_misalign: { icon: '📡', bg: '#fdf4e7', desc: 'Live fade margin & RSSI vs Link Planner predictions' },
  rf_reflection:    { icon: '🔁', bg: '#fdf4e7', desc: 'RX vs TX beam azimuth mismatch beyond half-beamwidth' },
  ystreet_sat:      { icon: '⚡', bg: '#f0fdf4', desc: '2+ peer DNs on one sector (shared-path bottleneck)' },
  signal_fluct:     { icon: '📶', bg: '#eef2ff', desc: '24h RSSI/SNR peak-to-peak & spike detection per link' },
  recv_sat:         { icon: '🔴', bg: '#fef2f2', desc: 'Live RSSI above -40 dBm (receiver saturation)' },
  multipop_adj:     { icon: '🗺️', bg: '#f0fdf4', desc: 'OpenR neighbour visibility between all PoPs' },
}

export function ChecksPage() {
  const navigate = useNavigate()
  const { networkName, selectedChecks, setSelectedChecks } = useApp()
  const [selected, setSelected] = useState<Set<string>>(new Set(selectedChecks))

  const { data: checks } = useQuery({ queryKey: ['checks'], queryFn: getChecks })

  const enabledChecks = useMemo(() => (checks ?? []).filter((c) => c.enabled), [checks])

  useEffect(() => {
    // prune any selected ids no longer enabled
    const enabledIds = new Set(enabledChecks.map((c) => c.id))
    setSelected((prev) => new Set([...prev].filter((id) => enabledIds.has(id))))
  }, [enabledChecks])

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function toggleAll() {
    if (selected.size === enabledChecks.length) setSelected(new Set())
    else setSelected(new Set(enabledChecks.map((c) => c.id)))
  }

  const total = selected.size
  const selectedChecksList = useMemo(
    () => (checks ?? []).filter((c) => selected.has(c.id)),
    [checks, selected],
  )
  const estTotal = useMemo(
    () => selectedChecksList.filter((c) => !c.estLabel).reduce((s, c) => s + c.est, 0),
    [selectedChecksList],
  )
  const hasVariable = selectedChecksList.some((c) => !!c.estLabel)

  function onRun() {
    const ordered = (checks ?? []).filter((c) => selected.has(c.id)).map((c) => c.id)
    setSelectedChecks(ordered)
    navigate('/progress')
  }

  const actionBar = (
    <>
      <div className="flex flex-col gap-[2px]">
        {total === 0 ? (
          <span className="text-xs italic text-text-hint">Select checks to continue</span>
        ) : (
          <>
            <span className="text-[10px] text-text-hint">Ready to run</span>
            <span className="text-[13px] font-medium">{total} check{total > 1 ? 's' : ''} selected</span>
            <span className="text-[11px] text-text-muted">
              {estTotal > 0 ? `Estimated ~${estTotal}s` : 'Estimated time varies'}
              {hasVariable ? ' + per-link time' : ''}
            </span>
          </>
        )}
      </div>
      <div className="flex flex-shrink-0 gap-2">
        <button className="btn-secondary" onClick={() => navigate('/network')}>← Back</button>
        <button className="btn-primary" disabled={total === 0} onClick={onRun}>
          {total === 0 ? 'Run checks' : `Run ${total} check${total > 1 ? 's' : ''} →`}
        </button>
      </div>
    </>
  )

  return (
    <Shell step={3} networkName={networkName} actionBar={actionBar}>
      <div className="mb-1 text-base font-semibold">Select health checks</div>
      <div className="mb-3 text-xs text-text-muted">Choose one or more checks to run on {networkName}</div>

      <div className="mb-4 flex items-center justify-between">
        <button className="text-xs text-accent hover:underline" onClick={toggleAll} disabled={enabledChecks.length === 0}>
          {selected.size === enabledChecks.length && enabledChecks.length > 0 ? 'Deselect all' : 'Select all'}
        </button>
        <span className="text-xs text-text-hint">
          {selected.size} of {enabledChecks.length} selected
        </span>
      </div>

      <div className="mb-4 grid grid-cols-2 gap-[10px]">
        {(checks ?? []).map((c) => {
          const meta = ICONS[c.id] ?? { icon: '•', bg: '#f5f5f4', desc: '' }
          const isSel = selected.has(c.id)
          const disabled = !c.enabled
          return (
            <button
              key={c.id}
              onClick={() => !disabled && toggle(c.id)}
              className={
                'flex flex-col gap-[7px] rounded-[10px] border p-[14px] text-left transition ' +
                (disabled
                  ? 'cursor-not-allowed border-border bg-[#fafaf9] opacity-60'
                  : isSel
                  ? 'border-[1.5px] border-accent bg-[#f0f6ff]'
                  : 'border-border bg-white hover:border-[#93c5fd] hover:bg-[#f8fbff]')
              }
              title={disabled ? 'Coming in Phase 2' : c.name}
            >
              <div className="flex items-start justify-between">
                <div
                  className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg text-base"
                  style={{ background: meta.bg }}
                >
                  {meta.icon}
                </div>
                <div
                  className={
                    'flex h-[17px] w-[17px] flex-shrink-0 items-center justify-center rounded border ' +
                    (isSel ? 'border-accent bg-accent' : 'border-[#d6d3d1] bg-white')
                  }
                >
                  {isSel && <span className="text-[11px] font-semibold leading-none text-white">✓</span>}
                </div>
              </div>
              <div className={'text-[13px] font-medium leading-tight ' + (isSel ? 'text-[#1a4fd8]' : 'text-text-primary')}>
                {c.name}
              </div>
              <div className="flex-1 text-[11px] leading-snug text-text-muted">
                {disabled ? 'Coming in Phase 2' : meta.desc}
              </div>
              <div className="mt-[2px] flex items-center justify-between">
                <span
                  className={
                    'rounded border px-[7px] py-[2px] font-mono text-[10px] ' +
                    (c.lp
                      ? 'border-[#fde68a] bg-[#fdf4e7] text-[#854f0b]'
                      : 'border-border bg-[#f5f5f4] text-text-muted')
                  }
                >
                  {c.api}
                </span>
                <span className="text-[10px] text-text-hint">{c.estLabel || `~${c.est}s`}</span>
              </div>
            </button>
          )
        })}
      </div>
    </Shell>
  )
}
