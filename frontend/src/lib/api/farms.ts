import { apiRequest } from './client'

export interface FarmSummary {
  farm_id: string
  display_name: string
  source_count: number
  observation_count: number
}

export interface FarmListResponse {
  farms: FarmSummary[]
}

export interface ObservationSource {
  source_id: string
  label: string
  provenance: 'synthetic_dataset' | 'csv_import_unverified'
  synthetic: boolean | null
  observation_count: number
  first_recorded_at: string | null
  last_recorded_at: string | null
}

export interface FlockSummary {
  farm_id: string
  flock_id: string
  flock_type: 'layer' | 'broiler' | null
  placement_date: string | null
  source_count: number
  observation_count: number
  sources: ObservationSource[]
}

export interface FlockListResponse {
  farm_id: string
  flocks: FlockSummary[]
}

export interface ObservationRecord {
  record_id: string
  farm_id: string
  flock_id: string
  recorded_at: string
  placement_date: string
  live_birds: number
  mortality_count: number
  sick_bird_count: number
  activity_level: number
  indoor_temp_avg_c: number
  indoor_temp_max_c: number
  indoor_humidity_avg_pct: number
  indoor_humidity_max_pct: number
  ammonia_ppm: number
  water_litres: number
  feed_kg: number
  eggs_collected: number
  average_egg_weight_g: number
  broken_eggs: number
  dirty_eggs: number
  outdoor_temp_c: number
  outdoor_humidity_pct: number
  rainfall_mm: number
  wind_speed_kmh: number
  source_id: string
  provenance: ObservationSource['provenance']
  synthetic: boolean | null
}

export interface ObservationPage {
  farm_id: string
  flock_id: string
  source_id: string | null
  start_date: string | null
  end_date: string | null
  sort: 'asc' | 'desc'
  limit: number
  offset: number
  total_count: number
  observations: ObservationRecord[]
}

export interface ObservationQuery {
  sourceId: string
  limit: number
  offset: number
  startDate?: string
  endDate?: string
}

export function getFarms(signal?: AbortSignal): Promise<FarmListResponse> {
  return apiRequest('farms', { signal })
}

export function getFlocks(
  farmId: string,
  signal?: AbortSignal,
): Promise<FlockListResponse> {
  return apiRequest(`farms/${encodeURIComponent(farmId)}/flocks`, { signal })
}

export function getFarmObservations(
  farmId: string,
  flockId: string,
  query: ObservationQuery,
  signal?: AbortSignal,
): Promise<ObservationPage> {
  const params = new URLSearchParams({
    flock_id: flockId,
    source_id: query.sourceId,
    limit: String(query.limit),
    offset: String(query.offset),
    sort: 'desc',
  })
  if (query.startDate) {
    params.set('start_date', query.startDate)
  }
  if (query.endDate) {
    params.set('end_date', query.endDate)
  }
  return apiRequest(
    `farms/${encodeURIComponent(farmId)}/observations?${params.toString()}`,
    { signal },
  )
}
