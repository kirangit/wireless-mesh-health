import { useState } from 'react'
import type { SwVersionResult } from '../../types'

export function SwVersionResults({ result, networkName }: { result: SwVersionResult; networkName: string }) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const totalMismatched = result.groups.reduce((s, g) => s + g.mismatched, 0)

  return (
    <div>
      <div className="mb-4 flex items-center justify-between rounded-lg border border-border bg-surface px-4 py-3">
        <div className="text-xs text-text-muted">E2E Controller version</div>
        <div className="font-mono text-[15px] font-semibold">{result.controllerVersion}</div>
      </div>

      <div className="mb-4 text-[13px]">
        {totalMismatched === 0 ? (
          <span className="inline-flex items-center gap-2 text-text-secondary">
            <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full bg-[#dcf5e8] text-[11px] font-bold text-green-tick">
              ✓
            </span>
            <span>
              <strong className="font-semibold text-text-primary">All {result.totalNodes} nodes</strong> match controller version
            </span>
          </span>
        ) : (
          <span className="text-text-secondary">
            <strong className="font-semibold text-text-primary">{totalMismatched} of {result.totalNodes} nodes</strong> do not match controller version
          </span>
        )}
      </div>

      <div className="mb-4 flex flex-col gap-[7px]">
        {result.groups.map((g) => {
          const clean = g.mismatched === 0
          const open = !!expanded[g.type]
          return (
            <div key={g.type} className="overflow-hidden rounded-lg border border-border">
              <div
                className={
                  'flex items-center gap-4 bg-white px-4 py-3 ' +
                  (clean ? '' : 'cursor-pointer select-none hover:bg-surface')
                }
                onClick={() => !clean && setExpanded((p) => ({ ...p, [g.type]: !p[g.type] }))}
              >
                <div className="w-11 flex-shrink-0 text-[13px] font-semibold">{g.type}</div>
                <div className="flex-1 text-xs text-text-secondary">
                  {g.mismatched} mismatched / {g.total} total
                </div>
                {clean ? (
                  <span className="flex-shrink-0 text-[15px] font-semibold text-green-tick">✓</span>
                ) : (
                  <span
                    className={
                      'flex h-5 w-5 flex-shrink-0 items-center justify-center rounded border border-[#fca5a5] bg-[#fee2e2] text-[10px] font-semibold text-red-expander transition-transform ' +
                      (open ? 'rotate-90' : '')
                    }
                  >
                    ▶
                  </span>
                )}
              </div>
              {!clean && open && (
                <div className="border-t border-border bg-surface">
                  {g.nodes.map((n) => (
                    <div key={n.name} className="flex items-center justify-between border-b border-border px-4 py-2 last:border-b-0">
                      <span className="font-mono text-xs">{n.name}</span>
                      <span className="font-mono text-xs text-text-secondary">{n.version}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* networkName used in save report; also shown in outer header */}
      <span className="hidden">{networkName}</span>
    </div>
  )
}

export function saveSwVersionReport(result: SwVersionResult, networkName: string) {
  const now = new Date()
  const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '')
  const timeStr = now.toLocaleString()
  const totalMismatched = result.groups.reduce((s, g) => s + g.mismatched, 0)

  const groupsHtml = result.groups
    .map((g) => {
      const status = g.mismatched === 0 ? '✓ All match' : `${g.mismatched} mismatched`
      const nodesHtml = g.nodes
        .map(
          (n) =>
            `<tr><td>${escapeHtml(n.name)}</td><td>${escapeHtml(n.version)}</td><td>${escapeHtml(result.controllerVersion)}</td></tr>`,
        )
        .join('')
      return `<h3>${g.type} — ${status} (${g.total} total)</h3>${
        nodesHtml
          ? `<table><thead><tr><th>Node</th><th>Current version</th><th>Expected version</th></tr></thead><tbody>${nodesHtml}</tbody></table>`
          : ''
      }`
    })
    .join('')

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>cnWaveHealth Report — Software Version — ${escapeHtml(networkName)}</title>
<style>
  body { font-family: -apple-system, sans-serif; max-width: 800px; margin: 40px auto; color: #1a1a1a; padding: 0 20px; }
  h1 { font-size: 22px; margin-bottom: 4px; }
  .meta { color: #78716c; font-size: 13px; margin-bottom: 24px; }
  .ctrl { background: #f5f5f4; padding: 12px 16px; border-radius: 8px; margin-bottom: 20px; font-size: 14px; }
  .ctrl strong { font-family: monospace; font-size: 16px; }
  .summary { font-size: 15px; margin-bottom: 24px; }
  h3 { font-size: 15px; margin: 20px 0 10px; border-bottom: 1px solid #e5e5e4; padding-bottom: 6px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th { text-align: left; padding: 8px 12px; background: #f5f5f4; border-bottom: 1px solid #e5e5e4; }
  td { padding: 8px 12px; border-bottom: 1px solid #e5e5e4; font-family: monospace; }
  .footer { margin-top: 40px; font-size: 11px; color: #a8a29e; border-top: 1px solid #e5e5e4; padding-top: 12px; }
</style></head><body>
<h1>📦 Software Version Check</h1>
<div class="meta">Network: ${escapeHtml(networkName)} · ${timeStr} · Generated by cnWaveHealth</div>
<div class="ctrl">E2E Controller version: <strong>${escapeHtml(result.controllerVersion)}</strong></div>
<div class="summary"><strong>${totalMismatched} of ${result.totalNodes} nodes</strong> do not match controller version</div>
${groupsHtml}
<div class="footer">cnWaveHealth · ${now.toISOString()}</div>
</body></html>`

  const blob = new Blob([html], { type: 'text/html' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `cnwavehealth-sw-version-${slug(networkName)}-${dateStr}.html`
  a.click()
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string))
}

function slug(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
}
