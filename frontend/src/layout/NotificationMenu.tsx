import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError } from '../lib/api/client'
import { listNotifications, markNotificationRead, type NotificationRecord } from '../lib/api/responseWorkflows'
import { Icon } from '../components/icons/Icon'
import { IconButton } from '../components/ui/IconButton'
import { countUnreadNotifications } from '../features/farms/responseWorkflowState'

export function NotificationMenu() {
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [items, setItems] = useState<NotificationRecord[]>([])
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()
  const unread = countUnreadNotifications(items)

  async function refresh() {
    setLoading(true)
    try {
      setItems(await listNotifications())
      setError(null)
    } catch (cause: unknown) {
      setError(cause instanceof ApiError ? cause.message : 'Notifications could not be loaded.')
    } finally {
      setLoading(false)
    }
  }

  async function toggle() {
    const next = !open
    setOpen(next)
    if (next) await refresh()
  }

  async function openNotification(item: NotificationRecord) {
    if (item.read_at === null) {
      try {
        const updated = await markNotificationRead(item.notification_id)
        setItems((current) => current.map((record) => record.notification_id === updated.notification_id ? updated : record))
      } catch (cause: unknown) {
        setError(cause instanceof ApiError ? cause.message : 'Notification could not be marked as read.')
        return
      }
    }
    setOpen(false)
    navigate('/app/investigations')
  }

  return (
    <div className="notification-menu">
      <IconButton aria-expanded={open} label={`Notifications${unread ? `, ${unread} unread` : ''}`} onClick={() => void toggle()}>
        <Icon name="bell" size={18} />
        {unread > 0 && <span className="notification-menu__count">{unread}</span>}
      </IconButton>
      {open && <section aria-label="Notifications" className="notification-menu__panel">
        <div className="notification-menu__heading"><strong>Notifications</strong><button onClick={() => void refresh()} type="button">Refresh</button></div>
        {loading && <p role="status">Loading notifications…</p>}
        {error && <p className="notification-menu__error" role="alert">{error}</p>}
        {!loading && !error && items.length === 0 && <p>No notifications yet.</p>}
        {!loading && items.map((item) => <button className="notification-menu__item" key={item.notification_id} onClick={() => void openNotification(item)} type="button">
          <span className="notification-menu__item-title">{item.title}{item.read_at === null && <span aria-label="Unread"> · New</span>}</span>
          <span>{item.message}</span>
          <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
        </button>)}
      </section>}
    </div>
  )
}
