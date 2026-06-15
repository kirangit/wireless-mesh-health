import { useNavigate } from 'react-router-dom'
import { useApp } from '../../context/AppContext'
import { logout as apiLogout } from '../../services/api'

interface Props {
  step: 1 | 2 | 3 | 4
  networkName?: string | null
}

export function Topbar({ step, networkName }: Props) {
  const { sessionId, clearSession } = useApp()
  const navigate = useNavigate()

  async function onSignOut() {
    if (sessionId) {
      try { await apiLogout(sessionId) } catch { /* swallow — best effort */ }
    }
    clearSession()
    navigate('/', { replace: true })
  }

  return (
    <div className="flex items-center justify-between border-b border-border px-5 py-3">
      <div className="text-[15px] font-semibold">
        cnWave<span className="text-accent">Health</span>
      </div>
      <div className="flex items-center gap-3">
        {step === 2 ? (
          <div className="rounded-full bg-[#dcf5e8] px-3 py-[3px] text-[10px] font-medium text-[#166534]">
            Connected
          </div>
        ) : step >= 3 && networkName ? (
          <div className="flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1 text-[11px] text-text-secondary">
            <div className="h-[7px] w-[7px] rounded-full bg-[#22c55e]" />
            <span>{networkName}</span>
          </div>
        ) : null}
        {sessionId && (
          <button
            onClick={onSignOut}
            className="text-[11px] text-text-muted transition hover:text-accent"
            title="End session"
          >
            Sign out
          </button>
        )}
      </div>
    </div>
  )
}
