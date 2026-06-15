import { Navigate, Route, Routes } from 'react-router-dom'
import { useApp } from './context/AppContext'
import { AuthPage } from './pages/AuthPage'
import { ChecksPage } from './pages/ChecksPage'
import { NetworkPage } from './pages/NetworkPage'
import { ProgressPage } from './pages/ProgressPage'
import { ResultsPage } from './pages/ResultsPage'

function RequireSession({ children }: { children: JSX.Element }) {
  const { sessionId } = useApp()
  if (!sessionId) return <Navigate to="/" replace />
  return children
}

function RequireNetwork({ children }: { children: JSX.Element }) {
  const { sessionId, networkId } = useApp()
  if (!sessionId) return <Navigate to="/" replace />
  if (!networkId) return <Navigate to="/network" replace />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<AuthPage />} />
      <Route path="/network" element={<RequireSession><NetworkPage /></RequireSession>} />
      <Route path="/checks" element={<RequireNetwork><ChecksPage /></RequireNetwork>} />
      <Route path="/progress" element={<RequireNetwork><ProgressPage /></RequireNetwork>} />
      <Route path="/results" element={<RequireNetwork><ResultsPage /></RequireNetwork>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
