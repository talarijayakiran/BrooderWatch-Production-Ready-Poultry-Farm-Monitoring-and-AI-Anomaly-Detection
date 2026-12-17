import type { ChangeEvent } from 'react'
import { Card } from '../../components/ui/Card'
import type { FarmSummary, FlockSummary } from '../../lib/api/farms'

interface FarmDataControlsProps {
  farms: FarmSummary[]
  flocks: FlockSummary[]
  selectedFarmId: string
  selectedFlockId: string
  selectedSourceId: string
  loadingFarms: boolean
  onFarmChange: (farmId: string) => void
  onFlockChange: (flockId: string) => void
  onSourceChange: (sourceId: string) => void
}

export function FarmDataControls({
  farms,
  flocks,
  selectedFarmId,
  selectedFlockId,
  selectedSourceId,
  loadingFarms,
  onFarmChange,
  onFlockChange,
  onSourceChange,
}: FarmDataControlsProps) {
  const selectedFlock =
    flocks.find((flock) => flock.flock_id === selectedFlockId) ?? null
  const sources = selectedFlock?.sources ?? []
  const handleFarmChange = (event: ChangeEvent<HTMLSelectElement>) =>
    onFarmChange(event.currentTarget.value)
  const handleFlockChange = (event: ChangeEvent<HTMLSelectElement>) =>
    onFlockChange(event.currentTarget.value)
  const handleSourceChange = (event: ChangeEvent<HTMLSelectElement>) =>
    onSourceChange(event.currentTarget.value)

  return (
    <Card className="farm-controls">
      <label className="input-field">
        <span className="input-field__label">Farm</span>
        <select
          className="input-field__control"
          disabled={loadingFarms || farms.length === 0}
          onChange={handleFarmChange}
          value={selectedFarmId}
        >
          {farms.map((farm) => (
            <option key={farm.farm_id} value={farm.farm_id}>
              {farm.display_name} ({farm.farm_id})
            </option>
          ))}
        </select>
      </label>
      <label className="input-field">
        <span className="input-field__label">Flock</span>
        <select
          className="input-field__control"
          disabled={flocks.length === 0}
          onChange={handleFlockChange}
          value={selectedFlockId}
        >
          {flocks.map((flock) => (
            <option key={flock.flock_id} value={flock.flock_id}>
              {flock.flock_id}
              {flock.flock_type ? ` · ${flock.flock_type}` : ''}
            </option>
          ))}
        </select>
      </label>
      <label className="input-field">
        <span className="input-field__label">Observation source</span>
        <select
          className="input-field__control"
          disabled={sources.length === 0}
          onChange={handleSourceChange}
          value={selectedSourceId}
        >
          {sources.length > 1 && <option value="">Choose a source</option>}
          {sources.map((source) => (
            <option key={source.source_id} value={source.source_id}>
              {source.label}
            </option>
          ))}
        </select>
      </label>
    </Card>
  )
}
