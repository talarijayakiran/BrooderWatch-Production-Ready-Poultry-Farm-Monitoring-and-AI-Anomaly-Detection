import { useEffect, useRef, useState } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../../components/feedback/StatePanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ApiError } from '../../lib/api/client'
import {
  getLatestPredictionRunForIngestion,
  getPredictionRun,
  getPredictionRunResults,
  startPredictionRun,
  type PredictionRun,
  type PredictionRunResults,
} from '../../lib/api/predictionRuns'
import type { ObservationSource } from '../../lib/api/farms'
import { useAuth } from '../auth/useAuth'
import { canPerformOperationalWrites } from '../../lib/api/auth'
import { getPredictionRunViewState } from './predictionRunState'
import './predictionRuns.css'

interface PredictionRunPanelProps {
  farmId: string
  flockId: string
  source: ObservationSource | null
}

function safeMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'Prediction processing could not be completed.'
}

export function PredictionRunPanel({ farmId, flockId, source }: PredictionRunPanelProps) {
  const { user } = useAuth()
  const eligible = Boolean(
    source?.source_id.startsWith('ingestion:') && source.observation_count > 0,
  )
  const [run, setRun] = useState<PredictionRun | null>(null)
  const [results, setResults] = useState<PredictionRunResults | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [loadingExisting, setLoadingExisting] = useState(eligible)
  const [error, setError] = useState<string | null>(null)
  const idempotencyKey = useRef<string | null>(null)
  const writable = canPerformOperationalWrites(user?.role)
  const view = getPredictionRunViewState({
    run,
    results,
    submitting: submitting || loadingExisting,
    error,
  })

  async function followRun(initialRun: PredictionRun, signal?: AbortSignal) {
    let currentRun = initialRun
    setRun(currentRun)
    for (let attempt = 0; attempt < 120 && (currentRun.status === 'pending' || currentRun.status === 'running'); attempt += 1) {
      await new Promise((resolve) => globalThis.setTimeout(resolve, 1000))
      if (signal?.aborted) return
      currentRun = await getPredictionRun(currentRun.run_id, signal)
      setRun(currentRun)
    }
    if (signal?.aborted) return
    if (currentRun.status === 'completed') {
      setResults(await getPredictionRunResults(currentRun.run_id, signal))
    } else if (currentRun.status === 'failed') {
      idempotencyKey.current = null
    } else {
      setError('Processing is still underway. Reopen this import and check its run status again.')
    }
  }

  useEffect(() => {
    if (!source?.source_id.startsWith('ingestion:') || !eligible) return
    const controller = new AbortController()
    const ingestionId = source.source_id.slice('ingestion:'.length)
    getLatestPredictionRunForIngestion(ingestionId, controller.signal)
      .then((existingRun) => followRun(existingRun, controller.signal))
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return
        if (cause instanceof ApiError && cause.status === 404) {
          setRun(null)
          setResults(null)
          setError(null)
        } else {
          setError(safeMessage(cause))
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingExisting(false)
      })
    return () => controller.abort()
  }, [eligible, source?.source_id])

  async function handleStart() {
    if (!source || !eligible || !writable) return
    setSubmitting(true)
    setError(null)
    setResults(null)
    const key =
      run?.status === 'completed' || run?.status === 'failed'
        ? crypto.randomUUID()
        : (idempotencyKey.current ?? crypto.randomUUID())
    idempotencyKey.current = key
    try {
      const currentRun = await startPredictionRun(
        source.source_id.slice('ingestion:'.length),
        key,
      )
      await followRun(currentRun)
    } catch (cause: unknown) {
      setError(safeMessage(cause))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card className="prediction-run-card" aria-labelledby="prediction-run-heading">
      <div className="prediction-run-card__heading">
        <div>
          <p className="eyebrow">Existing Isolation Forest</p>
          <h2 id="prediction-run-heading">Batch anomaly predictions</h2>
        </div>
        {view.kind === 'completed' && <Badge tone="teal">Completed</Badge>}
      </div>

      {!source && (
        <EmptyState
          description="Select an accepted CSV import to process its observations."
          title="No ingestion selected"
        />
      )}
      {source && !source.source_id.startsWith('ingestion:') && (
        <EmptyState
          description="Prediction runs process accepted CSV imports. Synthetic demonstration observations are not used as uploaded-batch history."
          title="Select an accepted CSV import"
        />
      )}
      {source?.source_id.startsWith('ingestion:') && source.observation_count === 0 && (
        <EmptyState
          description="This accepted import contains no observations to score."
          title="Empty ingestion batch"
        />
      )}
      {eligible && view.kind === 'no_run' && (
        <>
          <p className="prediction-run-card__description">
            Process all {source?.observation_count.toLocaleString()} observations in this import. Earlier accepted observations from the same farm and flock provide temporal context.
          </p>
          {!writable && (
            <p className="prediction-run-card__note">Your role can view farm data but cannot start prediction processing.</p>
          )}
          <Button disabled={!writable || submitting} onClick={handleStart}>
            Run predictions for this import
          </Button>
        </>
      )}
      {eligible && view.kind === 'processing' && (
        <LoadingState
          description="Validating configuration and history, building temporal features, and scoring this import."
          title="Prediction run processing"
        />
      )}
      {eligible && view.kind === 'failed' && (
        <>
          <ErrorState description={view.message} title={run?.status === 'failed' ? 'Prediction run failed' : 'Prediction request failed'} />
          <Button disabled={!writable || submitting} onClick={handleStart} variant="secondary">
            Start a new run
          </Button>
        </>
      )}
      {eligible && view.kind === 'results_unavailable' && (
        <ErrorState description={view.message} title="Prediction results unavailable" />
      )}
      {eligible && view.kind === 'completed' && (
        <section aria-label="Completed prediction run" className="prediction-run-results">
          <dl className="prediction-run-summary">
            <div><dt>Target observations</dt><dd>{view.run.target_record_count.toLocaleString()}</dd></div>
            <div><dt>Predictions</dt><dd>{view.results.prediction_count.toLocaleString()}</dd></div>
            <div><dt>Model version</dt><dd>{view.run.model_version}</dd></div>
            <div><dt>Run created</dt><dd>{new Date(view.run.created_at).toLocaleString()}</dd></div>
          </dl>
          <p className="prediction-run-card__note">
            Anomaly scores rank how unusual a record is to the model. They are not probabilities, diagnoses, or farm-risk percentages.
          </p>
          {view.results.prediction_count === 0 ? (
            <EmptyState description="The completed run contains no prediction rows." title="No prediction results" />
          ) : (
            <div className="prediction-run-table-wrap">
              <table className="prediction-run-table">
                <thead>
                  <tr><th scope="col">Record</th><th scope="col">Recorded at</th><th scope="col">Model label</th><th scope="col">Anomaly score</th></tr>
                </thead>
                <tbody>
                  {view.results.predictions.map((prediction) => (
                    <tr key={prediction.record_id}>
                      <td>{prediction.record_id}</td>
                      <td>{new Date(prediction.recorded_at).toLocaleString()}</td>
                      <td><Badge tone={prediction.is_anomaly ? 'amber' : 'neutral'}>{prediction.anomaly_label}</Badge></td>
                      <td>{prediction.anomaly_score.toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="prediction-run-card__note">Farm {farmId} · flock {flockId} · run {view.run.run_id}</p>
          <Button disabled={!writable || submitting} onClick={handleStart} variant="secondary">
            Run again
          </Button>
        </section>
      )}
      {error && view.kind !== 'failed' && view.kind !== 'results_unavailable' && (
        <ErrorState description={error} title="Prediction run status unavailable" />
      )}
    </Card>
  )
}
