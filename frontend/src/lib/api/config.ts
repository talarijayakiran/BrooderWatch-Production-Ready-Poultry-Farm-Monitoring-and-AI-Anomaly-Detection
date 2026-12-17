const configuredBaseUrl = import.meta.env?.VITE_API_BASE_URL?.trim()

export const API_BASE_URL = (configuredBaseUrl || '/api/v1').replace(/\/+$/, '')

export function apiUrl(path: string): string {
  const normalizedPath = path.replace(/^\/+/, '')
  return `${API_BASE_URL}/${normalizedPath}`
}
