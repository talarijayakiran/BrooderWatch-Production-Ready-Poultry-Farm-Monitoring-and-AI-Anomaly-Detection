import assert from 'node:assert/strict'
import { afterEach, describe, it } from 'node:test'
import { configureAuthHandlers } from '../src/lib/api/client.ts'
import {
  createIncident,
  listFarmAudit,
  listInvestigations,
  listNotifications,
  markNotificationRead,
  startInvestigation,
} from '../src/lib/api/responseWorkflows.ts'
import type {
  InvestigationRecord,
  NotificationRecord,
} from '../src/lib/api/responseWorkflows.ts'
import {
  canStartInvestigation,
  countUnreadNotifications,
  getInvestigationDisplayState,
  incidentNextStatuses,
} from '../src/features/farms/responseWorkflowState.ts'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  configureAuthHandlers({ getAccessToken: () => null, onUnauthorized: null })
})

describe('response workflow API client', () => {
  it('uses the authenticated investigation, incident, notification, and audit routes', async () => {
    const calls: Array<{ url: string; method: string; body: string | null; authorization: string | null }> = []
    configureAuthHandlers({ getAccessToken: () => 'test-access-token', onUnauthorized: null })
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      calls.push({
        url: String(input),
        method: init?.method ?? 'GET',
        body: typeof init?.body === 'string' ? init.body : null,
        authorization: headers.get('Authorization'),
      })
      return new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } })
    }) as typeof fetch

    await startInvestigation('run/id')
    await createIncident({ investigation_id: 'investigation-id', finding_index: 1, title: 'Review', description: 'Compare records.' })
    await listInvestigations('FARM 1', 'FLOCK 1')
    await listNotifications()
    await markNotificationRead('notification/id')
    await listFarmAudit('FARM 1')

    assert.deepEqual(calls.map(({ url, method, body }) => ({ url, method, body })), [
      { url: '/api/v1/prediction-runs/run%2Fid/investigations', method: 'POST', body: null },
      { url: '/api/v1/incidents', method: 'POST', body: JSON.stringify({ investigation_id: 'investigation-id', finding_index: 1, title: 'Review', description: 'Compare records.' }) },
      { url: '/api/v1/investigations?farm_id=FARM+1&flock_id=FLOCK+1', method: 'GET', body: null },
      { url: '/api/v1/notifications', method: 'GET', body: null },
      { url: '/api/v1/notifications/notification%2Fid/read', method: 'PATCH', body: null },
      { url: '/api/v1/farms/FARM%201/audit', method: 'GET', body: null },
    ])
    assert.ok(calls.every((call) => call.authorization === 'Bearer test-access-token'))
  })
})

describe('investigation page state', () => {
  const record = (status: InvestigationRecord['status'], responsePresent: boolean): InvestigationRecord => ({
    status,
    response: responsePresent ? ({ summary: 'Persisted report' } as InvestigationRecord['response']) : null,
    failure: status === 'failed' ? { code: 'failed', message: 'Safe failure' } : null,
  } as InvestigationRecord)

  it('hides pending/running reports and shows only completed persisted content', () => {
    assert.equal(getInvestigationDisplayState(record('running', true)).kind, 'processing')
    assert.equal(getInvestigationDisplayState(record('pending', true)).kind, 'processing')
    assert.equal(getInvestigationDisplayState(record('completed', false)).kind, 'unavailable')
    assert.equal(getInvestigationDisplayState(record('completed', true)).kind, 'report')
  })

  it('shows safe failure state and permits investigation only for operators/admins', () => {
    assert.deepEqual(getInvestigationDisplayState(record('failed', false)), {
      kind: 'failed',
      message: 'Safe failure',
    })
    assert.equal(canStartInvestigation('farm_admin', 'completed', false), true)
    assert.equal(canStartInvestigation('farm_operator', 'completed', false), true)
    assert.equal(canStartInvestigation('farm_viewer', 'completed', false), false)
    assert.equal(canStartInvestigation('farm_admin', 'running', false), false)
    assert.equal(canStartInvestigation('farm_admin', 'completed', true), false)
  })

  it('limits incident transitions and counts only unread notifications', () => {
    assert.deepEqual(incidentNextStatuses('open'), ['acknowledged', 'resolved'])
    assert.deepEqual(incidentNextStatuses('acknowledged'), ['resolved'])
    assert.deepEqual(incidentNextStatuses('resolved'), [])
    assert.equal(countUnreadNotifications([
      { read_at: null } as NotificationRecord,
      { read_at: '2026-12-18T00:00:00Z' } as NotificationRecord,
    ]), 1)
  })
})
