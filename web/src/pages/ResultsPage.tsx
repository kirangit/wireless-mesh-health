import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Shell } from '../components/shell/Shell'
import { useApp } from '../context/AppContext'
import { AntennaResults, saveAntennaReport } from '../components/results/AntennaResults'
import { MultiPopResults, saveMultiPopReport } from '../components/results/MultiPopResults'
import { RecvSatResults, saveRecvSatReport } from '../components/results/RecvSatResults'
import { RfReflectionResults, saveRfReflectionReport } from '../components/results/RfReflectionResults'
import { SignalFluctResults, saveSignalFluctReport } from '../components/results/SignalFluctResults'
import { SwVersionResults, saveSwVersionReport } from '../components/results/SwVersionResults'
import { YStreetResults, saveYStreetReport } from '../components/results/YStreetResults'
import type {
  AntennaResult,
  MultiPopResult,
  RecvSatResult,
  RfReflectionResult,
  SignalFluctResult,
  SwVersionResult,
  YStreetResult,
} from '../types'

const DISPLAY: Record<string, { title: string; icon: string }> = {
  sw_version: { title: 'Software version', icon: '📦' },
  antenna_misalign: { title: 'Antenna misalignment', icon: '📡' },
  rf_reflection: { title: 'RF reflection risk', icon: '🔁' },
  ystreet_sat: { title: 'Y-Street saturation', icon: '⚡' },
  signal_fluct: { title: 'Signal fluctuations', icon: '📶' },
  recv_sat: { title: 'Receiver saturation', icon: '🔴' },
  multipop_adj: { title: 'Multi-PoP adjacency', icon: '🗺️' },
}

function isSwVersionShape(r: unknown): r is SwVersionResult {
  return !!r && typeof r === 'object' && 'controllerVersion' in r && 'groups' in r
}

function isAntennaShape(r: unknown): r is AntennaResult {
  return !!r && typeof r === 'object' && 'flaggedLinks' in r && 'allLinks' in r
}

function isRfReflectionShape(r: unknown): r is RfReflectionResult {
  return !!r && typeof r === 'object' && 'flaggedLinks' in r && 'allLinks' in r
}

function isYStreetShape(r: unknown): r is YStreetResult {
  return !!r && typeof r === 'object' && 'anomalies' in r && 'totalDns' in r
}

function isSignalFluctShape(r: unknown): r is SignalFluctResult {
  return !!r && typeof r === 'object' && 'flaggedLinks' in r && 'allLinks' in r
}

function isRecvSatShape(r: unknown): r is RecvSatResult {
  return !!r && typeof r === 'object' && 'flaggedLinks' in r && 'allLinks' in r && 'explanation' in r
}

function isMultiPopShape(r: unknown): r is MultiPopResult {
  return !!r && typeof r === 'object' && 'status' in r && 'popCount' in r
}

function MalformedResult() {
  return (
    <div className="rounded-md border border-yellow-200 bg-yellow-50 px-4 py-3 text-xs text-yellow-800">
      This result couldn't be rendered (unexpected shape). Click "Run another" to re-run the check.
    </div>
  )
}

export function ResultsPage() {
  const navigate = useNavigate()
  const { selectedChecks, results, networkName } = useApp()
  const [index, setIndex] = useState(0)

  const checkId = selectedChecks[index]
  const result = checkId ? results[checkId] : undefined
  const display = checkId ? DISPLAY[checkId] ?? { title: checkId, icon: '•' } : null

  if (selectedChecks.length === 0 || !checkId || !display) {
    return (
      <Shell step={4} networkName={networkName}>
        <div className="py-8 text-center text-sm text-text-muted">No results to show.</div>
        <div className="flex justify-center">
          <button className="btn-secondary" onClick={() => navigate('/checks')}>← Run another</button>
        </div>
      </Shell>
    )
  }

  function onSave() {
    if (!result || !networkName) return
    if (checkId === 'sw_version') {
      saveSwVersionReport(result as SwVersionResult, networkName)
    } else if (checkId === 'antenna_misalign') {
      saveAntennaReport(result as AntennaResult, networkName)
    } else if (checkId === 'rf_reflection') {
      saveRfReflectionReport(result as RfReflectionResult, networkName)
    } else if (checkId === 'ystreet_sat') {
      saveYStreetReport(result as YStreetResult, networkName)
    } else if (checkId === 'signal_fluct') {
      saveSignalFluctReport(result as SignalFluctResult, networkName)
    } else if (checkId === 'recv_sat') {
      saveRecvSatReport(result as RecvSatResult, networkName)
    } else if (checkId === 'multipop_adj') {
      saveMultiPopReport(result as MultiPopResult, networkName)
    }
  }

  const isSwVersion = checkId === 'sw_version'
  const isAntenna = checkId === 'antenna_misalign'
  const isRfReflection = checkId === 'rf_reflection'
  const isYStreet = checkId === 'ystreet_sat'
  const isSignalFluct = checkId === 'signal_fluct'
  const isRecvSat = checkId === 'recv_sat'
  const isMultiPop = checkId === 'multipop_adj'

  const totalCount = selectedChecks.length

  const actionBar = (
    <>
      <div className="flex gap-2">
        <button
          className="btn-secondary"
          onClick={() => setIndex((i) => Math.max(0, i - 1))}
          disabled={index === 0}
        >
          ← Previous
        </button>
        <button
          className="btn-secondary"
          onClick={() => setIndex((i) => Math.min(totalCount - 1, i + 1))}
          disabled={index >= totalCount - 1}
        >
          Next →
        </button>
      </div>
      <div className="flex gap-2">
        <button className="btn-outline" onClick={onSave} disabled={!result}>Save report ↓</button>
        <button className="btn-primary" onClick={() => navigate('/checks')}>Run another</button>
      </div>
    </>
  )

  return (
    <Shell step={4} networkName={networkName} actionBar={actionBar}>
      <div className="mb-4 flex items-start justify-between border-b border-border pb-4">
        <div>
          <div className="mb-[3px] text-base font-semibold">
            {display.icon} {display.title}
          </div>
          <div className="text-[11px] text-text-muted">
            {networkName} · Check {index + 1} of {totalCount}
          </div>
        </div>
        <div className="text-right text-[11px] text-text-hint">
          Completed
          <br />
          just now
        </div>
      </div>

      {!result && (
        <div className="py-8 text-center text-sm text-text-muted">No result for this check.</div>
      )}

      {result != null && isSwVersion ? (
        isSwVersionShape(result) ? (
          <SwVersionResults result={result as SwVersionResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
      {result != null && isAntenna ? (
        isAntennaShape(result) ? (
          <AntennaResults result={result as AntennaResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
      {result != null && isRfReflection ? (
        isRfReflectionShape(result) ? (
          <RfReflectionResults result={result as RfReflectionResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
      {result != null && isYStreet ? (
        isYStreetShape(result) ? (
          <YStreetResults result={result as YStreetResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
      {result != null && isSignalFluct ? (
        isSignalFluctShape(result) ? (
          <SignalFluctResults result={result as SignalFluctResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
      {result != null && isRecvSat ? (
        isRecvSatShape(result) ? (
          <RecvSatResults result={result as RecvSatResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
      {result != null && isMultiPop ? (
        isMultiPopShape(result) ? (
          <MultiPopResults result={result as MultiPopResult} networkName={networkName || ''} />
        ) : (
          <MalformedResult />
        )
      ) : null}
    </Shell>
  )
}
