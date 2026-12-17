import type { ReactNode } from 'react'
import { Icon } from '../icons/Icon'

interface StatePanelProps {
  title: string
  description: string
  icon?: 'activity' | 'shield' | 'sparkles'
  action?: ReactNode
  variant?: 'neutral' | 'error'
  role?: 'status' | 'alert'
}

function StatePanel({
  title,
  description,
  icon = 'activity',
  action,
  variant = 'neutral',
  role = 'status',
}: StatePanelProps) {
  return (
    <section
      aria-live={role === 'alert' ? 'assertive' : 'polite'}
      className={`state-panel${variant === 'error' ? ' state-panel--error' : ''}`}
      role={role}
    >
      <span className="state-panel__icon">
        <Icon name={icon} size={22} />
      </span>
      <h2>{title}</h2>
      <p>{description}</p>
      {action && <div className="state-panel__action">{action}</div>}
    </section>
  )
}

interface StateMessageProps {
  title: string
  description: string
}

export function EmptyState(props: StateMessageProps) {
  return <StatePanel {...props} icon="activity" />
}

export function ErrorState(props: StateMessageProps) {
  return <StatePanel {...props} icon="shield" role="alert" variant="error" />
}

export function LoadingState({ title, description }: StateMessageProps) {
  return (
    <section aria-live="polite" className="state-panel" role="status">
      <span aria-hidden="true" className="loading-dots">
        <span />
        <span />
        <span />
      </span>
      <h2>{title}</h2>
      <p>{description}</p>
    </section>
  )
}

export function UnavailableState(props: StateMessageProps) {
  return <StatePanel {...props} icon="sparkles" />
}
