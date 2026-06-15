import { createPortal } from 'react-dom'
import type { FlaggedLink } from '../../types'

export function StatsModal({ link, onClose }: { link: FlaggedLink | null; onClose: () => void }) {
  if (!link) return null
  const overlay = (
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/30 p-5"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="flex max-h-[520px] w-full max-w-[520px] flex-col overflow-hidden rounded-xl border border-border bg-white shadow-xl">
        <div className="flex items-start justify-between gap-3 border-b border-border px-[18px] py-[14px]">
          <div className="flex-1 font-mono text-xs font-semibold leading-tight">{link.name}</div>
          <button
            onClick={onClose}
            className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full border border-border bg-[#f5f5f4] text-xs text-text-secondary hover:bg-border"
          >
            ✕
          </button>
        </div>
        <div className="flex flex-1 flex-col gap-[14px] overflow-y-auto px-[18px] py-4">
          <div>
            <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-text-muted">Link metadata</div>
            <div className="grid grid-cols-3 gap-2">
              <Meta label="Distance" value={link.meta.distance} />
              <Meta label="Node A model" value={link.meta.modelA} />
              <Meta label="Node B model" value={link.meta.modelB} />
            </div>
          </div>

          {link.endpoints.map((ep, i) => (
            <div key={ep.node}>
              {i > 0 && <div className="mb-4 h-px bg-border" />}
              <div className="mb-[5px] text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                As seen from {ep.node}
              </div>
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <th className="border-b border-border px-[10px] py-[5px] text-left text-[10px] uppercase tracking-wider text-text-hint font-normal">Metric</th>
                    <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] uppercase tracking-wider text-text-hint font-normal">Live</th>
                    <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] uppercase tracking-wider text-text-hint font-normal">Predicted</th>
                    <th className="border-b border-border px-[10px] py-[5px] text-right text-[10px] uppercase tracking-wider text-text-hint font-normal">Gap</th>
                  </tr>
                </thead>
                <tbody>
                  {ep.stats.map((s) => (
                    <tr key={s.metric}>
                      <td className="border-b border-border px-[10px] py-2 text-xs text-text-secondary">{s.metric}</td>
                      <td className="border-b border-border px-[10px] py-2 text-right font-mono text-xs">{s.live}</td>
                      <td className="border-b border-border px-[10px] py-2 text-right font-mono text-xs">{s.predicted}</td>
                      <td className="border-b border-border px-[10px] py-2 text-right font-mono text-xs">
                        {s.breached ? (
                          <span className="font-semibold text-red-expander">{s.gap}</span>
                        ) : (
                          <span className="text-text-hint">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
  return createPortal(overlay, document.body)
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-surface px-3 py-[10px]">
      <div className="mb-1 text-[10px] uppercase tracking-wider text-text-hint">{label}</div>
      <div className="font-mono text-[13px] font-semibold">{value}</div>
    </div>
  )
}
