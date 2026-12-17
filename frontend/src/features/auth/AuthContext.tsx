import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import {
  loginRequest,
  logoutAndClearSession,
  type UserPublic,
} from '../../lib/api/auth'
import { configureAuthHandlers } from '../../lib/api/client'
import { AuthContext, type AuthContextValue } from './useAuth'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(null)
  const [user, setUser] = useState<UserPublic | null>(null)
  const [sessionNotice, setSessionNotice] = useState<string | null>(null)
  const tokenRef = useRef<string | null>(null)

  const handleUnauthorized = useCallback(() => {
    const hadSession = tokenRef.current !== null
    tokenRef.current = null
    setAccessToken(null)
    setUser(null)
    if (hadSession) {
      setSessionNotice('Your session expired or is no longer valid. Please sign in again.')
    }
  }, [])

  useEffect(() => {
    configureAuthHandlers({
      getAccessToken: () => tokenRef.current,
      onUnauthorized: handleUnauthorized,
    })
    return () => {
      configureAuthHandlers({
        getAccessToken: () => null,
        onUnauthorized: null,
      })
    }
  }, [handleUnauthorized])

  const signIn = useCallback(async (username: string, password: string) => {
    const response = await loginRequest(username, password)
    tokenRef.current = response.access_token
    setAccessToken(response.access_token)
    setUser(response.user)
    setSessionNotice(null)
    return response.user
  }, [])

  const signOut = useCallback(async () => {
    const clearLocalSession = () => {
      tokenRef.current = null
      setAccessToken(null)
      setUser(null)
      setSessionNotice(null)
    }
    if (tokenRef.current) {
      await logoutAndClearSession(clearLocalSession)
      return
    }
    clearLocalSession()
  }, [])

  const clearSessionNotice = useCallback(() => {
    setSessionNotice(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      accessToken,
      user,
      isAuthenticated: accessToken !== null && user !== null,
      sessionNotice,
      clearSessionNotice,
      signIn,
      signOut,
    }),
    [accessToken, user, sessionNotice, clearSessionNotice, signIn, signOut],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
