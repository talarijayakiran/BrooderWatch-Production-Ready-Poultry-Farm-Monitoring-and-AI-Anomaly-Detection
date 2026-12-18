import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { ErrorState } from '../components/feedback/StatePanel'
import { ButtonLink } from '../components/ui/Button'
import { ProtectedRoute } from '../features/auth/ProtectedRoute'
import { SignInPage } from '../features/auth/SignInPage'
import { FarmMonitoringPage } from '../features/farms/FarmMonitoringPage'
import { FarmOverviewPage } from '../features/farms/FarmOverviewPage'
import { ProductionAnomaliesPage } from '../features/farms/ProductionAnomaliesPage'
import { InvestigationResponsePage } from '../features/farms/InvestigationResponsePage'
import { UserManagementPage } from '../features/users/UserManagementPage'
import { WelcomePage } from '../features/welcome/WelcomePage'
import { AppShell } from '../layout/AppShell'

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
        <Route element={<SignInPage />} path="/sign-in" />
        <Route
          element={
            <ProtectedRoute>
              <AppShell />
            </ProtectedRoute>
          }
          path="/app"
        >
          <Route element={<Navigate replace to="/app/overview" />} index />
          <Route element={<FarmOverviewPage />} path="overview" />
          <Route element={<FarmMonitoringPage />} path="monitoring" />
          <Route element={<ProductionAnomaliesPage />} path="analytics" />
          <Route element={<InvestigationResponsePage />} path="investigations" />
          <Route
            element={
              <ProtectedRoute requiredRole="farm_admin">
                <UserManagementPage />
              </ProtectedRoute>
            }
            path="users"
          />
        </Route>
        <Route element={<NotFoundPage />} path="*" />
      </Routes>
    </BrowserRouter>
  )
}
