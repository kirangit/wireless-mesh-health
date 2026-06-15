import { useCallback, useMemo, useState } from 'react'
import type { SignalFluctFlaggedLink, SignalFluctResult } from '../../types'
import { LinkMap, LinkPopupContent } from './LinkMap'

const EXPLAIN =
  'Samples from the last 24 hours are analysed per direction. Links with large peak-to-peak RSSI/SNR or frequent adjacent-sample drops are flagged — typical causes are interference, non-line-of-sight obstructions, or intermittent path issues.'

export function SignalFluctResults({
  result,
  networkName,
}: {
  result: SignalFluctResult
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
      const firstIssue = fl.endpoints.flatMap((e) => e.issues)[0] ?? 'Signal fluctuations detected'
      return { reason: firstIssue, recommendation: EXPLAIN }
    },
    [flaggedByName],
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
              <strong className="text-text-primary">No signal fluctuations detected</strong> across all links
            </span>
          </span>
        ) : (
          <span className="text-text-secondary">
            <strong className="text-text-primary">
              {flaggedCount} link{flaggedCount > 1 ? 's' : ''} with signal fluctuations
            </strong>{' '}
            over the last 24h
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
              <div className="mt-1 text-[15px] font-semibold text-[#166534]">Signal is stable</div>
              <div className="text-xs text-text-secondary">
                {result.totalLinks} wireless link{result.totalLinks === 1 ? '' : 's'} checked over 24h · no
                significant RSSI/SNR fluctuations
              </div>
            </div>
          ) : (
            <>
              <div className="mb-1 rounded-md border border-border bg-surface px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
                {EXPLAIN}
              </div>
              {result.flaggedLinks.map((l) => {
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
                        <div className="mb-2 text-[11px] text-text-muted">
                          Node A: <span className="font-mono text-text-primary">{l.meta.modelA}</span> · Node B:{' '}
                          <span className="font-mono text-text-primary">{l.meta.modelB}</span>
                        </div>
                        {l.endpoints.map((e, i) => (
                          <div key={i} className="mb-3">
                            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                              {e.direction}
                              <span className="ml-2 font-normal normal-case text-text-hint">· {e.samples} samples</span>
                            </div>
                            <table className="w-full border-collapse">
                              <thead>
                                <tr>
                                  <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">Metric</th>
                                  <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] font-normal uppercase tracking-wider text-text-hint">Min</th>
                                  <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] font-normal uppercase tracking-wider text-text-hint">Max</th>
                                  <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] font-normal uppercase tracking-wider text-text-hint">Δ</th>
                                  <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] font-normal uppercase tracking-wider text-text-hint">Spikes</th>
                                </tr>
                              </thead>
                              <tbody>
                                <MetricRow
                                  label="RSSI"
                                  unit="dBm"
                                  min={e.minRssi}
                                  max={e.maxRssi}
                                  delta={e.p2pRssi}
                                  deltaBreach={e.p2pRssi >= 6}
                                  spikes={e.rssiSpikes}
                                  spikeBreach={e.rssiSpikes >= 2}
                                />
                                <MetricRow
                                  label="SNR"
                                  unit="dB"
                                  min={e.minSnr}
                                  max={e.maxSnr}
                                  delta={e.p2pSnr}
                                  deltaBreach={e.p2pSnr >= 6}
                                  spikes={e.snrSpikes}
                                  spikeBreach={e.snrSpikes >= 2}
                                />
                              </tbody>
                            </table>
                            {e.issues.length > 0 && (
                              <ul className="mt-2 flex list-inside flex-col gap-[3px] pl-1 text-[11px] text-red-expander">
                                {e.issues.map((iss, ii) => (
                                  <li key={ii} className="before:content-['⚠'] before:mr-1">
                                    <span className="text-text-secondary">{iss}</span>
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        ))}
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

function MetricRow({
  label,
  unit,
  min,
  max,
  delta,
  deltaBreach,
  spikes,
  spikeBreach,
}: {
  label: string
  unit: string
  min: number
  max: number
  delta: number
  deltaBreach: boolean
  spikes: number
  spikeBreach: boolean
}) {
  return (
    <tr>
      <td className="border-b border-border px-[10px] py-2 text-[11px] text-text-secondary">{label}</td>
      <td className="border-b border-border px-[10px] py-2 text-right font-mono text-[11px]">{min} {unit}</td>
      <td className="border-b border-border px-[10px] py-2 text-right font-mono text-[11px]">{max} {unit}</td>
      <td
        className={
          'border-b border-border px-[10px] py-2 text-right font-mono text-[11px] ' +
          (deltaBreach ? 'font-semibold text-red-expander' : '')
        }
      >
        {delta.toFixed(1)} {label === 'RSSI' ? 'dB' : unit}
      </td>
      <td
        className={
          'border-b border-border px-[10px] py-2 text-right font-mono text-[11px] ' +
          (spikeBreach ? 'font-semibold text-red-expander' : '')
        }
      >
        {spikes}
      </td>
    </tr>
  )
}

export function saveSignalFluctReport(result: SignalFluctResult, networkName: string) {
  const now = new Date()
  const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '')
  const timeStr = now.toLocaleString()
  const flagCount = result.flaggedLinks.length

  const linksHtml = result.flaggedLinks
    .map((l: SignalFluctFlaggedLink) => {
      const dirs = l.endpoints
        .map(
          (e) =>
            `<h4 style="font-size:13px;margin:12px 0 6px">${escapeHtml(e.direction)} — ${e.samples} samples</h4>
<table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:8px">
<thead><tr style="background:#f5f5f4">
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">Metric</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Min</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Max</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Δ</th>
<th style="padding:6px 10px;text-align:right;border-bottom:1px solid #e5e5e4">Spikes</th>
</tr></thead>
<tbody>
<tr><td>RSSI</td><td style="text-align:right">${e.minRssi} dBm</td><td style="text-align:right">${e.maxRssi} dBm</td><td style="text-align:right${e.p2pRssi >= 6 ? ';color:#dc2626;font-weight:600' : ''}">${e.p2pRssi.toFixed(1)} dB</td><td style="text-align:right${e.rssiSpikes >= 2 ? ';color:#dc2626;font-weight:600' : ''}">${e.rssiSpikes}</td></tr>
<tr><td>SNR</td><td style="text-align:right">${e.minSnr} dB</td><td style="text-align:right">${e.maxSnr} dB</td><td style="text-align:right${e.p2pSnr >= 6 ? ';color:#dc2626;font-weight:600' : ''}">${e.p2pSnr.toFixed(1)} dB</td><td style="text-align:right${e.snrSpikes >= 2 ? ';color:#dc2626;font-weight:600' : ''}">${e.snrSpikes}</td></tr>
</tbody></table>
${e.issues.length ? `<ul style="font-size:12px;color:#dc2626;margin:4px 0 8px 18px">${e.issues.map((i) => `<li>${escapeHtml(i)}</li>`).join('')}</ul>` : ''}`,
        )
        .join('')
      return `<div style="border:1px solid #e5e5e4;border-radius:8px;padding:16px;margin-bottom:16px">
<h3 style="font-family:monospace;font-size:13px;margin-bottom:6px">${escapeHtml(l.name)}</h3>
<p style="font-size:12px;color:#78716c;margin-bottom:6px">Node A: ${escapeHtml(l.meta.modelA)} · Node B: ${escapeHtml(l.meta.modelB)}</p>
${dirs}
</div>`
    })
    .join('')

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>cnWaveHealth Report — Signal Fluctuations — ${escapeHtml(networkName)}</title>
<style>body{font-family:-apple-system,sans-serif;max-width:800px;margin:40px auto;color:#1a1a1a;padding:0 20px}h1{font-size:22px;margin-bottom:4px}.meta{color:#78716c;font-size:13px;margin-bottom:20px}.summary{font-size:15px;margin-bottom:12px;padding:12px 16px;background:#fafaf9;border-radius:8px}.expl{font-size:12px;color:#57534e;margin-bottom:24px;padding:10px 14px;background:#fafaf9;border-radius:6px;border:1px solid #e5e5e4}.footer{margin-top:40px;font-size:11px;color:#a8a29e;border-top:1px solid #e5e5e4;padding-top:12px}</style>
</head><body>
<h1>📶 Signal Fluctuations</h1>
<div class="meta">Network: ${escapeHtml(networkName)} · ${timeStr} · Generated by cnWaveHealth</div>
<div class="summary"><strong>${flagCount} link${flagCount !== 1 ? 's' : ''} with signal fluctuations</strong> over the last 24h · ${result.totalLinks} links checked</div>
<div class="expl">${escapeHtml(EXPLAIN)}</div>
${linksHtml}
<div class="footer">cnWaveHealth · ${now.toISOString()}</div>
</body></html>`

  const blob = new Blob([html], { type: 'text/html' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `cnwavehealth-signal-fluct-${slug(networkName)}-${dateStr}.html`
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
