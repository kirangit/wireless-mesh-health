import { ReactNode } from 'react'
import { Stepper } from './Stepper'
import { Topbar } from './Topbar'

interface Props {
  step: 1 | 2 | 3 | 4
  networkName?: string | null
  children: ReactNode
  actionBar?: ReactNode
}

export function Shell({ step, networkName, children, actionBar }: Props) {
  return (
    <div className="mx-auto my-6 w-full max-w-[680px] overflow-hidden rounded-xl border border-border bg-white shadow-sm">
      <Topbar step={step} networkName={networkName} />
      <Stepper current={step} />
      <div className="px-5 py-6 sm:px-6">{children}</div>
      {actionBar && (
        <div className="flex items-center justify-between gap-3 border-t border-border bg-surface px-5 py-[14px]">
          {actionBar}
        </div>
      )}
    </div>
  )
}
