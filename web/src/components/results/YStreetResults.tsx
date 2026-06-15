import { useCallback, useMemo, useState } from 'react'
import type { YStreetAnomaly, YStreetResult } from '../../types'
import { LinkMap, LinkPopupContent } from './LinkMap'

export function YStreetResults({
  result,
  networkName,
}: {
  result: YStreetResult
  networkName: string
}) {
  const [tab, setTab] = useState<'list' | 'map'>('list')
  const [open, setOpen] = useState<Record<string, boolean>>({})

  const anomalyCount = result.anomalies.length

  // For each Y-Street link, remember the (dn, sector) context so the map popup can
  // say "dn on sector — N peer DNs".
  const linkToAnomaly = useMemo(() => {
    const m = new Map<string, YStreetAnomaly>()
    for (const a of result.anomalies) {
      for (const l of a.links) {
        m.set(l.linkName, a)
      }
    }
    return m
  }, [result.anomalies])

  const popupFor = useCallback(
    (name: string): LinkPopupContent | null => {
      const a = linkToAnomaly.get(name)
      if (!a) return null
      return {
        reason: `${a.dn} on ${a.sector} — ${a.uniquePeers.length} peer DNs`,
        recommendation: result.recommendation,
      }
    },
    [linkToAnomaly, result.recommendation],
  )

  return (
    <div>
      <div className="mb-[14px] text-[13px]">
        {anomalyCount === 0 ? (
          <span className="inline-flex items-center gap-2 text-text-secondary">
            <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full bg-[#dcf5e8] text-[11px] font-bold text-green-tick">
              ✓
            </span>
            <span>
              <strong className="text-text-primary">No Y-Street patterns detected</strong>{' '}
              {result.totalDns > 0 ? (
                <>across {result.totalDns} DN{result.totalDns === 1 ? '' : 's'}</>
              ) : (
                <>(no DN nodes in this network)</>
              )}
            </span>
          </span>
        ) : (
          <span className="text-text-secondary">
            <strong className="text-text-primary">
              {anomalyCount} Y-Street pattern{anomalyCount > 1 ? 's' : ''} detected
            </strong>{' '}
            across {result.affectedDns} DN{result.affectedDns === 1 ? '' : 's'}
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
          {anomalyCount === 0 ? (
            <div className="flex flex-col items-center gap-2 rounded-lg border border-[#bbf7d0] bg-[#f0fdf4] px-6 py-10 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-white text-2xl text-green-tick shadow-sm ring-1 ring-[#bbf7d0]">
                ✓
              </div>
              <div className="mt-1 text-[15px] font-semibold text-[#166534]">No Y-Street bottlenecks</div>
              <div className="text-xs text-text-secondary">
                Every DN sector connects to at most one peer DN
              </div>
            </div>
          ) : (
            <>
              <div className="mb-1 rounded-md border border-border bg-surface px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
                {result.explanation}
              </div>
              {result.anomalies.map((a, i) => {
                const key = `${a.dn}::${a.sector}::${i}`
                const o = !!open[key]
                return (
                  <div key={key} className="overflow-hidden rounded-lg border border-border">
                    <div
                      className="flex cursor-pointer select-none items-center gap-[10px] bg-white px-4 py-3 transition hover:bg-surface"
                      onClick={() => setOpen((p) => ({ ...p, [key]: !p[key] }))}
                    >
                      <div className="flex-1 truncate">
                        <span className="font-mono text-xs font-medium">{a.dn}</span>
                        <span className="ml-2 inline-block rounded-full border border-border bg-surface px-[10px] py-[2px] text-[10px] font-medium text-text-secondary">
                          {a.sector}
                        </span>
                        <span className="ml-2 text-[11px] text-text-muted">
                          {a.uniquePeers.length} peer DNs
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
                          Peer DNs sharing {a.sector} on {a.dn}
                        </div>
                        <table className="mb-3 w-full border-collapse">
                          <thead>
                            <tr>
                              <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">
                                Peer DN
                              </th>
                              <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">
                                Link name
                              </th>
                            </tr>
                          </thead>
                          <tbody>
                            {a.links.map((l, li) => (
                              <tr key={`${l.linkName}-${li}`}>
                                <td className="border-b border-border px-[10px] py-2 font-mono text-[11px]">
                                  {l.remoteDn}
                                </td>
                                <td className="border-b border-border px-[10px] py-2 font-mono text-[11px]">
                                  {l.linkName}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        <div className="rounded-md border border-border bg-white px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
                          {result.recommendation}
                        </div>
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

export function saveYStreetReport(result: YStreetResult, networkName: string) {
  const now = new Date()
  const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '')
  const timeStr = now.toLocaleString()
  const count = result.anomalies.length

  const anomaliesHtml = result.anomalies
    .map((a) => {
      const rows = a.links
        .map(
          (l) =>
            `<tr><td>${escapeHtml(l.remoteDn)}</td><td>${escapeHtml(l.linkName)}</td></tr>`,
        )
        .join('')
      return `<div style="border:1px solid #e5e5e4;border-radius:8px;padding:16px;margin-bottom:16px">
<h3 style="font-family:monospace;font-size:13px;margin-bottom:6px">${escapeHtml(a.dn)} — ${escapeHtml(a.sector)}</h3>
<p style="font-size:12px;color:#78716c;margin-bottom:10px">${a.uniquePeers.length} peer DN${a.uniquePeers.length === 1 ? '' : 's'} sharing this sector</p>
<table style="width:100%;border-collapse:collapse;font-size:12px">
<thead><tr style="background:#f5f5f4">
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">Peer DN</th>
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">Link name</th>
</tr></thead>
<tbody>${rows}</tbody></table>
</div>`
    })
    .join('')

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>cnWaveHealth Report — Y-Street Saturation — ${escapeHtml(networkName)}</title>
<style>body{font-family:-apple-system,sans-serif;max-width:800px;margin:40px auto;color:#1a1a1a;padding:0 20px}h1{font-size:22px;margin-bottom:4px}.meta{color:#78716c;font-size:13px;margin-bottom:20px}.summary{font-size:15px;margin-bottom:12px;padding:12px 16px;background:#fafaf9;border-radius:8px}.expl{font-size:12px;color:#57534e;margin-bottom:24px;padding:10px 14px;background:#fafaf9;border-radius:6px;border:1px solid #e5e5e4}.rec{font-size:13px;color:#57534e;margin-top:12px;padding:10px 14px;background:#fef3c7;border-radius:6px}.footer{margin-top:40px;font-size:11px;color:#a8a29e;border-top:1px solid #e5e5e4;padding-top:12px}</style>
</head><body>
<h1>⚡ Y-Street Saturation</h1>
<div class="meta">Network: ${escapeHtml(networkName)} · ${timeStr} · Generated by cnWaveHealth</div>
<div class="summary"><strong>${count} Y-Street pattern${count !== 1 ? 's' : ''} detected</strong> across ${result.affectedDns} DN${result.affectedDns === 1 ? '' : 's'} (of ${result.totalDns} DNs checked)</div>
<div class="expl">${escapeHtml(result.explanation)}</div>
${anomaliesHtml}
<div class="rec">${escapeHtml(result.recommendation)}</div>
<div class="footer">cnWaveHealth · ${now.toISOString()}</div>
</body></html>`

  const blob = new Blob([html], { type: 'text/html' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `cnwavehealth-ystreet-${slug(networkName)}-${dateStr}.html`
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
