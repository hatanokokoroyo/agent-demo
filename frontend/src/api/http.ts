import type {
  SessionCreateRequest,
  SessionHistoryRead,
  SessionListResponse,
  SessionRead,
} from './types'

export const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })

  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed with status ${response.status}`)
  }

  return (await response.json()) as T
}

export function fetchSessions(): Promise<SessionListResponse> {
  return request<SessionListResponse>('/api/sessions')
}

export function createSession(payload: SessionCreateRequest): Promise<SessionRead> {
  return request<SessionRead>('/api/sessions', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function fetchSessionHistory(sessionId: string): Promise<SessionHistoryRead> {
  return request<SessionHistoryRead>(`/api/sessions/${sessionId}/history`)
}
