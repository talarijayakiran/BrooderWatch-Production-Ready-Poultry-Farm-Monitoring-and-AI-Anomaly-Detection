import type {
  PredictionRun,
  PredictionRunResults,
} from '../../lib/api/predictionRuns.ts'

export type PredictionRunViewState =
  | { kind: 'no_run' }
  | { kind: 'processing' }
  | { kind: 'failed'; message: string }
  | { kind: 'completed'; run: PredictionRun; results: PredictionRunResults }
  | { kind: 'results_unavailable'; message: string }

export function getPredictionRunViewState(input: {
  run: PredictionRun | null
  results: PredictionRunResults | null
  submitting: boolean
  error: string | null
}): PredictionRunViewState {
  if (input.submitting || input.run?.status === 'pending' || input.run?.status === 'running') {
    return { kind: 'processing' }
  }
  if (input.run?.status === 'failed') {
    return {
      kind: 'failed',
      message: input.run.failure?.message ?? 'Prediction processing failed. Start a new run to retry.',
    }
  }
  if (input.error && input.run?.status === 'completed') {
    return { kind: 'results_unavailable', message: input.error }
  }
  if (input.error && !input.run) {
    return { kind: 'failed', message: input.error }
  }
  if (input.run?.status === 'completed' && input.results) {
    return { kind: 'completed', run: input.run, results: input.results }
  }
  return { kind: 'no_run' }
}
