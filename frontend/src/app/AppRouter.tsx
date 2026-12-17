import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { ErrorState, UnavailableState } from '../components/feedback/StatePanel'
import { Icon } from '../components/icons/Icon'
import { ButtonLink } from '../components/ui/Button'
import { FarmMonitoringPage } from '../features/farms/FarmMonitoringPage'
import { FarmOverviewPage } from '../features/farms/FarmOverviewPage'
import { AppShell } from '../layout/AppShell'
import { PageContainer } from '../layout/PageContainer'
import { WelcomePage } from '../features/welcome/WelcomePage'

interface PlaceholderPageProps {
  eyebrow: string
  title: string
  description: string
}

function PlaceholderPage({ eyebrow, title, description }: PlaceholderPageProps) {
  return (
    <PageContainer className="placeholder-page">
      <header className="placeholder-page__heading">
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p>{description}</p>
      </header>
      <div className="placeholder-panel">
        <UnavailableState
          description="This page is a navigation placeholder only. No farm values, history, alerts, or user account are being simulated."
          title="Not implemented yet"
        />
      </div>
    </PageContainer>
  )
}

function SignInUnavailablePage() {
  return (
    <main className="auth-placeholder">
      <div className="auth-placeholder__content">
        <Brand className="auth-placeholder__brand" />
        <p className="eyebrow">Authentication unavailable</p>
        <h1>Sign-in is not ready yet.</h1>
        <UnavailableState
          description="The backend does not currently provide authentication. No credentials were collected and this preview is not protected."
          title="No account session is active"
        />
        <Link className="auth-placeholder__back" to="/">
          <Icon name="chevron-left" size={16} />
          Return to welcome page
        </Link>
      </div>
    </main>
  )
}

function NotFoundPage() {
  return (
    <main className="not-found">
      <div className="not-found__content">
        <Brand />
        <p className="eyebrow">Page not found</p>
        <h1>This page is outside the current workspace.</h1>
        <ErrorState
          description="The address may be outdated, or the page may not be part of this phase."
          title="We could not find that page"
        />
        <ButtonLink className="not-found__action" to="/">
          Return to welcome page
        </ButtonLink>
      </div>
    </main>
  )
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<WelcomePage />} path="/" />
        <Route element={<SignInUnavailablePage />} path="/sign-in" />
        <Route element={<AppShell />} path="/app">
          <Route element={<Navigate replace to="/app/overview" />} index />
          <Route element={<FarmOverviewPage />} path="overview" />
          <Route element={<FarmMonitoringPage />} path="monitoring" />
          <Route
            element={
              <PlaceholderPage
                description="Prediction exploration can be connected in a later phase. Trends and record-level evidence are not available through the current API."
                eyebrow="Coming in a later phase"
                title="Production & Anomalies"
              />
            }
            path="analytics"
          />
          <Route
            element={
              <PlaceholderPage
                description="The investigation API exists, but this phase does not implement its request form or report workflow. Incident and notification APIs are not available."
                eyebrow="Coming in a later phase"
                title="AI Investigation & Response"
              />
            }
            path="investigations"
          />
        </Route>
        <Route element={<NotFoundPage />} path="*" />
      </Routes>
    </BrowserRouter>
  )
}
