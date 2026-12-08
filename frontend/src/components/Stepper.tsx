interface StepperProps {
  current: number
}

const STEPS = ['Choose schema', 'Upload file', 'Map columns', 'Review & export']

export function Stepper({ current }: StepperProps) {
  return (
    <nav className="stepper" aria-label="Import progress">
      {STEPS.map((label, index) => {
        const step = index + 1
        const state = step < current ? 'complete' : step === current ? 'active' : 'upcoming'
        return (
          <div className={`stepper-item ${state}`} key={label}>
            <span className="stepper-mark" aria-hidden="true">
              {state === 'complete' ? (
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none">
                  <path
                    d="M3.5 8.5 6.5 11.5 12.5 5"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              ) : (
                step
              )}
            </span>
            <span className="stepper-label">{label}</span>
          </div>
        )
      })}
    </nav>
  )
}
