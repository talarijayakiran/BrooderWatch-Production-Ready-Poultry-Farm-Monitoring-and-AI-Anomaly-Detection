import { NavLink } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { Icon, type IconName } from '../components/icons/Icon'
import { useAuth } from '../features/auth/useAuth'
import { canManageUsers } from '../lib/api/auth'

interface NavItem {
  to: string
  label: string
  icon: IconName
}

const baseNavigation: NavItem[] = [
  { to: '/app/overview', label: 'Overview', icon: 'grid' },
  { to: '/app/monitoring', label: 'Farm Monitoring', icon: 'farm' },
  { to: '/app/analytics', label: 'Production & Anomalies', icon: 'chart' },
  { to: '/app/investigations', label: 'AI Investigation & Response', icon: 'sparkles' },
]

interface SidebarProps {
  open: boolean
  onNavigate: () => void
}

export function Sidebar({ open, onNavigate }: SidebarProps) {
  const { user } = useAuth()
  const navigation: NavItem[] = canManageUsers(user?.role)
    ? [
        ...baseNavigation,
        { to: '/app/users', label: 'User Management', icon: 'shield' },
      ]
    : baseNavigation

  return (
    <aside
      aria-label="Application navigation"
      className={`sidebar${open ? ' sidebar--open' : ''}`}
      id="application-sidebar"
    >
      <Brand />
      <p className="sidebar__label">Workspace</p>
      <nav className="sidebar__nav">
        {navigation.map((item) => (
          <NavLink
            className="sidebar__link"
            key={item.to}
            onClick={onNavigate}
            to={item.to}
          >
            <span className="sidebar__link-icon">
              <Icon name={item.icon} size={18} />
            </span>
            {item.label}
          </NavLink>
        ))}
      </nav>
      <div className="sidebar__footer">
        <strong>Decision support, not diagnosis</strong>
        Observation source and farm context must be verified before interpretation.
      </div>
    </aside>
  )
}
