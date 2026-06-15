import { useCallback, useMemo, useState } from 'react'
import type { RecvSatFlaggedLink, RecvSatResult } from '../../types'
import { LinkMap, LinkPopupContent } from './LinkMap'

export function RecvSatResults({
  result,
  networkName,
}: {
  result: RecvSatResult
  networkName: string
}) {
  const [tab, setTab] = useState<'list' | 'map'>('list')
  const [open, setOpen] = useState<Record<string, boolean>>({})

  const flaggedCount = result.flaggedLinks.length

  const flaggedByName = useMemo(
    () => new Map(result.flaggedLinks.map((fl) => [fl.name, fl])),
    [result.flaggedLinks],
  )

  const popupFor = useCallback(
    (name: string): LinkPopupContent | null => {
      const fl = flaggedByName.get(name)
      if (!fl) return null
      const reason =
        fl.directions.map((d) => `${d.direction}: ${d.rssi} dBm`).join(' · ') ||
        'RSSI above -40 dBm'
      return { reason, recommendation: result.explanation }
    },
    [flaggedByName, result.explanation],
  )

  return (
    <div>
      <div className="mb-[14px] text-[13px]">
        {flaggedCount === 0 ? (
          <span className="inline-flex items-center gap-2 text-text-secondary">
            <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full bg-[#dcf5e8] text-[11px] font-bold text-green-tick">
              ✓
            </span>
            <span>
              <strong className="text-text-primary">No receiver saturation detected</strong> across all
              links
            </span>
          </span>
        ) : (
          <span className="text-text-secondary">
            <strong className="text-text-primary">
              {flaggedCount} link{flaggedCount > 1 ? 's' : ''} with receiver saturation
            </strong>{' '}
            (RSSI above -40 dBm)
          </span>
        )}
      </div>

      <div className="mb-[14px] flex w-fit overflow-hidden rounded-lg border border-border">
        <button
          className={
            'px-[18px] py-2 text-xs font-medium transition ' +
            (tab === 'list' ? 'bg-white text-accent' : 'bg-surface text-text-muted')
          }
          onClick={() => setTab('list')}
        >
          List view
        </button>
        <button
          className={
            'border-l border-border px-[18px] py-2 text-xs font-medium transition ' +
            (tab === 'map' ? 'bg-white text-accent' : 'bg-surface text-text-muted')
          }
          onClick={() => setTab('map')}
        >
          Map view
        </button>
      </div>

      {tab === 'list' && (
        <div className="flex flex-col gap-[7px]">
          {flaggedCount === 0 ? (
            <div className="flex flex-col items-center gap-2 rounded-lg border border-[#bbf7d0] bg-[#f0fdf4] px-6 py-10 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-white text-2xl text-green-tick shadow-sm ring-1 ring-[#bbf7d0]">
                ✓
              </div>
              <div className="mt-1 text-[15px] font-semibold text-[#166534]">No saturated receivers</div>
              <div className="text-xs text-text-secondary">
                {result.totalLinks} wireless link{result.totalLinks === 1 ? '' : 's'} checked · all RSSI
                values at or below -40 dBm
              </div>
            </div>
          ) : (
            <>
              <div className="mb-1 rounded-md border border-border bg-surface px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
                <div className="mb-2">{result.explanation}</div>
                <pre className="whitespace-pre-wrap font-sans text-[11px] leading-snug text-text-muted">
                  {result.recommendation}
                </pre>
              </div>
              {result.flaggedLinks.map((l) => {
                const o = !!open[l.name]
                return (
                  <div key={l.name} className="overflow-hidden rounded-lg border border-border">
                    <div
                      className="flex cursor-pointer select-none items-center gap-[10px] bg-white px-4 py-3 transition hover:bg-surface"
                      onClick={() => setOpen((p) => ({ ...p, [l.name]: !p[l.name] }))}
                    >
                      <div className="flex-1 truncate">
                        <span className="font-mono text-xs font-medium">{l.name}</span>
                        <span className="ml-2 inline-block rounded-full border border-border bg-surface px-[10px] py-[2px] text-[10px] font-medium text-text-secondary">
                          {l.distance}
                        </span>
                      </div>
                      <span
                        className={
                          'flex h-5 w-5 flex-shrink-0 items-center justify-center rounded border border-[#fca5a5] bg-[#fee2e2] text-[10px] font-semibold text-red-expander transition-transform ' +
                          (o ? 'rotate-90' : '')
                        }
                      >
                        ▶
                      </span>
                    </div>
                    {o && (
                      <div className="border-t border-border bg-surface px-4 py-3">
                        <div className="mb-2 text-[11px] text-text-muted">
                          Node A: <span className="font-mono text-text-primary">{l.modelA}</span> · Node B:{' '}
                          <span className="font-mono text-text-primary">{l.modelB}</span>
                        </div>
                        <table className="w-full border-collapse">
                          <thead>
                            <tr>
                              <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">
                                Direction
                              </th>
                              <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] font-normal uppercase tracking-wider text-text-hint">
                                RSSI
                              </th>
                            </tr>
                          </thead>
                          <tbody>
                            {l.directions.map((d, i) => (
                              <tr key={i}>
                                <td className="border-b border-border px-[10px] py-2 text-[11px]">
                                  {d.direction}
                                </td>
                                <td className="border-b border-border px-[10px] py-2 text-right font-mono text-[11px] font-semibold text-red-expander">
                                  {d.rssi} dBm
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )
              })}
            </>
          )}
        </div>
      )}

      {tab === 'map' && <LinkMap nodes={result.allNodes} links={result.allLinks} popupFor={popupFor} />}

      <span className="hidden">{networkName}</span>
    </div>
  )
}

export function saveRecvSatReport(result: RecvSatResult, networkName: string) {
  const now = new Date()
  const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '')
  const timeStr = now.toLocaleString()
  const count = result.flaggedLinks.length

  const linksHtml = result.flaggedLinks
    .map((l: RecvSatFlaggedLink) => {
      const rows = l.directions
        .map(
          (d) =>
            `<tr><td>${escapeHtml(d.direction)}</td><td style="text-align:right;color:#dc2626;font-weight:600">${d.rssi} dBm</td></tr>`,
        )
        .join('')
      return `<div style="border:1px solid #e5e5e4;border-radius:8px;padding:16px;margin-bottom:16px">
<h3 style="font-family:monospace;font-size:13px;margin-bottom:6px">${escapeHtml(l.name)}</h3>
<p style="font-size:12px;color:#78716c;margin-bottom:8px">Distance: ${escapeHtml(l.distance)} · Node A: ${escapeHtml(l.modelA)} · Node B: ${escapeHtml(l.modelB)}</p>
<table style="width:100%;border-collapse:collapse;font-size:12px">
<thead><tr style="background:#f5f5f4">
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">Direction</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">RSSI</th>
</tr></thead>
<tbody>${rows}</tbody></table>
</div>`
    })
    .join('')

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>cnWaveHealth Report — Receiver Saturation — ${escapeHtml(networkName)}</title>
<style>body{font-family:-apple-system,sans-serif;max-width:800px;margin:40px auto;color:#1a1a1a;padding:0 20px}h1{font-size:22px;margin-bottom:4px}.meta{color:#78716c;font-size:13px;margin-bottom:20px}.summary{font-size:15px;margin-bottom:12px;padding:12px 16px;background:#fafaf9;border-radius:8px}.expl{font-size:12px;color:#57534e;margin-bottom:16px;padding:10px 14px;background:#fafaf9;border-radius:6px;border:1px solid #e5e5e4}.rec{font-size:12px;color:#57534e;margin-top:16px;padding:10px 14px;background:#fef3c7;border-radius:6px;white-space:pre-wrap;font-family:inherit}.footer{margin-top:40px;font-size:11px;color:#a8a29e;border-top:1px solid #e5e5e4;padding-top:12px}</style>
</head><body>
<h1>🔴 Receiver Saturation</h1>
<div class="meta">Network: ${escapeHtml(networkName)} · ${timeStr} · Generated by cnWaveHealth</div>
<div class="summary"><strong>${count} link${count !== 1 ? 's' : ''} with receiver saturation</strong> · ${result.totalLinks} links checked</div>
<div class="expl">${escapeHtml(result.explanation)}</div>
${linksHtml}
<div class="rec">${escapeHtml(result.recommendation)}</div>
<div class="footer">cnWaveHealth · ${now.toISOString()}</div>
</body></html>`

  const blob = new Blob([html], { type: 'text/html' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `cnwavehealth-recv-sat-${slug(networkName)}-${dateStr}.html`
  a.click()
}

function escapeHtml(s: string): string {
  return s.replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string),
  )
}

function slug(s: string): string {
  return s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}
