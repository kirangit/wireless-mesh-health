interface Props {
  current: 1 | 2 | 3 | 4
}

const STEPS = ['Auth', 'Network', 'Checks', 'Results']

export function Stepper({ current }: Props) {
  return (
    <div className="flex items-center border-b border-border bg-surface px-5 py-3">
      {STEPS.map((name, i) => {
        const idx = (i + 1) as 1 | 2 | 3 | 4
        const isActive = idx === current
        const isDone = idx < current
        const isIdle = idx > current
        return (
          <div key={name} className="flex flex-1 items-center last:flex-none">
            <div className="flex items-center gap-[6px]">
              <div
                className={
                  'flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full text-[10px] font-semibold ' +
                  (isDone
                    ? 'bg-[#dcf5e8] text-[#166534]'
                    : isActive
                    ? 'bg-[#dbeafe] text-[#1a4fd8]'
                    : 'border border-border bg-white text-text-hint')
                }
              >
                {isDone ? '✓' : idx}
              </div>
              <div
                className={
                  'text-[11px] ' +
                  (isActive ? 'font-medium text-[#1a4fd8]' : 'text-text-muted')
                }
              >
                {name}
              </div>
            </div>
            {idx < 4 && <div className="mx-2 h-px flex-1 bg-border" />}
            {/* idle var unused but kept for readability */}
            <span className="hidden">{isIdle ? 'idle' : ''}</span>
          </div>
        )
      })}
    </div>
  )
}
