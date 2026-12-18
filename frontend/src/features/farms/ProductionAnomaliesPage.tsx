import { useCallback, useEffect, useState } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../../components/feedback/StatePanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { PageContainer } from '../../layout/PageContainer'
import { ApiError } from '../../lib/api/client'
import { canPerformOperationalWrites } from '../../lib/api/auth'
import { getPredictionRunResults, listPredictionRuns, type PredictionRun, type PredictionRunResults } from '../../lib/api/predictionRuns'
import { useAuth } from '../auth/useAuth'
import { FarmDataControls } from './FarmDataControls'
import { PredictionRunPanel } from './PredictionRunPanel'
import { useFarmWorkspace } from './useFarmWorkspace'

function safeMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Prediction records could not be loaded.'
}

function RunResults({ run }: { run: PredictionRun }) {
  const [loaded, setLoaded] = useState<{
    runId: string
    results: PredictionRunResults | null
    error: string | null
  } | null>(null)

  useEffect(() => {
    if (run.status !== 'completed') return
    const controller = new AbortController()
    getPredictionRunResults(run.run_id, controller.signal)
      .then((results) => setLoaded({ runId: run.run_id, results, error: null }))
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setLoaded({ runId: run.run_id, results: null, error: safeMessage(cause) })
        }
      })
    return () => controller.abort()
  }, [run.run_id, run.status])

  if (run.status === 'pending' || run.status === 'running') {
    return <p role="status">This run is {run.status}. Results are unavailable until it completes.</p>
  }
  if (run.status === 'failed') {
    return <ErrorState description={run.failure?.message ?? 'This run did not complete.'} title="Prediction run failed" />
  }
  if (!loaded || loaded.runId !== run.run_id) return <LoadingState description="Loading persisted target predictions." title="Loading results" />
  if (loaded.error) return <ErrorState description={loaded.error} title="Results unavailable" />
  const results = loaded.results
  if (!results) return <EmptyState description="No prediction artifact is available for this run." title="Results unavailable" />

  return (
    <>
      <dl className="workflow-summary">
        <div><dt>Target records</dt><dd>{run.target_record_count}</dd></div>
        <div><dt>Predictions</dt><dd>{results.prediction_count}</dd></div>
        <div><dt>Model</dt><dd>{run.model_version}</dd></div>
        <div><dt>Completed</dt><dd>{run.completed_at ? new Date(run.completed_at).toLocaleString() : '—'}</dd></div>
      </dl>
      <p className="workflow-note">Anomaly scores are model outputs, not probabilities, diagnoses, or farm-risk percentages.</p>
      <div className="workflow-table-wrap">
        <table className="workflow-table">
          <thead><tr><th>Record</th><th>Observed at</th><th>Model output</th><th>Anomaly score</th></tr></thead>
          <tbody>{results.predictions.map((prediction) => (
            <tr key={prediction.record_id}>
              <td>{prediction.record_id}</td>
              <td>{new Date(prediction.recorded_at).toLocaleString()}</td>
              <td><Badge tone={prediction.is_anomaly ? 'amber' : 'teal'}>{prediction.anomaly_label}</Badge></td>
              <td>{prediction.anomaly_score.toFixed(4)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </>
  )
}

export function ProductionAnomaliesPage() {
  const { user } = useAuth()
  const workspace = useFarmWorkspace({ limit: 1, offset: 0 })
  const [runs, setRuns] = useState<PredictionRun[]>([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const [loadedRunsKey, setLoadedRunsKey] = useState('')
  const [refreshingRuns, setRefreshingRuns] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)
  const selectedRun = runs.find((run) => run.run_id === selectedRunId) ?? null
  const acceptedSources = workspace.selectedFlock?.sources.filter(
    (source) => source.source_id.startsWith('ingestion:'),
  ) ?? []
  const currentRunsKey = `${workspace.selectedFarmId}:${workspace.selectedFlockId}`
  const loadingRuns = Boolean(workspace.selectedFarmId && workspace.selectedFlockId)
    && loadedRunsKey !== currentRunsKey

  const refreshRuns = useCallback(async (signal?: AbortSignal, manual = false) => {
    if (!workspace.selectedFarmId || !workspace.selectedFlockId) return
    if (manual) setRefreshingRuns(true)
    try {
      const values = await listPredictionRuns(workspace.selectedFarmId, workspace.selectedFlockId, signal)
      setRuns(values)
      setRunError(null)
      setSelectedRunId((current) => values.some((item) => item.run_id === current) ? current : (values[0]?.run_id ?? ''))
    } catch (cause: unknown) {
      if (!signal?.aborted) setRunError(safeMessage(cause))
    } finally {
      if (!signal?.aborted) {
        setLoadedRunsKey(`${workspace.selectedFarmId}:${workspace.selectedFlockId}`)
        if (manual) setRefreshingRuns(false)
      }
    }
  }, [workspace.selectedFarmId, workspace.selectedFlockId])

  useEffect(() => {
    if (!workspace.selectedFarmId || !workspace.selectedFlockId) return
    const controller = new AbortController()
    const farmId = workspace.selectedFarmId
    const flockId = workspace.selectedFlockId
    listPredictionRuns(farmId, flockId, controller.signal)
      .then((values) => {
        if (controller.signal.aborted) return
        setRuns(values)
        setRunError(null)
        setSelectedRunId((current) => values.some((item) => item.run_id === current) ? current : (values[0]?.run_id ?? ''))
        setLoadedRunsKey(`${farmId}:${flockId}`)
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setRunError(safeMessage(cause))
          setLoadedRunsKey(`${farmId}:${flockId}`)
        }
      })
    return () => controller.abort()
  }, [workspace.selectedFarmId, workspace.selectedFlockId])

  return (
    <PageContainer className="data-page">
      <header className="data-page__heading">
        <p className="eyebrow">Production &amp; anomalies</p>
        <h1>Batch prediction results</h1>
        <p>Review outputs from the existing Isolation Forest for a validated CSV import. Model flags indicate unusual records and do not establish a poultry health problem.</p>
      </header>
      <FarmDataControls
        farms={workspace.farms} flocks={workspace.flocks} loadingFarms={workspace.loadingFarms}
        onFarmChange={workspace.setSelectedFarmId} onFlockChange={workspace.setSelectedFlockId}
        onSourceChange={workspace.setSelectedSourceId} selectedFarmId={workspace.selectedFarmId}
        selectedFlockId={workspace.selectedFlockId} selectedSourceId={workspace.selectedSourceId}
      />
      {workspace.error && <ErrorState description={workspace.error} title="Farm context unavailable" />}
      {workspace.selectedFarmId && workspace.selectedFlockId && (
        <Card>
          <p className="eyebrow">Selected context</p>
          <p><strong>Farm:</strong> {workspace.selectedFarmId} &nbsp; <strong>Flock:</strong> {workspace.selectedFlockId}</p>
          <p><strong>Observation source:</strong> {workspace.selectedSource?.label ?? 'Choose a source above'}</p>
          {workspace.selectedSource?.synthetic && <Badge tone="amber">Synthetic demonstration data</Badge>}
          <h2>Eligible accepted ingestions</h2>
          {acceptedSources.length === 0
            ? <EmptyState description="No accepted CSV ingestion is available for this flock. Synthetic base records are not eligible for prediction runs." title="No eligible ingestion batches" />
            : <p>{acceptedSources.map((source) => `${source.label} (${source.observation_count} records)`).join(' · ')}</p>}
        </Card>
      )}
      {workspace.selectedFarmId && workspace.selectedFlockId && !workspace.loading && (
        <PredictionRunPanel
          key={`${workspace.selectedFarmId}:${workspace.selectedFlockId}:${workspace.selectedSource?.source_id ?? ''}`}
          farmId={workspace.selectedFarmId} flockId={workspace.selectedFlockId} source={workspace.selectedSource}
        />
      )}
      <section className="workflow-section" aria-labelledby="run-history-heading">
        <div className="workflow-section__heading">
          <div><p className="eyebrow">Persisted runs</p><h2 id="run-history-heading">Prediction history</h2></div>
          <Button disabled={loadingRuns || refreshingRuns || !workspace.selectedFarmId || !workspace.selectedFlockId} onClick={() => void refreshRuns(undefined, true)} variant="secondary">Refresh history</Button>
        </div>
        {runError && <ErrorState description={runError} title="Prediction history unavailable" />}
        {loadingRuns && <LoadingState description="Loading authorized run records." title="Loading prediction history" />}
        {!loadingRuns && !runError && runs.length === 0 && <EmptyState description="Completed or in-progress prediction runs will appear here." title="No previous runs" />}
        {!loadingRuns && runs.length > 0 && (
          <Card>
            <label className="input-field">
              <span className="input-field__label">Prediction run</span>
              <select className="input-field__control" onChange={(event) => setSelectedRunId(event.currentTarget.value)} value={selectedRunId}>
                {runs.map((run) => <option key={run.run_id} value={run.run_id}>{run.created_at ? new Date(run.created_at).toLocaleString() : run.run_id} · {run.status} · {run.ingestion_id}</option>)}
              </select>
            </label>
            {selectedRun && <RunResults run={selectedRun} />}
          </Card>
        )}
        {!canPerformOperationalWrites(user?.role) && <p className="workflow-note">Your role can view permitted results but cannot start prediction processing.</p>}
      </section>
    </PageContainer>
  )
}
