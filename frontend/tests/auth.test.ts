import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { afterEach, describe, it } from 'node:test'
import {
  canManageUsers,
  canPerformOperationalWrites,
  formatRoleLabel,
  loginRequest,
  logoutAndClearSession,
} from '../src/lib/api/auth.ts'
import { apiRequest, configureAuthHandlers } from '../src/lib/api/client.ts'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  configureAuthHandlers({
    getAccessToken: () => null,
    onUnauthorized: null,
  })
})

describe('frontend auth API client', () => {
  it('attaches Bearer token from in-memory provider and skips auth on login', async () => {
    const calls: Array<{ url: string; authHeader: string | null }> = []
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      calls.push({
        url: String(input),
        authHeader: headers.get('Authorization'),
      })
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }) as typeof fetch

    configureAuthHandlers({
      getAccessToken: () => 'in-memory-jwt-token',
      onUnauthorized: null,
    })

    await apiRequest('farms')
    await loginRequest('admin@farm.example', 'CorrectPassphrase123!')

    assert.deepEqual(calls, [
      { url: '/api/v1/farms', authHeader: 'Bearer in-memory-jwt-token' },
      { url: '/api/v1/auth/login', authHeader: null },
    ])
  })

  it('invokes unauthorized handler on 401 for authenticated API requests', async () => {
    let unauthorizedCalls = 0
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ detail: 'Invalid token' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      })) as typeof fetch

    configureAuthHandlers({
      getAccessToken: () => 'expired-token',
      onUnauthorized: () => {
        unauthorizedCalls += 1
      },
    })

    await assert.rejects(
      () => apiRequest('farms'),
      (error: unknown) =>
        error instanceof Error &&
        error.message === 'Sign-in is required to continue.',
    )
    assert.equal(unauthorizedCalls, 1)

    await assert.rejects(() => loginRequest('admin', 'wrong'))
    assert.equal(unauthorizedCalls, 1)
  })

  it('maps role labels and UI capability helpers accurately', () => {
    assert.equal(formatRoleLabel('farm_admin'), 'Farm Admin')
    assert.equal(formatRoleLabel('farm_operator'), 'Farm Operator')
    assert.equal(formatRoleLabel('farm_viewer'), 'Farm Viewer')

    assert.equal(canManageUsers('farm_admin'), true)
    assert.equal(canManageUsers('farm_operator'), false)
    assert.equal(canManageUsers('farm_viewer'), false)

    assert.equal(canPerformOperationalWrites('farm_admin'), true)
    assert.equal(canPerformOperationalWrites('farm_operator'), true)
    assert.equal(canPerformOperationalWrites('farm_viewer'), false)
  })

  it('clears local session state when the logout API request fails', async () => {
    let session: { accessToken: string | null; user: string | null } = {
      accessToken: 'active-token',
      user: 'operator',
    }
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ detail: 'Unavailable' }), {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      })) as typeof fetch

    await logoutAndClearSession(() => {
      session = { accessToken: null, user: null }
    })

    assert.deepEqual(session, { accessToken: null, user: null })
  })

  it('documents client-side logout and server token validity consistently', () => {
    const documentation = readFileSync(
      new URL('../../docs/engineering/phase07a_authentication_authorization.md', import.meta.url),
      'utf8',
    )

    assert.match(documentation, /logout clears the client-side in-memory token/i)
    assert.match(
      documentation,
      /remains valid until expiry or\s+token-version invalidation/i,
    )
    assert.match(documentation, /does not revoke the JWT/i)
  })
})
