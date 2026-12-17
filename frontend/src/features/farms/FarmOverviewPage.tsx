import { EmptyState, ErrorState, LoadingState } from '../../components/feedback/StatePanel'
import { Card } from '../../components/ui/Card'
import { PageContainer } from '../../layout/PageContainer'
import { FarmDataControls } from './FarmDataControls'
import { MetricCard, ObservationProvenance, ObservationTimestamp } from './ObservationSummary'
import { useFarmWorkspace } from './useFarmWorkspace'

export function FarmOverviewPage() {
  const workspace = useFarmWorkspace({ limit: 1, offset: 0 })
  const observation = workspace.observations?.observations[0]

  return (
    <PageContainer className="data-page">
      <header className="data-page__heading">
        <p className="eyebrow">Farm workspace</p>
        <h1>Overview</h1>
        <p>Latest values from one selected observation source. No rates or health score are inferred.</p>
      </header>

      <FarmDataControls
        farms={workspace.farms}
        flocks={workspace.flocks}
        loadingFarms={workspace.loadingFarms}
        onFarmChange={(farmId) => workspace.setSelectedFarmId(farmId)}
        onFlockChange={workspace.setSelectedFlockId}
        onSourceChange={workspace.setSelectedSourceId}
        selectedFarmId={workspace.selectedFarmId}
        selectedFlockId={workspace.selectedFlockId}
        selectedSourceId={workspace.selectedSourceId}
      />

      {workspace.error && <ErrorState description={workspace.error} title="Farm data could not be loaded" />}
      {!workspace.error && workspace.loading && (
        <LoadingState
          description="Loading available farms and their stored observations."
          title="Loading farm data"
        />
      )}
      {!workspace.error && !workspace.loading && workspace.farms.length === 0 && (
        <EmptyState
          description="No farms are associated with currently available observation sources."
          title="No farm records available"
        />
      )}
      {!workspace.error && !workspace.loading && workspace.farms.length > 0 && !workspace.selectedSourceId && (
        <EmptyState
          description="Choose a source to keep observations from separate imports distinct."
          title="Select an observation source"
        />
      )}
      {!workspace.error && !workspace.loading && workspace.selectedSourceId && !observation && (
        <EmptyState
          description="The selected farm, flock, and source are valid, but no observation is available for this selection."
          title="No observations available"
        />
      )}
      {!workspace.loading && observation && workspace.selectedSource && (
        <>
          <ObservationProvenance source={workspace.selectedSource} />
          <div className="overview-snapshot">
            <div className="monitoring-section__heading">
              <div>
                <p className="eyebrow">Latest stored observation</p>
                <h2>{workspace.selectedFlockId}</h2>
              </div>
              <span><ObservationTimestamp recordedAt={observation.recorded_at} /></span>
            </div>
            <div className="metric-grid metric-grid--overview">
              <MetricCard label="Live birds recorded" value={observation.live_birds} unit="birds" />
              <MetricCard
                label="Mortality count recorded"
                value={observation.mortality_count}
                unit="birds"
                note="Period semantics are not defined; no rate is calculated."
              />
              <MetricCard label="Indoor average temperature" value={observation.indoor_temp_avg_c} unit="°C" />
              <MetricCard label="Indoor average humidity" value={observation.indoor_humidity_avg_pct} unit="%" />
              {workspace.selectedFlock?.flock_type === 'layer' && (
                <MetricCard
                  label="Eggs collected"
                  value={observation.eggs_collected}
                  unit="eggs"
                  note="Recorded value; period basis is not defined."
                />
              )}
            </div>
            <Card className="overview-note">
              <h2>Decision-support boundary</h2>
              <p>
                These are source observations, not a farm health score, risk classification,
                diagnosis, or live sensor feed.
              </p>
            </Card>
          </div>
        </>
      )}
    </PageContainer>
  )
}
