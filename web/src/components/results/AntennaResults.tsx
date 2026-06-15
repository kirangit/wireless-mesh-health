import { useState } from 'react'
import type { AntennaResult, FlaggedLink } from '../../types'
import { AntennaMap } from './AntennaMap'
import { StatsModal } from './StatsModal'

export function AntennaResults({ result, networkName }: { result: AntennaResult; networkName: string }) {
  const [tab, setTab] = useState<'list' | 'map'>('list')
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const [modal, setModal] = useState<FlaggedLink | null>(null)

  const flaggedCount = result.flaggedLinks.length

  return (
    <div>
      <div className="mb-[14px] text-[13px]">
        {flaggedCount === 0 ? (
          <span className="inline-flex items-center gap-2 text-text-secondary">
            <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full bg-[#dcf5e8] text-[11px] font-bold text-green-tick">
              ✓
            </span>
            <span><strong className="text-text-primary">No misalignments detected</strong> across all links</span>
          </span>
        ) : (
          <span className="text-text-secondary">
            <strong className="text-text-primary">
              {flaggedCount} probable misalignment{flaggedCount > 1 ? 's' : ''} detected
            </strong>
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
          {flaggedCount > 0 && (
            <div className="mb-1 rounded-md border border-border bg-surface px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
              Flagged links have live fade margin or RSSI measurably worse than Link Planner predictions.
              Check for antenna misalignment, non-line-of-sight obstructions, or localized interference.
            </div>
          )}
          {result.flaggedLinks.length === 0 ? (
            <div className="flex flex-col items-center gap-2 rounded-lg border border-[#bbf7d0] bg-[#f0fdf4] px-6 py-10 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-white text-2xl text-green-tick shadow-sm ring-1 ring-[#bbf7d0]">
                ✓
              </div>
              <div className="mt-1 text-[15px] font-semibold text-[#166534]">
                All links look healthy
              </div>
              <div className="text-xs text-text-secondary">
                {result.totalLinks} wireless link{result.totalLinks === 1 ? '' : 's'} checked · all within expected fade margin and RSSI range
              </div>
            </div>
          ) : (
            result.flaggedLinks.map((l) => {
              const o = !!open[l.name]
              return (
                <div key={l.name} className="overflow-hidden rounded-lg border border-border">
                  <div
                    className="flex cursor-pointer select-none items-center gap-[10px] bg-white px-4 py-3 transition hover:bg-surface"
                    onClick={() => setOpen((p) => ({ ...p, [l.name]: !p[l.name] }))}
                  >
                    <div className="flex-1 truncate font-mono text-xs font-medium">{l.name}</div>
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
                      <div className="flex flex-col gap-[7px]">
                        {l.reasons.map((r, i) => (
                          <div key={i} className="flex items-center gap-2 text-xs text-text-secondary">
                            <span>⚠</span>
                            <span>
                              <span className="font-mono font-medium text-text-primary">
                                {r.metric}: {r.value}
                              </span>
                              <span className="text-[11px] text-text-hint"> · threshold {r.threshold}</span>
                            </span>
                          </div>
                        ))}
                        <button
                          className="self-start rounded-md border border-accent bg-transparent px-[14px] py-[6px] text-xs text-accent transition hover:bg-[#f0f6ff]"
                          onClick={(e) => {
                            e.stopPropagation()
                            setModal(l)
                          }}
                        >
                          View full stats →
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )
            })
          )}
        </div>
      )}

      {tab === 'map' && <AntennaMap result={result} onOpenStats={(l) => setModal(l)} />}

      <StatsModal link={modal} onClose={() => setModal(null)} />

      <span className="hidden">{networkName}</span>
    </div>
  )
}

export function saveAntennaReport(result: AntennaResult, networkName: string) {
  const now = new Date()
  const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '')
  const timeStr = now.toLocaleString()
  const flagCount = result.flaggedLinks.length

  const linksHtml = result.flaggedLinks
    .map((l) => {
      const reasons = l.reasons
        .map((r) => `<li>${escapeHtml(r.metric)}: <strong>${escapeHtml(r.value)}</strong> (threshold: ${escapeHtml(r.threshold)})</li>`)
        .join('')
      const eps = l.endpoints
        .map((e) => {
          const rows = e.stats
            .map(
              (s) =>
                `<tr><td>${escapeHtml(s.metric)}</td><td>${escapeHtml(s.live)}</td><td>${escapeHtml(s.predicted)}</td><td>${
                  s.breached ? `<strong style="color:#dc2626">${escapeHtml(s.gap || '')}</strong>` : '—'
                }</td></tr>`,
            )
            .join('')
          return `<h4 style="font-size:13px;margin:12px 0 6px">As seen from ${escapeHtml(e.node)}</h4>
<table style="width:100%;border-collapse:collapse;font-size:12px">
<thead><tr style="background:#f5f5f4">
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">Metric</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Live</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Predicted</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Gap</th></tr></thead>
<tbody>${rows}</tbody></table>`
        })
        .join('')
      return `<div style="border:1px solid #e5e5e4;border-radius:8px;padding:16px;margin-bottom:16px">
<h3 style="font-family:monospace;font-size:13px;margin-bottom:10px">${escapeHtml(l.name)}</h3>
<p style="font-size:12px;color:#78716c;margin-bottom:6px">Distance: ${escapeHtml(l.meta.distance)} · Node A: ${escapeHtml(l.meta.modelA)} · Node B: ${escapeHtml(l.meta.modelB)}</p>
<ul style="font-size:12px;margin:8px 0 8px 18px">${reasons}</ul>
<p style="font-size:12px;color:#57534e;background:#fafaf9;padding:8px 12px;border-radius:6px">${escapeHtml(l.recommendation)}</p>
${eps}</div>`
    })
    .join('')

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>cnWaveHealth Report — Antenna Misalignment — ${escapeHtml(networkName)}</title>
<style>body{font-family:-apple-system,sans-serif;max-width:800px;margin:40px auto;color:#1a1a1a;padding:0 20px}h1{font-size:22px;margin-bottom:4px}.meta{color:#78716c;font-size:13px;margin-bottom:20px}.summary{font-size:15px;margin-bottom:24px;padding:12px 16px;background:#fafaf9;border-radius:8px}.footer{margin-top:40px;font-size:11px;color:#a8a29e;border-top:1px solid #e5e5e4;padding-top:12px}</style>
</head><body>
<h1>📡 Antenna Misalignment Check</h1>
<div class="meta">Network: ${escapeHtml(networkName)} · ${timeStr} · Generated by cnWaveHealth</div>
<div class="summary"><strong>${flagCount} probable misalignment${flagCount !== 1 ? 's' : ''} detected</strong> · ${result.totalLinks} links checked</div>
${linksHtml}
<div class="footer">cnWaveHealth · ${now.toISOString()}</div>
</body></html>`

  const blob = new Blob([html], { type: 'text/html' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `cnwavehealth-antenna-${slug(networkName)}-${dateStr}.html`
  a.click()
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string))
}

function slug(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
}
