import { useEffect, useState } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../../components/feedback/StatePanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { PageContainer } from '../../layout/PageContainer'
import { ApiError } from '../../lib/api/client'
import { canPerformOperationalWrites } from '../../lib/api/auth'
import { useAuth } from '../auth/useAuth'
import { FarmDataControls } from './FarmDataControls'
import { useFarmWorkspace } from './useFarmWorkspace'
import {
  canStartInvestigation,
  getInvestigationDisplayState,
  incidentNextStatuses,
} from './responseWorkflowState'
import { listPredictionRuns, type PredictionRun } from '../../lib/api/predictionRuns'
import {
  createIncident,
  listFarmAudit,
  listIncidents,
  listInvestigations,
  startInvestigation,
  updateIncidentStatus,
  type AuditRecord,
  type IncidentRecord,
  type InvestigationRecord,
} from '../../lib/api/responseWorkflows'

function safeMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'The response workflow could not be loaded.'
}

export function InvestigationResponsePage() {
  const { user } = useAuth()
  const workspace = useFarmWorkspace({ limit: 1, offset: 0 })
  const writable = canPerformOperationalWrites(user?.role)
  const [runs, setRuns] = useState<PredictionRun[]>([])
  const [investigations, setInvestigations] = useState<InvestigationRecord[]>([])
  const [incidents, setIncidents] = useState<IncidentRecord[]>([])
  const [audit, setAudit] = useState<AuditRecord[]>([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const [selectedInvestigationId, setSelectedInvestigationId] = useState('')
  const [settledWorkspaceKey, setSettledWorkspaceKey] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [actionMessage, setActionMessage] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const selectedInvestigation = investigations.find((item) => item.investigation_id === selectedInvestigationId) ?? null
  const completedRuns = runs.filter((run) => run.status === 'completed')
  const selectedRun = completedRuns.find((run) => run.run_id === selectedRunId) ?? null
  const currentWorkspaceKey = `${workspace.selectedFarmId}:${workspace.selectedFlockId}:${reloadKey}`
  const loading = Boolean(workspace.selectedFarmId && workspace.selectedFlockId)
    && settledWorkspaceKey !== currentWorkspaceKey

  useEffect(() => {
    const farmId = workspace.selectedFarmId
    const flockId = workspace.selectedFlockId
    if (!farmId || !flockId) return
    const controller = new AbortController()
    Promise.all([
      listPredictionRuns(farmId, flockId, controller.signal),
      listInvestigations(farmId, flockId, controller.signal),
      listIncidents(farmId, controller.signal),
      listFarmAudit(farmId, controller.signal),
    ])
      .then(([loadedRuns, loadedInvestigations, loadedIncidents, loadedAudit]) => {
        setRuns(loadedRuns)
        setInvestigations(loadedInvestigations)
        setIncidents(loadedIncidents)
        setAudit(loadedAudit)
        setSelectedRunId((current) => loadedRuns.some((item) => item.run_id === current)
          ? current
          : (loadedRuns.find((item) => item.status === 'completed')?.run_id ?? ''))
        setSelectedInvestigationId((current) => loadedInvestigations.some((item) => item.investigation_id === current)
          ? current
          : (loadedInvestigations[0]?.investigation_id ?? ''))
        setError(null)
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setError(safeMessage(cause))
      })
      .finally(() => {
        if (!controller.signal.aborted) setSettledWorkspaceKey(currentWorkspaceKey)
      })
    return () => controller.abort()
  }, [workspace.selectedFarmId, workspace.selectedFlockId, reloadKey, currentWorkspaceKey])

  async function handleInvestigate() {
    const run = completedRuns.find((item) => item.run_id === selectedRunId)
    if (!run || !writable || submitting) return
    setSubmitting(true)
    setError(null)
    setActionMessage(null)
    try {
      const created = await startInvestigation(run.run_id)
      setSelectedInvestigationId(created.investigation_id)
      setActionMessage(created.status === 'failed'
        ? created.failure?.message ?? 'Investigation failed safely.'
        : `Investigation ${created.status.replace('_', ' ')}.`)
      setReloadKey((value) => value + 1)
    } catch (cause: unknown) {
      setError(safeMessage(cause))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleCreateIncident(findingIndex: number, statement: string) {
    if (!selectedInvestigation || !writable || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      const incident = await createIncident({
        investigation_id: selectedInvestigation.investigation_id,
        finding_index: findingIndex,
        title: statement.slice(0, 120),
        description: statement.slice(0, 1200),
      })
      setActionMessage(`Incident ${incident.incident_id} opened for review.`)
      setReloadKey((value) => value + 1)
    } catch (cause: unknown) {
      setError(safeMessage(cause))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleStatusChange(incidentId: string, status: IncidentRecord['status']) {
    setError(null)
    try {
      await updateIncidentStatus(incidentId, status)
      setReloadKey((value) => value + 1)
    } catch (cause: unknown) {
      setError(safeMessage(cause))
    }
  }

  return (
    <PageContainer className="data-page">
      <header className="data-page__heading">
        <p className="eyebrow">Investigation &amp; response</p>
        <h1>Evidence-grounded review</h1>
        <p>Use the existing Gemini investigation service to review a completed model run. Generated explanations are hypotheses; recorded observations remain the evidence.</p>
      </header>
      <FarmDataControls
        farms={workspace.farms} flocks={workspace.flocks} loadingFarms={workspace.loadingFarms}
        onFarmChange={workspace.setSelectedFarmId} onFlockChange={workspace.setSelectedFlockId}
        onSourceChange={workspace.setSelectedSourceId} selectedFarmId={workspace.selectedFarmId}
        selectedFlockId={workspace.selectedFlockId} selectedSourceId={workspace.selectedSourceId}
      />
      {workspace.selectedSource?.synthetic && <p className="workflow-note"><Badge tone="amber">Synthetic demonstration data</Badge> Evidence is from the selected synthetic source.</p>}
      {workspace.error && <ErrorState description={workspace.error} title="Farm context unavailable" />}
      {error && <ErrorState description={error} title="Response workflow error" />}
      {actionMessage && <p className="workflow-message" role="status">{actionMessage}</p>}

      <section className="workflow-section" aria-labelledby="investigation-heading">
        <div className="workflow-section__heading">
          <div><p className="eyebrow">AI investigation</p><h2 id="investigation-heading">Review a completed prediction run</h2></div>
          <Button disabled={!canStartInvestigation(user?.role, selectedRun?.status ?? null, submitting || loading)} onClick={() => void handleInvestigate()}>
            {submitting ? 'Processing…' : 'Start investigation'}
          </Button>
        </div>
        {!writable && <p className="workflow-note">Your role can view authorized investigations but cannot start one or change incidents.</p>}
        <Card>
          <label className="input-field">
            <span className="input-field__label">Completed prediction run</span>
            <select className="input-field__control" onChange={(event) => setSelectedRunId(event.currentTarget.value)} value={selectedRunId}>
              {completedRuns.length === 0 && <option value="">No completed runs available</option>}
              {completedRuns.map((run) => <option key={run.run_id} value={run.run_id}>{run.ingestion_id} · {run.created_at ? new Date(run.created_at).toLocaleString() : run.run_id}</option>)}
            </select>
          </label>
        </Card>
        {loading && <LoadingState description="Loading completed runs and farm-scoped response records." title="Loading response workspace" />}
        {!loading && !error && investigations.length === 0 && <EmptyState description="Completed investigation reports appear here after an authorized operator starts a review." title="No investigation reports" />}
        {!loading && investigations.length > 0 && (
          <Card>
            <label className="input-field">
              <span className="input-field__label">Previous investigation</span>
              <select className="input-field__control" onChange={(event) => setSelectedInvestigationId(event.currentTarget.value)} value={selectedInvestigationId}>
                {investigations.map((item) => <option key={item.investigation_id} value={item.investigation_id}>{new Date(item.created_at).toLocaleString()} · {item.status}</option>)}
              </select>
            </label>
            {selectedInvestigation && <InvestigationReport record={selectedInvestigation} onCreateIncident={handleCreateIncident} writable={writable} submitting={submitting} />}
          </Card>
        )}
      </section>

      <section className="workflow-section" aria-labelledby="incidents-heading">
        <div className="workflow-section__heading"><div><p className="eyebrow">Incident management</p><h2 id="incidents-heading">Farm incidents</h2></div></div>
        {loading ? <LoadingState description="Loading farm incident records." title="Loading incidents" /> : incidents.length === 0
          ? <EmptyState description="An authorized operator can open an incident from a reviewed investigation finding." title="No incidents recorded" />
          : <div className="workflow-card-list">{incidents.map((incident) => (
              <Card key={incident.incident_id}>
                <div className="workflow-section__heading"><div><h3>{incident.title}</h3><p>{incident.description}</p></div><Badge tone={incident.status === 'resolved' ? 'teal' : 'amber'}>{incident.status}</Badge></div>
                <p className="workflow-note">Flock {incident.flock_id} · severity unclassified · {new Date(incident.updated_at).toLocaleString()}</p>
                <p className="workflow-note">Incident {incident.incident_id} · run {incident.prediction_run_id} · investigation {incident.investigation_id}</p>
                <p className="workflow-note">Finding evidence: {incident.evidence_ids.join(', ')}</p>
                {writable && incidentNextStatuses(incident.status).length > 0 && <div className="workflow-actions">
                  {incidentNextStatuses(incident.status).map((status) => <Button key={status} onClick={() => void handleStatusChange(incident.incident_id, status)} variant="secondary">{status === 'acknowledged' ? 'Acknowledge' : 'Resolve'}</Button>)}
                </div>}
              </Card>
          ))}</div>}
      </section>

      <section className="workflow-section" aria-labelledby="audit-heading">
        <div className="workflow-section__heading"><div><p className="eyebrow">Audit history</p><h2 id="audit-heading">Recent actions</h2></div></div>
        {loading ? <LoadingState description="Loading farm audit events." title="Loading audit history" /> : audit.length === 0
          ? <EmptyState description="Prediction, investigation, incident, and notification actions will appear when recorded." title="No audit events" />
          : <Card><ul className="workflow-audit-list">{audit.map((event) => <li key={event.event_id}><strong>{event.action}</strong><span>{event.resource_type} {event.resource_id}</span><time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time></li>)}</ul></Card>}
      </section>
    </PageContainer>
  )
}

function InvestigationReport({
  record,
  writable,
  submitting,
  onCreateIncident,
}: {
  record: InvestigationRecord
  writable: boolean
  submitting: boolean
  onCreateIncident: (findingIndex: number, statement: string) => Promise<void>
}) {
  const state = getInvestigationDisplayState(record)
  if (state.kind === 'processing') {
    return <LoadingState description="The report is not available until processing finishes." title={`Investigation ${record.status}`} />
  }
  if (state.kind === 'failed') {
    return <ErrorState description={state.message} title="Investigation failed" />
  }
  if (state.kind === 'unavailable') return <EmptyState description="The persisted report is unavailable." title="No report content" />
  const response = state.record.response
  if (!response) return <EmptyState description="The persisted report is unavailable." title="No report content" />
  return (
    <article className="investigation-report">
      <div className="workflow-section__heading"><h3>Investigation summary</h3><Badge tone={response.status === 'completed' ? 'teal' : 'amber'}>{response.status.replace('_', ' ')}</Badge></div>
      <p>{response.summary}</p>
      {response.status === 'insufficient_evidence' && <p className="workflow-note">Available evidence was insufficient for an AI generated investigation.</p>}
      <section><h4>Recorded supporting evidence</h4>{response.evidence.length === 0 ? <p>No supporting measurements were available.</p> : <ul>{response.evidence.map((item) => <li key={item.evidence_id}>{item.measurement}: {item.value} {item.unit} · record {item.record_id} · {new Date(item.recorded_at).toLocaleString()} ({item.source})</li>)}</ul>}</section>
      <section><h4>Possible explanations</h4>{response.hypotheses.length === 0 ? <p>No hypotheses were returned.</p> : response.hypotheses.map((finding, index) => <div className="workflow-finding" key={`${finding.category}:${index}`}><p><strong>{finding.category}:</strong> {finding.statement}</p><p className="workflow-note">Evidence references: {finding.evidence_ids.join(', ')}</p>{writable && <Button disabled={submitting} onClick={() => void onCreateIncident(index, finding.statement)} size="small" variant="secondary">Open incident from reviewed finding</Button>}</div>)}</section>
      <section><h4>Suggested checks</h4>{response.recommended_checks.length === 0 ? <p>No checks were suggested.</p> : <ul>{response.recommended_checks.map((check, index) => <li key={`${check.instruction}:${index}`}>{check.instruction} · evidence {check.evidence_ids.join(', ')}</li>)}</ul>}</section>
      <section><h4>Uncertainty and limitations</h4><ul>{[...response.unknowns, ...response.limitations, ...response.data_quality_warnings].map((item, index) => <li key={`${item}:${index}`}>{item}</li>)}</ul><p className="workflow-note">Generated explanations are not verified observations, diagnoses, or treatment instructions.</p></section>
      <p className="workflow-note">Model {response.model_name} via {response.model_provider} · report time {new Date(response.investigated_at).toLocaleString()}</p>
    </article>
  )
}
