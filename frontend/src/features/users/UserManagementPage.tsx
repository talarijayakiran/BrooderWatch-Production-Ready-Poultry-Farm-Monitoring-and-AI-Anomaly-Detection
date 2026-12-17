import { useEffect, useState, type FormEvent } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../../components/feedback/StatePanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input } from '../../components/ui/Input'
import { PageContainer } from '../../layout/PageContainer'
import {
  createUser,
  formatRoleLabel,
  listUsers,
  updateUser,
  type UserPublic,
  type UserRole,
} from '../../lib/api/auth'
import { ApiError } from '../../lib/api/client'
import { useAuth } from '../auth/useAuth'

export function UserManagementPage() {
  const { user: currentUser } = useAuth()
  const [users, setUsers] = useState<UserPublic[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<UserRole>('farm_operator')
  const [selectedFarms, setSelectedFarms] = useState<string[]>(
    () => currentUser?.authorized_farm_ids ?? [],
  )
  const [submitting, setSubmitting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [actionSuccess, setActionSuccess] = useState<string | null>(null)
  const [updatingUserId, setUpdatingUserId] = useState<string | null>(null)

  const adminFarms = currentUser?.authorized_farm_ids ?? []

  useEffect(() => {
    const controller = new AbortController()
    listUsers(controller.signal)
      .then((response) => {
        setUsers(response.users)
        setLoadError(null)
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(
            error instanceof ApiError
              ? error.message
              : 'User accounts could not be loaded.',
          )
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      })
    return () => controller.abort()
  }, [])

  function toggleFarm(farmId: string) {
    setSelectedFarms((current) =>
      current.includes(farmId)
        ? current.filter((item) => item !== farmId)
        : [...current, farmId],
    )
  }

  async function handleCreateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setActionError(null)
    setActionSuccess(null)

    if (!username.trim()) {
      setActionError('Enter a username or email identifier.')
      return
    }
    if (password.length < 12) {
      setActionError('Password must be at least 12 characters.')
      return
    }
    if (selectedFarms.length === 0) {
      setActionError('Select at least one authorized farm.')
      return
    }

    setSubmitting(true)
    try {
      const created = await createUser({
        username: username.trim(),
        password,
        role,
        authorized_farm_ids: selectedFarms,
      })
      setUsers((current) =>
        [...current, created].sort((a, b) => a.username.localeCompare(b.username)),
      )
      setUsername('')
      setPassword('')
      setRole('farm_operator')
      setActionSuccess(`Provisioned ${created.username} (${formatRoleLabel(created.role)}).`)
    } catch (error) {
      setActionError(
        error instanceof ApiError
          ? error.message
          : 'User could not be created.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  async function handleToggleActive(target: UserPublic) {
    setActionError(null)
    setActionSuccess(null)
    setUpdatingUserId(target.user_id)
    try {
      const updated = await updateUser(target.user_id, {
        is_active: !target.is_active,
      })
      setUsers((current) =>
        current.map((item) => (item.user_id === updated.user_id ? updated : item)),
      )
      setActionSuccess(
        `${updated.username} is now ${updated.is_active ? 'active' : 'inactive'}.`,
      )
    } catch (error) {
      setActionError(
        error instanceof ApiError
          ? error.message
          : 'User status could not be updated.',
      )
    } finally {
      setUpdatingUserId(null)
    }
  }

  async function handleRoleChange(target: UserPublic, nextRole: UserRole) {
    if (nextRole === target.role) {
      return
    }
    setActionError(null)
    setActionSuccess(null)
    setUpdatingUserId(target.user_id)
    try {
      const updated = await updateUser(target.user_id, { role: nextRole })
      setUsers((current) =>
        current.map((item) => (item.user_id === updated.user_id ? updated : item)),
      )
      setActionSuccess(
        `Updated ${updated.username} to ${formatRoleLabel(updated.role)}.`,
      )
    } catch (error) {
      setActionError(
        error instanceof ApiError
          ? error.message
          : 'User role could not be updated.',
      )
    } finally {
      setUpdatingUserId(null)
    }
  }

  return (
    <PageContainer className="data-page">
      <header className="data-page__heading">
        <p className="eyebrow">Administration</p>
        <h1>User Management</h1>
        <p>
          Provision and manage accounts within your authorized farms ({adminFarms.join(', ')}).
          No public registration is permitted.
        </p>
      </header>

      <Card className="user-create-card">
        <h2 className="user-section-title">Provision account</h2>
        <form className="user-create-form" noValidate onSubmit={handleCreateUser}>
          <Input
            autoComplete="off"
            disabled={submitting}
            label="Username or email"
            onChange={(event) => setUsername(event.currentTarget.value)}
            placeholder="operator@farm.example"
            type="text"
            value={username}
          />
          <Input
            autoComplete="new-password"
            disabled={submitting}
            helpText="Minimum 12 characters; stored with Argon2id."
            label="Initial password"
            onChange={(event) => setPassword(event.currentTarget.value)}
            type="password"
            value={password}
          />
          <label className="input-field">
            <span className="input-field__label">Role</span>
            <select
              className="input-field__control"
              disabled={submitting}
              onChange={(event) => setRole(event.currentTarget.value as UserRole)}
              value={role}
            >
              <option value="farm_operator">Farm Operator</option>
              <option value="farm_viewer">Farm Viewer (Read-only)</option>
              <option value="farm_admin">Farm Admin</option>
            </select>
          </label>
          <fieldset className="user-farms-fieldset">
            <legend className="input-field__label">Authorized farms</legend>
            <div className="user-farms-list">
              {adminFarms.map((farmId) => (
                <label className="user-farm-checkbox" key={farmId}>
                  <input
                    checked={selectedFarms.includes(farmId)}
                    disabled={submitting}
                    onChange={() => toggleFarm(farmId)}
                    type="checkbox"
                  />
                  <span>{farmId}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="user-create-form__actions">
            <Button disabled={submitting} type="submit" variant="primary">
              {submitting ? 'Provisioning…' : 'Create user'}
            </Button>
          </div>
        </form>
        {actionError && (
          <p aria-live="assertive" className="auth-form__error" role="alert">
            {actionError}
          </p>
        )}
        {actionSuccess && (
          <p aria-live="polite" className="user-form__success" role="status">
            {actionSuccess}
          </p>
        )}
      </Card>

      {loadError && <ErrorState description={loadError} title="Users could not be loaded" />}
      {!loadError && loading && (
        <LoadingState
          description="Loading accounts within your authorized farm scope."
          title="Loading users"
        />
      )}
      {!loadError && !loading && users.length === 0 && (
        <EmptyState
          description="No user accounts are within your authorized farm scope."
          title="No users found"
        />
      )}
      {!loadError && !loading && users.length > 0 && (
        <section aria-labelledby="users-heading" className="monitoring-section">
          <div className="monitoring-section__heading">
            <div>
              <p className="eyebrow">Directory</p>
              <h2 id="users-heading">Scoped user accounts</h2>
            </div>
            <span>{users.length} accounts</span>
          </div>
          <div className="observation-table-wrap">
            <table className="observation-table">
              <thead>
                <tr>
                  <th scope="col">Username</th>
                  <th scope="col">Role</th>
                  <th scope="col">Authorized farms</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((item) => {
                  const isSelf = item.user_id === currentUser?.user_id
                  const isUpdating = updatingUserId === item.user_id
                  return (
                    <tr key={item.user_id}>
                      <td>
                        {item.username}
                        {isSelf ? ' (you)' : ''}
                      </td>
                      <td>
                        <select
                          aria-label={`Role for ${item.username}`}
                          className="user-role-select"
                          disabled={isSelf || isUpdating}
                          onChange={(event) =>
                            void handleRoleChange(item, event.currentTarget.value as UserRole)
                          }
                          value={item.role}
                        >
                          <option value="farm_admin">Farm Admin</option>
                          <option value="farm_operator">Farm Operator</option>
                          <option value="farm_viewer">Farm Viewer</option>
                        </select>
                      </td>
                      <td>{item.authorized_farm_ids.join(', ')}</td>
                      <td>
                        <Badge tone={item.is_active ? 'teal' : 'neutral'}>
                          {item.is_active ? 'Active' : 'Inactive'}
                        </Badge>
                      </td>
                      <td>
                        <Button
                          disabled={isSelf || isUpdating}
                          onClick={() => void handleToggleActive(item)}
                          size="small"
                          variant="secondary"
                        >
                          {item.is_active ? 'Deactivate' : 'Activate'}
                        </Button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </PageContainer>
  )
}
