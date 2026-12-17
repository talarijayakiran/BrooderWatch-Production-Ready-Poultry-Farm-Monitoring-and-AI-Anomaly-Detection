type StatusTone = 'ready' | 'warning' | 'unavailable'

interface StatusIndicatorProps {
  label: string
  tone?: StatusTone
}

export function StatusIndicator({ label, tone = 'unavailable' }: StatusIndicatorProps) {
  return (
    <span className={`status-indicator status-indicator--${tone}`}>
      <span aria-hidden="true" className="status-indicator__dot" />
      {label}
    </span>
  )
}
