import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { ErrorState } from '../../components/feedback/StatePanel'
import { PageContainer } from '../../layout/PageContainer'
import type { UserRole } from '../../lib/api/auth'
import { useAuth } from './useAuth'

interface ProtectedRouteProps {
  children: ReactNode
  requiredRole?: UserRole
}

export function ProtectedRoute({ children, requiredRole }: ProtectedRouteProps) {
  const { isAuthenticated, user } = useAuth()
  const location = useLocation()

  if (!isAuthenticated || !user) {
    return (
      <Navigate
        replace
        state={{ from: `${location.pathname}${location.search}` }}
        to="/sign-in"
      />
    )
  }

  if (requiredRole && user.role !== requiredRole) {
    return (
      <PageContainer className="placeholder-page">
        <ErrorState
          description="Your current role does not have permission to open this section."
          title="Access restricted"
        />
      </PageContainer>
    )
  }

  return <>{children}</>
}
