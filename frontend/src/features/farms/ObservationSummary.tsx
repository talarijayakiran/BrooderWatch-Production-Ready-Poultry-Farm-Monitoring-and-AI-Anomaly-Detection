import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import type { ObservationRecord, ObservationSource } from '../../lib/api/farms'

interface MetricCardProps {
  label: string
  value: number
  unit: string
  note?: string
}

export function MetricCard({ label, value, unit, note }: MetricCardProps) {
  return (
    <Card className="metric-card">
      <p className="metric-card__label">{label}</p>
      <p className="metric-card__value">
        {new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value)}
        {unit && <span> {unit}</span>}
      </p>
      {note && <p className="metric-card__note">{note}</p>}
    </Card>
  )
}

export function ObservationProvenance({
  source,
}: {
  source: ObservationSource | null
}) {
  if (!source) {
    return null
  }

  const isSynthetic = source.synthetic === true
  return (
    <div className={`provenance-banner${isSynthetic ? ' provenance-banner--synthetic' : ''}`}>
      <Badge tone={isSynthetic ? 'amber' : 'neutral'}>
        {isSynthetic ? 'Synthetic data' : 'Imported CSV · origin unverified'}
      </Badge>
      <p>
        {isSynthetic
          ? 'These are generated demonstration observations, not real farm measurements.'
          : 'This CSV source is not verified as real or synthetic farm data.'}
      </p>
    </div>
  )
}

export function ObservationTimestamp({
  recordedAt,
}: {
  recordedAt: string
}) {
  return (
    <time className="observation-timestamp" dateTime={recordedAt}>
      {new Intl.DateTimeFormat(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
        timeZoneName: 'short',
      }).format(new Date(recordedAt))}
    </time>
  )
}

export function ObservationMeasures({
  observation,
  flockType,
}: {
  observation: ObservationRecord
  flockType: string | null
}) {
  return (
    <>
      <section aria-labelledby="environment-heading" className="monitoring-section">
        <div className="monitoring-section__heading">
          <div>
            <p className="eyebrow">Environment</p>
            <h2 id="environment-heading">Indoor and outdoor readings</h2>
          </div>
          <span>Recorded <ObservationTimestamp recordedAt={observation.recorded_at} /></span>
        </div>
        <div className="metric-grid">
          <MetricCard label="Average indoor temperature" value={observation.indoor_temp_avg_c} unit="°C" />
          <MetricCard label="Maximum indoor temperature" value={observation.indoor_temp_max_c} unit="°C" />
          <MetricCard label="Average indoor humidity" value={observation.indoor_humidity_avg_pct} unit="%" />
          <MetricCard label="Maximum indoor humidity" value={observation.indoor_humidity_max_pct} unit="%" />
          <MetricCard label="Ammonia" value={observation.ammonia_ppm} unit="ppm" />
        </div>
        <div className="metric-grid metric-grid--outdoor">
          <MetricCard label="Outdoor temperature" value={observation.outdoor_temp_c} unit="°C" />
          <MetricCard label="Outdoor humidity" value={observation.outdoor_humidity_pct} unit="%" />
          <MetricCard label="Rainfall" value={observation.rainfall_mm} unit="mm" />
          <MetricCard label="Wind speed" value={observation.wind_speed_kmh} unit="km/h" />
        </div>
      </section>

      <section aria-labelledby="flock-heading" className="monitoring-section">
        <div className="monitoring-section__heading">
          <div>
            <p className="eyebrow">Flock</p>
            <h2 id="flock-heading">Recorded flock values</h2>
          </div>
        </div>
        <div className="metric-grid">
          <MetricCard label="Live birds recorded" value={observation.live_birds} unit="birds" />
          <MetricCard
            label="Mortality count recorded"
            value={observation.mortality_count}
            unit="birds"
            note="Observation period and cumulative semantics are not defined."
          />
          <MetricCard label="Sick-bird count recorded" value={observation.sick_bird_count} unit="birds" />
          <MetricCard label="Activity level" value={observation.activity_level} unit="" />
          {flockType === 'layer' && (
            <>
              <MetricCard
                label="Eggs collected"
                value={observation.eggs_collected}
                unit="eggs"
                note="Recorded value; period basis is not defined."
              />
              <MetricCard label="Average egg weight" value={observation.average_egg_weight_g} unit="g" />
              <MetricCard label="Broken eggs recorded" value={observation.broken_eggs} unit="eggs" />
              <MetricCard label="Dirty eggs recorded" value={observation.dirty_eggs} unit="eggs" />
            </>
          )}
        </div>
      </section>

      <section aria-labelledby="resources-heading" className="monitoring-section">
        <div className="monitoring-section__heading">
          <div>
            <p className="eyebrow">Resources</p>
            <h2 id="resources-heading">Consumption as recorded</h2>
          </div>
        </div>
        <div className="metric-grid">
          <MetricCard
            label="Water"
            value={observation.water_litres}
            unit="L"
            note="Recorded volume; period and per-bird basis are not defined."
          />
          <MetricCard
            label="Feed"
            value={observation.feed_kg}
            unit="kg"
            note="Recorded mass; period and per-bird basis are not defined."
          />
        </div>
      </section>
    </>
  )
}
