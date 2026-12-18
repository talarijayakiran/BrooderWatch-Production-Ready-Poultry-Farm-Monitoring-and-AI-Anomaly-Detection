import { apiRequest } from './client.ts'

export type PredictionRunStatus = 'pending' | 'running' | 'completed' | 'failed'

export interface PredictionRunFailure {
  code: string
  message: string
}

export interface PredictionRun {
  schema_version: number
  run_id: string
  ingestion_id: string
  farm_id: string
  flock_id: string
  target_source_id: string
  history_source_ids: string[]
  status: PredictionRunStatus
  created_at: string
  started_at: string | null
  completed_at: string | null
  model_version: string
  feature_contract_version: string
  target_record_count: number
  history_observation_count: number | null
  prediction_count: number | null
  farm_configuration: Record<string, unknown> | null
  flock_configuration: Record<string, unknown> | null
  failure: PredictionRunFailure | null
}

export interface PredictionRunPrediction {
  record_id: string
  farm_id: string
  flock_id: string
  recorded_at: string
  is_anomaly: boolean
  anomaly_label: 'normal' | 'anomaly'
  anomaly_score: number
  model_version: string
}

export interface PredictionRunResults {
  run_id: string
  prediction_count: number
  predictions: PredictionRunPrediction[]
}

export function startPredictionRun(
  ingestionId: string,
  idempotencyKey: string,
  signal?: AbortSignal,
  timeoutMs = 120_000,
): Promise<PredictionRun> {
  return apiRequest<PredictionRun>('prediction-runs', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Idempotency-Key': idempotencyKey,
    },
    body: JSON.stringify({ ingestion_id: ingestionId }),
    signal,
  }, timeoutMs)
}

export function getPredictionRun(
  runId: string,
  signal?: AbortSignal,
): Promise<PredictionRun> {
  return apiRequest<PredictionRun>(
    `prediction-runs/${encodeURIComponent(runId)}`,
    { signal },
  )
}

export function getLatestPredictionRunForIngestion(
  ingestionId: string,
  signal?: AbortSignal,
): Promise<PredictionRun> {
  return apiRequest<PredictionRun>(
    `prediction-runs/by-ingestion/${encodeURIComponent(ingestionId)}`,
    { signal },
  )
}

export function getPredictionRunResults(
  runId: string,
  signal?: AbortSignal,
): Promise<PredictionRunResults> {
  return apiRequest<PredictionRunResults>(
    `prediction-runs/${encodeURIComponent(runId)}/predictions`,
    { signal },
  )
}

export function listPredictionRuns(
  farmId: string,
  flockId: string,
  signal?: AbortSignal,
): Promise<PredictionRun[]> {
  const params = new URLSearchParams({ farm_id: farmId, flock_id: flockId })
  return apiRequest<PredictionRun[]>(`prediction-runs?${params.toString()}`, { signal })
}
