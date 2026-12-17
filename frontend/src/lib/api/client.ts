import { apiUrl } from './config.ts'

export class ApiError extends Error {
  readonly status?: number
  readonly code: 'http_error' | 'network_error' | 'timeout' | 'invalid_response'

  constructor(
    message: string,
    code: ApiError['code'],
    status?: number,
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

const SAFE_HTTP_MESSAGES: Record<number, string> = {
  401: 'Sign-in is required to continue.',
  403: 'You do not have permission to perform this action.',
  404: 'The requested resource was not found.',
  413: 'The request is larger than the allowed limit.',
  422: 'Some submitted information could not be accepted.',
  429: 'Too many requests. Please wait before trying again.',
  500: 'The service encountered an unexpected error.',
  502: 'The service could not complete this request.',
  503: 'The service is temporarily unavailable.',
  504: 'The service took too long to respond.',
}

export interface ApiRequestInit extends RequestInit {
  skipAuth?: boolean
}

type TokenProvider = () => string | null
type UnauthorizedHandler = () => void

let getAccessToken: TokenProvider = () => null
let onUnauthorized: UnauthorizedHandler | null = null

export function configureAuthHandlers(handlers: {
  getAccessToken: TokenProvider
  onUnauthorized: UnauthorizedHandler | null
}): void {
  getAccessToken = handlers.getAccessToken
  onUnauthorized = handlers.onUnauthorized
}

export async function apiRequest<TResponse>(
  path: string,
  init: ApiRequestInit = {},
  timeoutMs = 30_000,
): Promise<TResponse> {
  const { skipAuth = false, headers: callerHeaders, ...fetchInit } = init
  const controller = new AbortController()
  const callerSignal = fetchInit.signal
  const abortFromCaller = () => controller.abort(callerSignal?.reason)

  if (callerSignal?.aborted) {
    abortFromCaller()
  } else {
    callerSignal?.addEventListener('abort', abortFromCaller, { once: true })
  }

  const headers = new Headers(callerHeaders)
  if (!skipAuth) {
    const token = getAccessToken()
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`)
    }
  }

  const timeoutId = globalThis.setTimeout(
    () => controller.abort(new Error('Request timed out')),
    timeoutMs,
  )

  try {
    const response = await fetch(apiUrl(path), {
      ...fetchInit,
      headers,
      signal: controller.signal,
    })

    if (!response.ok) {
      if (response.status === 401 && !skipAuth) {
        onUnauthorized?.()
      }
      throw new ApiError(
        SAFE_HTTP_MESSAGES[response.status] ?? `The request failed (HTTP ${response.status}).`,
        'http_error',
        response.status,
      )
    }

    try {
      return (await response.json()) as TResponse
    } catch {
      throw new ApiError('The service returned an invalid response.', 'invalid_response', response.status)
    }
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    if (controller.signal.aborted) {
      if (callerSignal?.aborted) {
        throw new ApiError('The request was cancelled.', 'network_error')
      }
      throw new ApiError('The service took too long to respond.', 'timeout')
    }
    throw new ApiError(
      'The API could not be reached. Check the connection and try again.',
      'network_error',
    )
  } finally {
    globalThis.clearTimeout(timeoutId)
    callerSignal?.removeEventListener('abort', abortFromCaller)
  }
}
