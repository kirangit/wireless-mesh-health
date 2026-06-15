import type { MultiPopResult } from '../../types'

const EXPLAIN =
  'Every PoP in a connected-PoP network must see every other PoP as an OpenR neighbour over the PoP interface (br0 / br0.VLAN). Missing adjacencies usually mean a Layer-2 path issue, wrong VLAN bridging, or OpenR not listening on the right interface.'

export function MultiPopResults({
  result,
  networkName,
}: {
  result: MultiPopResult
  networkName: string
}) {
  const statusTone =
    result.status === 'ok'
      ? 'ok'
      : result.status === 'skipped'
      ? 'info'
      : 'bad'

  return (
    <div>
      <div className="mb-[14px] text-[13px]">
        {statusTone === 'ok' ? (
          <span className="inline-flex items-center gap-2 text-text-secondary">
            <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full bg-[#dcf5e8] text-[11px] font-bold text-green-tick">
              ✓
            </span>
            <span>
              <strong className="text-text-primary">{result.message}</strong>
            </span>
          </span>
        ) : statusTone === 'info' ? (
          <span className="inline-flex items-center gap-2 text-text-secondary">
            <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full border border-[#fde68a] bg-[#fef3c7] text-[11px] font-bold text-[#854f0b]">
              i
            </span>
            <span>
              <strong className="text-text-primary">{result.message}</strong>
            </span>
          </span>
        ) : (
          <span className="text-text-secondary">
            <strong className="text-text-primary">{result.message}</strong>
          </span>
        )}
      </div>

      {/* OK → show success card. No long-form explanation when everything is fine. */}
      {statusTone === 'ok' && (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-[#bbf7d0] bg-[#f0fdf4] px-6 py-10 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-white text-2xl text-green-tick shadow-sm ring-1 ring-[#bbf7d0]">
            ✓
          </div>
          <div className="mt-1 text-[15px] font-semibold text-[#166534]">
            {result.popCount < 2 ? 'No validation required' : 'Multi-PoP topology healthy'}
          </div>
        </div>
      )}

      {/* Skipped → neutral card */}
      {statusTone === 'info' && (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-[#fde68a] bg-[#fef3c7] px-6 py-8 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-white text-xl text-[#854f0b] shadow-sm ring-1 ring-[#fde68a]">
            i
          </div>
          <div className="text-[13px] text-[#57534e] max-w-[520px]">{result.message}</div>
        </div>
      )}

      {/* Problem states */}
      {statusTone === 'bad' && (
        <div className="flex flex-col gap-[7px]">
          <div className="mb-1 rounded-md border border-border bg-surface px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
            {EXPLAIN}
          </div>

          {result.status === 'iface_mismatch' && (
            <div className="overflow-hidden rounded-lg border border-border">
              <div className="border-b border-border bg-white px-4 py-3 text-[13px] font-medium">
                Interface misconfiguration
              </div>
              <div className="bg-surface px-4 py-3">
                <table className="mb-3 w-full border-collapse">
                  <thead>
                    <tr>
                      <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">
                        PoP
                      </th>
                      <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">
                        POP_IFACE
                      </th>
                      <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] font-normal uppercase tracking-wider text-text-hint">
                        OPENR_IFACE_PREFIXES
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.ifaceMismatches.map((m) => (
                      <tr key={m.popNode}>
                        <td className="border-b border-border px-[10px] py-2 font-mono text-[11px]">
                          {m.popNode}
                        </td>
                        <td className="border-b border-border px-[10px] py-2 font-mono text-[11px] font-semibold text-red-expander">
                          {m.popIface}
                        </td>
                        <td className="border-b border-border px-[10px] py-2 font-mono text-[11px] text-text-muted">
                          {m.openrIfacePrefixes.join(', ') || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {result.recommendation && (
                  <div className="rounded-md border border-border bg-white px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
                    {result.recommendation}
                  </div>
                )}
              </div>
            </div>
          )}

          {result.status === 'missing_adjacencies' && (
            <>
              {result.missing.map((m) => (
                <div key={m.popNode} className="overflow-hidden rounded-lg border border-border">
                  <div className="flex items-center gap-3 bg-white px-4 py-3">
                    <div className="flex-1">
                      <span className="font-mono text-xs font-medium">{m.popNode}</span>
                      <span className="ml-2 text-[11px] text-text-muted">
                        missing {m.missingNeighbors.length} peer{m.missingNeighbors.length > 1 ? 's' : ''}
                      </span>
                    </div>
                  </div>
                  <div className="border-t border-border bg-surface px-4 py-3">
                    <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                      Missing OpenR neighbours
                    </div>
                    <div className="flex flex-wrap gap-[6px]">
                      {m.missingNeighbors.map((n) => (
                        <span
                          key={n}
                          className="rounded-full border border-[#fca5a5] bg-[#fee2e2] px-[10px] py-[3px] font-mono text-[11px] text-red-expander"
                        >
                          {n}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              ))}
              {result.recommendation && (
                <div className="rounded-md border border-border bg-white px-3 py-[9px] text-[11px] leading-snug text-text-secondary">
                  {result.recommendation}
                </div>
              )}
            </>
          )}
        </div>
      )}

      <span className="hidden">{networkName}</span>
    </div>
  )
}

export function saveMultiPopReport(result: MultiPopResult, networkName: string) {
  const now = new Date()
  const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '')
  const timeStr = now.toLocaleString()

  let bodyHtml = ''
  if (result.status === 'iface_mismatch') {
    const rows = result.ifaceMismatches
      .map(
        (m) =>
          `<tr><td>${escapeHtml(m.popNode)}</td><td style="color:#dc2626;font-weight:600">${escapeHtml(m.popIface)}</td><td>${escapeHtml(m.openrIfacePrefixes.join(', ') || '—')}</td></tr>`,
      )
      .join('')
    bodyHtml = `<h3 style="font-size:14px;margin:16px 0 8px">Interface misconfiguration</h3>
<table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:16px">
<thead><tr style="background:#f5f5f4">
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">PoP</th>
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">POP_IFACE</th>
<th style="padding:6px 10px;text-align:left;border-bottom:1px solid #e5e5e4">OPENR_IFACE_PREFIXES</th>
</tr></thead>
<tbody>${rows}</tbody></table>`
  } else if (result.status === 'missing_adjacencies') {
    bodyHtml = result.missing
      .map(
        (m) =>
          `<div style="border:1px solid #e5e5e4;border-radius:8px;padding:14px;margin-bottom:12px">
<h3 style="font-family:monospace;font-size:13px;margin-bottom:6px">${escapeHtml(m.popNode)}</h3>
<p style="font-size:12px;color:#78716c;margin-bottom:8px">Missing ${m.missingNeighbors.length} expected peer${m.missingNeighbors.length > 1 ? 's' : ''}:</p>
<p style="font-family:monospace;font-size:12px;color:#dc2626">${m.missingNeighbors.map(escapeHtml).join(', ')}</p>
</div>`,
      )
      .join('')
  }

  const recHtml = result.recommendation
    ? `<div class="rec">${escapeHtml(result.recommendation)}</div>`
    : ''

  const html = `<!DOCTYPE html><html><head><meta charset="UTF-8">
<title>cnWaveHealth Report — Multi-PoP Adjacency — ${escapeHtml(networkName)}</title>
<style>body{font-family:-apple-system,sans-serif;max-width:800px;margin:40px auto;color:#1a1a1a;padding:0 20px}h1{font-size:22px;margin-bottom:4px}.meta{color:#78716c;font-size:13px;margin-bottom:20px}.summary{font-size:15px;margin-bottom:12px;padding:12px 16px;background:#fafaf9;border-radius:8px}.expl{font-size:12px;color:#57534e;margin-bottom:16px;padding:10px 14px;background:#fafaf9;border-radius:6px;border:1px solid #e5e5e4}.rec{font-size:12px;color:#57534e;margin-top:16px;padding:10px 14px;background:#fef3c7;border-radius:6px;white-space:pre-wrap}.footer{margin-top:40px;font-size:11px;color:#a8a29e;border-top:1px solid #e5e5e4;padding-top:12px}</style>
</head><body>
<h1>🗺️ Multi-PoP Adjacency</h1>
<div class="meta">Network: ${escapeHtml(networkName)} · ${timeStr} · Generated by cnWaveHealth</div>
<div class="summary"><strong>Status: ${escapeHtml(result.status)}</strong> · ${escapeHtml(result.message)}</div>
<div class="expl">${escapeHtml(EXPLAIN)}</div>
${bodyHtml}
${recHtml}
<div class="footer">cnWaveHealth · ${now.toISOString()}</div>
</body></html>`

  const blob = new Blob([html], { type: 'text/html' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `cnwavehealth-multipop-${slug(networkName)}-${dateStr}.html`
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
