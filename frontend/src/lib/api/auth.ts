import { apiRequest } from './client.ts'

export type UserRole = 'farm_admin' | 'farm_operator' | 'farm_viewer'

export interface UserPublic {
  user_id: string
  username: string
  role: UserRole
  authorized_farm_ids: string[]
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: UserPublic
}

export interface UserListResponse {
  users: UserPublic[]
}

export interface CreateUserInput {
  username: string
  password: string
  role: UserRole
  authorized_farm_ids: string[]
  is_active?: boolean
}

export interface UpdateUserInput {
  role?: UserRole
  authorized_farm_ids?: string[]
  is_active?: boolean
}

export function formatRoleLabel(role: UserRole): string {
  switch (role) {
    case 'farm_admin':
      return 'Farm Admin'
    case 'farm_operator':
      return 'Farm Operator'
    case 'farm_viewer':
      return 'Farm Viewer'
  }
}

export function canManageUsers(role: UserRole | null | undefined): boolean {
  return role === 'farm_admin'
}

export function canPerformOperationalWrites(role: UserRole | null | undefined): boolean {
  return role === 'farm_admin' || role === 'farm_operator'
}

export function loginRequest(
  username: string,
  password: string,
  signal?: AbortSignal,
): Promise<LoginResponse> {
  return apiRequest<LoginResponse>('auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
    skipAuth: true,
    signal,
  })
}

export function getCurrentUser(signal?: AbortSignal): Promise<UserPublic> {
  return apiRequest<UserPublic>('auth/me', { signal })
}

export function logoutRequest(): Promise<{ status: string }> {
  return apiRequest<{ status: string }>('auth/logout', { method: 'POST' })
}

export async function logoutAndClearSession(
  clearSession: () => void,
): Promise<void> {
  try {
    await logoutRequest()
  } catch {
    // Logout is client-side for this MVP; local state must clear on API failure.
  } finally {
    clearSession()
  }
}

export function listUsers(signal?: AbortSignal): Promise<UserListResponse> {
  return apiRequest<UserListResponse>('users', { signal })
}

export function createUser(
  input: CreateUserInput,
  signal?: AbortSignal,
): Promise<UserPublic> {
  return apiRequest<UserPublic>('users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
    signal,
  })
}

export function updateUser(
  userId: string,
  input: UpdateUserInput,
  signal?: AbortSignal,
): Promise<UserPublic> {
  return apiRequest<UserPublic>(`users/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
    signal,
  })
}
