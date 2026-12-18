import { useState, type FormEvent } from 'react'
import { EmptyState, ErrorState, LoadingState } from '../../components/feedback/StatePanel'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input } from '../../components/ui/Input'
import { PageContainer } from '../../layout/PageContainer'
import { FarmDataControls } from './FarmDataControls'
import { PredictionRunPanel } from './PredictionRunPanel'
import {
  ObservationMeasures,
  ObservationProvenance,
  ObservationTimestamp,
} from './ObservationSummary'
import { useFarmWorkspace } from './useFarmWorkspace'

const PAGE_SIZE = 20

export function FarmMonitoringPage() {
  const [draftStartDate, setDraftStartDate] = useState('')
  const [draftEndDate, setDraftEndDate] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [offset, setOffset] = useState(0)
  const workspace = useFarmWorkspace({
    limit: PAGE_SIZE,
    offset,
    startDate: startDate || undefined,
    endDate: endDate || undefined,
  })
  const page = workspace.observations

  function applyDateRange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setOffset(0)
    setStartDate(draftStartDate)
    setEndDate(draftEndDate)
  }

  return (
    <PageContainer className="data-page">
      <header className="data-page__heading">
        <p className="eyebrow">Farm workspace</p>
        <h1>Farm Monitoring</h1>
        <p>Browse stored environment, flock, and resource observations without live-sensor or risk claims.</p>
      </header>

      <FarmDataControls
        farms={workspace.farms}
        flocks={workspace.flocks}
        loadingFarms={workspace.loadingFarms}
        onFarmChange={(farmId) => {
          workspace.setSelectedFarmId(farmId)
          setOffset(0)
        }}
        onFlockChange={(flockId) => {
          workspace.setSelectedFlockId(flockId)
          setOffset(0)
        }}
        onSourceChange={(sourceId) => {
          workspace.setSelectedSourceId(sourceId)
          setOffset(0)
        }}
        selectedFarmId={workspace.selectedFarmId}
        selectedFlockId={workspace.selectedFlockId}
        selectedSourceId={workspace.selectedSourceId}
      />

      <Card className="date-filter">
        <form className="date-filter__form" onSubmit={applyDateRange}>
          <Input
            label="From observation date"
            onChange={(event) => setDraftStartDate(event.currentTarget.value)}
            type="date"
            value={draftStartDate}
          />
          <Input
            label="Through observation date"
            onChange={(event) => setDraftEndDate(event.currentTarget.value)}
            type="date"
            value={draftEndDate}
          />
          <Button type="submit" variant="secondary">Apply date range</Button>
        </form>
        <p>Date boundaries use the calendar date in each stored timestamp&apos;s original offset.</p>
      </Card>

      {workspace.error && <ErrorState description={workspace.error} title="Farm observations could not be loaded" />}
      {!workspace.error && workspace.loading && (
        <LoadingState
          description="Reading the selected source and requested date range."
          title="Loading observations"
        />
      )}
      {!workspace.error && !workspace.loading && workspace.farms.length === 0 && (
        <EmptyState
          description="No farm observation sources are available to browse."
          title="No monitoring data available"
        />
      )}
      {!workspace.error && !workspace.loading && workspace.farms.length > 0 && !workspace.selectedSourceId && (
        <EmptyState
          description="Choose a source to keep observations from separate imports distinct."
          title="Select an observation source"
        />
      )}
      {!workspace.error && !workspace.loading && page && page.total_count === 0 && (
        <EmptyState
          description="No records match the selected source and date range."
          title="No observations in this range"
        />
      )}
      {!workspace.error && !workspace.loading && page && page.observations.length > 0 && workspace.selectedSource && (
        <>
          <ObservationProvenance source={workspace.selectedSource} />
          <ObservationMeasures
            flockType={workspace.selectedFlock?.flock_type ?? null}
            observation={page.observations[0]}
          />
          <section aria-labelledby="history-heading" className="monitoring-section">
            <div className="monitoring-section__heading">
              <div>
                <p className="eyebrow">History</p>
                <h2 id="history-heading">Stored observations</h2>
              </div>
              <span>{page.total_count} matching records</span>
            </div>
            <div className="observation-table-wrap">
              <table className="observation-table">
                <thead>
                  <tr>
                    <th scope="col">Recorded at</th>
                    <th scope="col">Indoor temp (°C)</th>
                    <th scope="col">Indoor humidity (%)</th>
                    <th scope="col">Ammonia (ppm)</th>
                    <th scope="col">Live birds</th>
                    <th scope="col">Mortality count*</th>
                    <th scope="col">Water (L)</th>
                    <th scope="col">Feed (kg)</th>
                  </tr>
                </thead>
                <tbody>
                  {page.observations.map((observation) => (
                    <tr key={`${observation.source_id}:${observation.record_id}`}>
                      <td><ObservationTimestamp recordedAt={observation.recorded_at} /></td>
                      <td>{observation.indoor_temp_avg_c.toFixed(2)}</td>
                      <td>{observation.indoor_humidity_avg_pct.toFixed(2)}</td>
                      <td>{observation.ammonia_ppm.toFixed(2)}</td>
                      <td>{observation.live_birds.toLocaleString()}</td>
                      <td>{observation.mortality_count.toLocaleString()}</td>
                      <td>{observation.water_litres.toFixed(2)}</td>
                      <td>{observation.feed_kg.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="observation-table__note">
              *Mortality count period and cumulative semantics are not defined; no mortality rate is calculated.
              Water and feed period and per-bird basis are also unspecified.
            </p>
            <div aria-label="Observation history pagination" className="pagination">
              <Button
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                variant="secondary"
              >
                Previous
              </Button>
              <span>
                Showing {offset + 1}–{Math.min(offset + page.observations.length, page.total_count)} of {page.total_count}
              </span>
              <Button
                disabled={offset + PAGE_SIZE >= page.total_count}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                variant="secondary"
              >
                Next
              </Button>
            </div>
          </section>
        </>
      )}
      {!workspace.loading && workspace.selectedFarmId && workspace.selectedFlockId && (
        <PredictionRunPanel
          key={workspace.selectedSource?.source_id ?? `${workspace.selectedFarmId}:${workspace.selectedFlockId}`}
          farmId={workspace.selectedFarmId}
          flockId={workspace.selectedFlockId}
          source={workspace.selectedSource}
        />
      )}
    </PageContainer>
  )
}
