import { apiRequest } from './client.ts'

export interface InvestigationEvidence {
  evidence_id: string
  record_id: string
  recorded_at: string
  measurement: string
  value: number
  unit: string
  source: 'recent' | 'historical'
}

export interface InvestigationHypothesis {
  category: string
  statement: string
  evidence_ids: string[]
}

export interface InvestigationCheck {
  instruction: string
  evidence_ids: string[]
}

export interface InvestigationResponse {
  investigation_id: string
  farm_id: string
  flock_id: string
  investigated_at: string
  status: 'completed' | 'insufficient_evidence'
  evidence_provenance: string
  summary: string
  summary_evidence_ids: string[]
  observed_abnormal_conditions: string[]
  evidence: InvestigationEvidence[]
  historical_comparisons: Array<Record<string, string | number>>
  hypotheses: InvestigationHypothesis[]
  recommended_checks: InvestigationCheck[]
  data_quality_warnings: string[]
  unknowns: string[]
  limitations: string[]
  risk_assessment: Record<string, unknown>
  model_provider: string
  model_name: string
}

export interface InvestigationRecord {
  schema_version: number
  investigation_id: string
  prediction_run_id: string
  ingestion_id: string
  farm_id: string
  flock_id: string
  requested_by_user_id: string
  request_metadata: {
    target_record_ids: string[]
    investigation_record_ids: string[]
    anomaly_record_ids: string[]
    history_source_ids: string[]
  }
  status: 'pending' | 'running' | 'completed' | 'insufficient_evidence' | 'failed'
  created_at: string
  started_at: string | null
  completed_at: string | null
  response: InvestigationResponse | null
  failure: { code: string; message: string } | null
}

export interface IncidentRecord {
  schema_version: number
  incident_id: string
  farm_id: string
  flock_id: string
  prediction_run_id: string
  investigation_id: string
  finding_index: number
  title: string
  description: string
  evidence_ids: string[]
  severity: 'unclassified'
  status: 'open' | 'acknowledged' | 'resolved'
  created_at: string
  updated_at: string
  created_by_user_id: string
  assigned_user_id: string | null
}

export interface NotificationRecord {
  schema_version: number
  notification_id: string
  user_id: string
  farm_id: string
  kind: 'investigation_outcome' | 'incident_created'
  title: string
  message: string
  resource_type: 'investigation' | 'incident'
  resource_id: string
  created_at: string
  read_at: string | null
}

export interface AuditRecord {
  schema_version: number
  event_id: string
  farm_id: string
  actor_user_id: string
  action: string
  resource_type: string
  resource_id: string
  occurred_at: string
  details: Record<string, string>
}

export function startInvestigation(runId: string, signal?: AbortSignal) {
  return apiRequest<InvestigationRecord>(
    `prediction-runs/${encodeURIComponent(runId)}/investigations`,
    { method: 'POST', signal },
    120_000,
  )
}

export function listInvestigations(
  farmId: string,
  flockId?: string,
  signal?: AbortSignal,
) {
  const params = new URLSearchParams({ farm_id: farmId })
  if (flockId) params.set('flock_id', flockId)
  return apiRequest<InvestigationRecord[]>(`investigations?${params.toString()}`, { signal })
}

export function getInvestigation(investigationId: string, signal?: AbortSignal) {
  return apiRequest<InvestigationRecord>(
    `investigations/${encodeURIComponent(investigationId)}`,
    { signal },
  )
}

export function createIncident(
  input: { investigation_id: string; finding_index: number; title: string; description: string },
  signal?: AbortSignal,
) {
  return apiRequest<IncidentRecord>('incidents', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
    signal,
  })
}

export function listIncidents(farmId: string, signal?: AbortSignal) {
  const params = new URLSearchParams({ farm_id: farmId })
  return apiRequest<IncidentRecord[]>(`incidents?${params.toString()}`, { signal })
}

export function updateIncidentStatus(
  incidentId: string,
  status: IncidentRecord['status'],
  signal?: AbortSignal,
) {
  return apiRequest<IncidentRecord>(`incidents/${encodeURIComponent(incidentId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
    signal,
  })
}

export function listNotifications(signal?: AbortSignal) {
  return apiRequest<NotificationRecord[]>('notifications', { signal })
}

export function markNotificationRead(notificationId: string, signal?: AbortSignal) {
  return apiRequest<NotificationRecord>(
    `notifications/${encodeURIComponent(notificationId)}/read`,
    { method: 'PATCH', signal },
  )
}

export function listFarmAudit(farmId: string, signal?: AbortSignal) {
  return apiRequest<AuditRecord[]>(`farms/${encodeURIComponent(farmId)}/audit`, { signal })
}
