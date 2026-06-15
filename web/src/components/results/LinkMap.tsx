import { useEffect, useRef } from 'react'
import L from 'leaflet'
import type { LinkMapLine, NodeMapMarker } from '../../types'

export interface LinkPopupContent {
  /** Short one-line reason summary shown in red inside the popup. */
  reason: string
  /** Long-form sentence. */
  recommendation: string
}

interface Props {
  nodes: NodeMapMarker[]
  links: LinkMapLine[]
  /**
   * Lookup flagged popup content for a given link name. Return null to skip
   * the "View full stats" button (used for checks with no dedicated modal).
   */
  popupFor: (linkName: string) => LinkPopupContent | null
  /**
   * Called when the user clicks "View full stats →" inside a popup. If omitted,
   * the button is not rendered.
   */
  onOpenStats?: (linkName: string) => void
}

function nodeColor(t: string): string {
  // Purple for PoPs so they stand out but don't clash with red (flagged link) or blue (DN).
  if (t === 'POP') return '#9333ea'
  if (t === 'DN') return '#1a7de8'
  return '#16a34a'
}

function nodeRadius(t: string): number {
  if (t === 'POP') return 9
  if (t === 'DN') return 7
  return 6
}

export function LinkMap({ nodes, links, popupFor, onOpenStats }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)

  useEffect(() => {
    if (!container.current || mapRef.current) return
    if (nodes.length === 0) return

    const nodeByName = new Map(nodes.map((n) => [n.name, n]))
    const first = nodes[0]
    // Compute bounds first and jump straight to the final view to avoid the
    // "render at zoom 14 → fitBounds → visibly re-render at a different zoom"
    // flash that makes markers look like they briefly change size.
    const bounds = L.latLngBounds(nodes.map((n) => [n.lat, n.lng]))
    const m = L.map(container.current, { fadeAnimation: false, zoomAnimation: false })
    if (bounds.isValid()) {
      m.fitBounds(bounds, { padding: [20, 20], animate: false })
    } else {
      m.setView([first.lat, first.lng], 14)
    }
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap',
      maxZoom: 19,
    }).addTo(m)

    // clean links first so flagged ones paint on top
    for (const l of links) {
      if (l.flagged) continue
      const a = nodeByName.get(l.nodeA)
      const b = nodeByName.get(l.nodeB)
      if (!a || !b) continue
      L.polyline(
        [
          [a.lat, a.lng],
          [b.lat, b.lng],
        ],
        { color: '#94a3b8', weight: 1.5, opacity: 0.5 },
      ).addTo(m)
    }

    for (const l of links) {
      if (!l.flagged) continue
      const a = nodeByName.get(l.nodeA)
      const b = nodeByName.get(l.nodeB)
      if (!a || !b) continue
      const line = L.polyline(
        [
          [a.lat, a.lng],
          [b.lat, b.lng],
        ],
        { color: '#dc2626', weight: 3.5, opacity: 0.9 },
      ).addTo(m)

      const popup = popupFor(l.name)
      if (popup) {
        const showButton = !!onOpenStats
        line.bindPopup(
          `<div style="font-family:monospace;font-size:11px;font-weight:600;margin-bottom:4px">${escapeHtml(l.name)}</div>
<div style="font-size:10px;color:#dc2626;margin-bottom:5px">⚠ ${escapeHtml(popup.reason)}</div>
<div style="font-size:10px;color:#57534e;margin-bottom:${showButton ? '8' : '0'}px">${escapeHtml(popup.recommendation)}</div>
${showButton ? `<button id="open-stats-${cssId(l.name)}" style="font-size:10px;padding:3px 8px;border:1px solid #1a7de8;color:#1a7de8;background:white;border-radius:4px;cursor:pointer">View full stats →</button>` : ''}`,
          { maxWidth: 280 },
        )
        if (showButton) {
          line.on('popupopen', () => {
            const btn = document.getElementById(`open-stats-${cssId(l.name)}`)
            if (btn) btn.onclick = () => onOpenStats!(l.name)
          })
        }
      }
    }

    for (const n of nodes) {
      L.circleMarker([n.lat, n.lng], {
        radius: nodeRadius(n.type),
        fillColor: nodeColor(n.type),
        color: 'white',
        weight: 2,
        fillOpacity: 1,
      })
        .bindTooltip(`<b>${escapeHtml(n.name)}</b><br>${n.type} · ${escapeHtml(n.model)}`, {
          direction: 'top',
          offset: [0, -6],
        })
        .addTo(m)
    }

    mapRef.current = m
    // invalidateSize handles the case where the map's container was hidden (e.g.
    // inside a tab) when the layers were created and Leaflet has stale dimensions.
    setTimeout(() => m.invalidateSize(), 100)

    return () => {
      m.remove()
      mapRef.current = null
    }
  }, [nodes, links, popupFor, onOpenStats])

  return (
    <div>
      <div ref={container} className="h-[360px] overflow-hidden rounded-lg border border-border" />
      <div className="mt-[10px] flex flex-wrap gap-4">
        <LegendLine color="#dc2626" label="Flagged link" />
        <LegendLine color="#94a3b8" label="Clean link" thin />
        <LegendDot color="#9333ea" label="POP" />
        <LegendDot color="#1a7de8" label="DN" />
        <LegendDot color="#16a34a" label="CN" />
      </div>
    </div>
  )
}

function LegendLine({ color, label, thin }: { color: string; label: string; thin?: boolean }) {
  return (
    <div className="flex items-center gap-[5px] text-[11px] text-text-secondary">
      <div className="w-5 rounded" style={{ height: thin ? 1.5 : 3, background: color }} />
      {label}
    </div>
  )
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return (
    <div className="flex items-center gap-[5px] text-[11px] text-text-secondary">
      <div className="h-[10px] w-[10px] rounded-full border-[1.5px] border-white" style={{ background: color }} />
      {label}
    </div>
  )
}

function escapeHtml(s: string): string {
  return s.replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string),
  )
}

function cssId(s: string): string {
  return s.replace(/[^a-zA-Z0-9_-]/g, '_')
}
