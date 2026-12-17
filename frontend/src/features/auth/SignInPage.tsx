import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Brand } from '../../components/Brand'
import { ErrorState } from '../../components/feedback/StatePanel'
import { Icon } from '../../components/icons/Icon'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input } from '../../components/ui/Input'
import { ApiError } from '../../lib/api/client'
import { useAuth } from './useAuth'

interface LocationState {
  from?: string
}

function safeRedirectTarget(state: unknown): string {
  if (
    state &&
    typeof state === 'object' &&
    'from' in state &&
    typeof (state as LocationState).from === 'string'
  ) {
    const candidate = (state as LocationState).from as string
    if (candidate.startsWith('/app')) {
      return candidate
    }
  }
  return '/app/overview'
}

export function SignInPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const target = safeRedirectTarget(location.state)

  if (auth.isAuthenticated) {
    return <Navigate replace to={target} />
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!username.trim() || !password) {
      setErrorMessage('Enter both your username and password.')
      return
    }
    setSubmitting(true)
    setErrorMessage(null)
    auth.clearSessionNotice()
    try {
      await auth.signIn(username.trim(), password)
      navigate(target, { replace: true })
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 401) {
          setErrorMessage('Invalid username or password.')
        } else {
          setErrorMessage(error.message)
        }
      } else {
        setErrorMessage('Sign-in could not be completed.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="auth-placeholder">
      <div className="auth-placeholder__content">
        <Brand className="auth-placeholder__brand" />
        <p className="eyebrow">Operator access</p>
        <h1>Sign in to BrooderWatch</h1>
        <p className="auth-subtitle">
          Access authorized farms, monitoring records, and role-permitted actions.
        </p>

        {auth.sessionNotice && (
          <div className="auth-notice">
            <ErrorState description={auth.sessionNotice} title="Session ended" />
          </div>
        )}

        <Card className="auth-card">
          <form className="auth-form" noValidate onSubmit={handleSubmit}>
            <Input
              autoComplete="username"
              disabled={submitting}
              label="Username or email"
              onChange={(event) => setUsername(event.currentTarget.value)}
              placeholder="operator@farm.example"
              required
              type="text"
              value={username}
            />
            <Input
              autoComplete="current-password"
              disabled={submitting}
              label="Password"
              onChange={(event) => setPassword(event.currentTarget.value)}
              required
              type="password"
              value={password}
            />
            {errorMessage && (
              <p aria-live="assertive" className="auth-form__error" role="alert">
                {errorMessage}
              </p>
            )}
            <Button disabled={submitting} type="submit" variant="primary">
              {submitting ? 'Signing in…' : 'Sign in'}
            </Button>
          </form>
          <p className="auth-session-note">
            Sessions use short-lived in-memory tokens. Refreshing the browser tab requires signing in again.
          </p>
        </Card>

        <Link className="auth-placeholder__back" to="/">
          <Icon name="chevron-left" size={16} />
          Return to welcome page
        </Link>
      </div>
    </main>
  )
}
