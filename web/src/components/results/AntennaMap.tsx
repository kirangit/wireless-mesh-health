import { useCallback, useMemo } from 'react'
import type { AntennaResult, FlaggedLink } from '../../types'
import { LinkMap, LinkPopupContent } from './LinkMap'

export function AntennaMap({
  result,
  onOpenStats,
}: {
  result: AntennaResult
  onOpenStats: (link: FlaggedLink) => void
}) {
  const flaggedByName = useMemo(
    () => new Map(result.flaggedLinks.map((fl) => [fl.name, fl])),
    [result.flaggedLinks],
  )

  const popupFor = useCallback(
    (name: string): LinkPopupContent | null => {
      const fl = flaggedByName.get(name)
      if (!fl) return null
      return {
        reason: fl.reasons.map((r) => `${r.metric}: ${r.value}`).join(' · '),
        recommendation: fl.recommendation,
      }
    },
    [flaggedByName],
  )

  const onClick = useCallback(
    (name: string) => {
      const fl = flaggedByName.get(name)
      if (fl) onOpenStats(fl)
    },
    [flaggedByName, onOpenStats],
  )

  return <LinkMap nodes={result.allNodes} links={result.allLinks} popupFor={popupFor} onOpenStats={onClick} />
}
