import { createContext, useContext } from 'react'
import type { UserPublic } from '../../lib/api/auth'

export interface AuthContextValue {
  accessToken: string | null
  user: UserPublic | null
  isAuthenticated: boolean
  sessionNotice: string | null
  clearSessionNotice: () => void
  signIn: (username: string, password: string) => Promise<UserPublic>
  signOut: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
