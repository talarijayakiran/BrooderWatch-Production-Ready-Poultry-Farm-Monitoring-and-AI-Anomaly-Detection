import { ButtonLink } from '../components/ui/Button'
import { Icon } from '../components/icons/Icon'
import { IconButton } from '../components/ui/IconButton'
import { StatusIndicator } from '../components/ui/StatusIndicator'

const pageTitles: Record<string, string> = {
  '/app/overview': 'Overview',
  '/app/monitoring': 'Farm Monitoring',
  '/app/analytics': 'Production & Anomalies',
  '/app/investigations': 'AI Investigation & Response',
}

interface TopbarProps {
  pathname: string
  onMenuClick: () => void
  menuOpen: boolean
}

export function Topbar({ pathname, onMenuClick, menuOpen }: TopbarProps) {
  return (
    <header className="topbar">
      <div className="topbar__leading">
        <IconButton
          aria-controls="application-sidebar"
          aria-expanded={menuOpen}
          className="topbar__mobile-toggle"
          label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          onClick={onMenuClick}
        >
          <Icon name={menuOpen ? 'close' : 'menu'} size={19} />
        </IconButton>
        <p className="topbar__title">{pageTitles[pathname] ?? 'BrooderWatch'}</p>
      </div>
      <div className="topbar__actions">
        <span className="topbar__context">
          <Icon name="farm" size={16} />
          Farm selection is page-specific
        </span>
        <IconButton disabled label="Notifications are unavailable until a notification service is implemented">
          <Icon name="bell" size={18} />
        </IconButton>
        <StatusIndicator label="Preview · not signed in" />
        <ButtonLink size="small" to="/sign-in" variant="secondary">
          Sign in
        </ButtonLink>
      </div>
    </header>
  )
}
