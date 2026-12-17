import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'

export function AppShell() {
  const [openMenuPath, setOpenMenuPath] = useState<string | null>(null)
  const location = useLocation()
  const menuOpen = openMenuPath === location.pathname

  useEffect(() => {
    if (!menuOpen) {
      return
    }

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpenMenuPath(null)
      }
    }

    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [menuOpen])

  return (
    <div className="shell">
      <a className="shell-skip-link" href="#shell-main">
        Skip to main content
      </a>
      <div className="shell__layout">
        <Sidebar onNavigate={() => setOpenMenuPath(null)} open={menuOpen} />
        {menuOpen && (
          <button
            aria-label="Close navigation menu"
            className="mobile-scrim mobile-scrim--visible"
            onClick={() => setOpenMenuPath(null)}
            type="button"
          />
        )}
        <div className="shell__main">
          <Topbar
            menuOpen={menuOpen}
            onMenuClick={() =>
              setOpenMenuPath(menuOpen ? null : location.pathname)
            }
            pathname={location.pathname}
          />
          <main className="shell-content" id="shell-main">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  )
}
