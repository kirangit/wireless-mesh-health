import { FormEvent, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Shell } from '../components/shell/Shell'
import { useApp } from '../context/AppContext'
import { createSession } from '../services/api'

export function AuthPage() {
  const [clientId, setClientId] = useState('')
  const [clientSecret, setClientSecret] = useState('')
  const [instanceUrl, setInstanceUrl] = useState('https://cloud.cambiumnetworks.com')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { setSession } = useApp()
  const navigate = useNavigate()

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!clientId || !clientSecret || !instanceUrl) return
    setBusy(true)
    setError(null)
    try {
      const resp = await createSession(instanceUrl, clientId, clientSecret)
      setSession(resp)
      navigate('/network')
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        (err as Error).message ||
        'Failed to connect'
      setError(msg)
    } finally {
      setBusy(false)
    }
  }

  const disabled = busy || !clientId || !clientSecret || !instanceUrl

  return (
    <Shell step={1}>
      <div className="mb-1 text-base font-semibold">Connect to cnMaestro</div>
      <div className="mb-6 text-xs text-text-muted">
        Enter your OAuth2 credentials to generate a bearer token
      </div>

      <form onSubmit={onSubmit}>
        <Field label="Client ID">
          <input
            className="input"
            type="text"
            placeholder="Enter Client ID"
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            autoComplete="off"
          />
        </Field>

        <Field label="Client Secret">
          <input
            className="input"
            type="password"
            placeholder="Enter Client Secret"
            value={clientSecret}
            onChange={(e) => setClientSecret(e.target.value)}
            autoComplete="off"
          />
        </Field>

        <Field label="cnMaestro URL" hint="Cloud customers use the default. On-prem customers enter their instance URL.">
          <input
            className="input"
            type="text"
            value={instanceUrl}
            onChange={(e) => setInstanceUrl(e.target.value)}
            autoComplete="off"
          />
        </Field>

        {error && (
          <div className="mt-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={disabled}
          className="mt-2 rounded-lg bg-accent px-6 py-[10px] text-[13px] font-medium text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? 'Connecting…' : 'Connect →'}
        </button>

        <div className="mt-4 flex items-start gap-[6px] rounded-md bg-[#f5f5f4] px-[14px] py-[10px] text-[11px] leading-5 text-text-muted">
          <span>🔒</span>
          <span>
            Credentials are used only to generate a session token. They are never stored or logged.
            Token lives in memory for this session only.
          </span>
        </div>
      </form>
    </Shell>
  )
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="mb-[14px]">
      <label className="mb-[5px] block text-[11px] font-medium text-text-secondary">{label}</label>
      {children}
      {hint && <div className="mt-1 text-[11px] text-text-hint">{hint}</div>}
    </div>
  )
}
