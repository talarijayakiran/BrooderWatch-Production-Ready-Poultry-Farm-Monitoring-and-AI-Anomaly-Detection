import assert from 'node:assert/strict'
import { afterEach, describe, it } from 'node:test'
import { configureAuthHandlers } from '../src/lib/api/client.ts'
import {
  getLatestPredictionRunForIngestion,
  getPredictionRun,
  getPredictionRunResults,
  startPredictionRun,
  type PredictionRun,
} from '../src/lib/api/predictionRuns.ts'
import { getPredictionRunViewState } from '../src/features/farms/predictionRunState.ts'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
  configureAuthHandlers({ getAccessToken: () => null, onUnauthorized: null })
})

const run: PredictionRun = {
  schema_version: 1,
  run_id: 'run-id',
  ingestion_id: 'ingestion-id',
  farm_id: 'FARM-001',
  flock_id: 'FLOCK-001',
  target_source_id: 'ingestion:ingestion-id',
  history_source_ids: [],
  status: 'completed',
  created_at: '2026-12-18T10:00:00Z',
  started_at: '2026-12-18T10:00:01Z',
  completed_at: '2026-12-18T10:00:02Z',
  model_version: '0.1.0',
  feature_contract_version: '1.0',
  target_record_count: 1,
  history_observation_count: 0,
  prediction_count: 1,
  farm_configuration: null,
  flock_configuration: null,
  failure: null,
}

describe('prediction run API client', () => {
  it('sends the ingestion ID and idempotency key and retrieves run results', async () => {
    const calls: Array<{ url: string; method: string; key: string | null; body: string | null }> = []
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers)
      calls.push({
        url: String(input),
        method: init?.method ?? 'GET',
        key: headers.get('Idempotency-Key'),
        body: typeof init?.body === 'string' ? init.body : null,
      })
      return new Response(JSON.stringify({ run_id: 'run-id' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }) as typeof fetch

    await startPredictionRun('ingestion-id', 'retry-safe-key')
    await getLatestPredictionRunForIngestion('ingestion-id')
    await getPredictionRun('run-id')
    await getPredictionRunResults('run-id')

    assert.deepEqual(calls, [
      {
        url: '/api/v1/prediction-runs',
        method: 'POST',
        key: 'retry-safe-key',
        body: JSON.stringify({ ingestion_id: 'ingestion-id' }),
      },
      {
        url: '/api/v1/prediction-runs/by-ingestion/ingestion-id',
        method: 'GET',
        key: null,
        body: null,
      },
      { url: '/api/v1/prediction-runs/run-id', method: 'GET', key: null, body: null },
      {
        url: '/api/v1/prediction-runs/run-id/predictions',
        method: 'GET',
        key: null,
        body: null,
      },
    ])
  })
})

describe('prediction run presentation states', () => {
  it('distinguishes no run and processing states', () => {
    assert.deepEqual(
      getPredictionRunViewState({ run: null, results: null, submitting: false, error: null }),
      { kind: 'no_run' },
    )
    assert.deepEqual(
      getPredictionRunViewState({ run: null, results: null, submitting: true, error: null }),
      { kind: 'processing' },
    )
  })

  it('distinguishes failed runs and unavailable results', () => {
    assert.deepEqual(
      getPredictionRunViewState({
        run: { ...run, status: 'failed', failure: { code: 'failed', message: 'Safe failure' } },
        results: null,
        submitting: false,
        error: null,
      }),
      { kind: 'failed', message: 'Safe failure' },
    )
    assert.deepEqual(
      getPredictionRunViewState({ run, results: null, submitting: false, error: 'Could not retrieve results' }),
      { kind: 'results_unavailable', message: 'Could not retrieve results' },
    )
  })

  it('exposes completed results only when both metadata and predictions are present', () => {
    const results = { run_id: 'run-id', prediction_count: 0, predictions: [] }
    assert.deepEqual(
      getPredictionRunViewState({ run, results, submitting: false, error: null }),
      { kind: 'completed', run, results },
    )
  })
})
