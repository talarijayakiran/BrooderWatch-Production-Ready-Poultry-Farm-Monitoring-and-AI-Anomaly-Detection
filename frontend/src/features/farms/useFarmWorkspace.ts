import { useEffect, useState } from 'react'
import { ApiError } from '../../lib/api/client'
import {
  getFarmObservations,
  getFarms,
  getFlocks,
} from '../../lib/api/farms'
import type {
  FarmSummary,
  FlockSummary,
  ObservationPage,
} from '../../lib/api/farms'

interface WorkspaceQuery {
  limit: number
  offset: number
  startDate?: string
  endDate?: string
}

function safeErrorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'Farm observations could not be loaded.'
}

export function useFarmWorkspace(query: WorkspaceQuery) {
  const [farms, setFarms] = useState<FarmSummary[]>([])
  const [flocks, setFlocks] = useState<FlockSummary[]>([])
  const [selectedFarmId, setSelectedFarmId] = useState('')
  const [selectedFlockId, setSelectedFlockId] = useState('')
  const [selectedSourceId, setSelectedSourceId] = useState('')
  const [observations, setObservations] = useState<ObservationPage | null>(null)
  const [farmsSettled, setFarmsSettled] = useState(false)
  const [loadedFlockFarmId, setLoadedFlockFarmId] = useState('')
  const [settledObservationKey, setSettledObservationKey] = useState('')
  const [requestError, setRequestError] = useState<{
    context: string
    message: string
  } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getFarms(controller.signal)
      .then(({ farms: availableFarms }) => {
        setFarms(availableFarms)
        setSelectedFarmId((current) =>
          availableFarms.some((farm) => farm.farm_id === current)
            ? current
            : (availableFarms[0]?.farm_id ?? ''),
        )
        setRequestError(null)
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setRequestError({
            context: 'farms',
            message: safeErrorMessage(cause),
          })
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setFarmsSettled(true)
        }
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!selectedFarmId) {
      return
    }

    const controller = new AbortController()
    getFlocks(selectedFarmId, controller.signal)
      .then(({ flocks: availableFlocks }) => {
        setFlocks(availableFlocks)
        setSelectedFlockId(availableFlocks[0]?.flock_id ?? '')
        const onlyFlock = availableFlocks.length === 1 ? availableFlocks[0] : null
        setSelectedSourceId(
          onlyFlock?.sources.length === 1
            ? onlyFlock.sources[0].source_id
            : '',
        )
        setRequestError((current) =>
          current?.context === `flocks:${selectedFarmId}` ? null : current,
        )
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setFlocks([])
          setSelectedFlockId('')
          setSelectedSourceId('')
          setRequestError({
            context: `flocks:${selectedFarmId}`,
            message: safeErrorMessage(cause),
          })
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadedFlockFarmId(selectedFarmId)
        }
      })
    return () => controller.abort()
  }, [selectedFarmId])

  const observationRequestKey =
    selectedFarmId && selectedFlockId && selectedSourceId
      ? JSON.stringify([
          selectedFarmId,
          selectedFlockId,
          selectedSourceId,
          query.limit,
          query.offset,
          query.startDate ?? null,
          query.endDate ?? null,
        ])
      : ''

  useEffect(() => {
    if (!observationRequestKey) {
      return
    }

    const controller = new AbortController()
    getFarmObservations(
      selectedFarmId,
      selectedFlockId,
      {
        sourceId: selectedSourceId,
        limit: query.limit,
        offset: query.offset,
        startDate: query.startDate,
        endDate: query.endDate,
      },
      controller.signal,
    )
      .then((page) => {
        setObservations(page)
        setRequestError((current) =>
          current?.context === observationRequestKey ? null : current,
        )
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setRequestError({
            context: observationRequestKey,
            message: safeErrorMessage(cause),
          })
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setSettledObservationKey(observationRequestKey)
        }
      })
    return () => controller.abort()
  }, [
    selectedFarmId,
    selectedFlockId,
    selectedSourceId,
    observationRequestKey,
    query.limit,
    query.offset,
    query.startDate,
    query.endDate,
  ])

  const selectedFlock =
    flocks.find((flock) => flock.flock_id === selectedFlockId) ?? null
  const selectedSource =
    selectedFlock?.sources.find(
      (source) => source.source_id === selectedSourceId,
    ) ?? null
  const loadingFarms = !farmsSettled
  const loadingFlocks =
    selectedFarmId !== '' && loadedFlockFarmId !== selectedFarmId
  const loadingObservations =
    observationRequestKey !== '' &&
    settledObservationKey !== observationRequestKey
  const activeErrorContext = observationRequestKey
    || (selectedFarmId ? `flocks:${selectedFarmId}` : 'farms')
  const error =
    requestError && requestError.context === activeErrorContext
      ? requestError.message
      : null

  return {
    farms,
    flocks,
    selectedFarmId,
    selectedFlockId,
    selectedSourceId,
    selectedFlock,
    selectedSource,
    observations,
    loading: loadingFarms || loadingFlocks || loadingObservations,
    loadingFarms,
    error,
    setSelectedFarmId: (farmId: string) => {
      setSelectedFarmId(farmId)
      setFlocks([])
      setSelectedFlockId('')
      setSelectedSourceId('')
    },
    setSelectedFlockId: (flockId: string) => {
      const flock = flocks.find((item) => item.flock_id === flockId)
      setSelectedFlockId(flockId)
      setSelectedSourceId(
        flock?.sources.length === 1 ? flock.sources[0].source_id : '',
      )
    },
    setSelectedSourceId,
  }
}
