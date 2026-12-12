import type { TurnResult, User } from './types'

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

type Auth = { access_token: string; user: User }
let access: string | null = null
let refreshing: Promise<Auth | null> | null = null
const authHeader = { 'X-Studyloom-Request': '1' }

export function setAccess(token: string | null) {
  access = token
}

export async function refresh(): Promise<Auth | null> {
  if (!refreshing) {
    const rotate = async () => {
      const response = await fetch('/api/auth/refresh', { method: 'POST', headers: authHeader })
      if (!response.ok) {
        if (response.status === 401) return null
        throw await apiError(response)
      }
      const auth = await response.json() as Auth
      setAccess(auth.access_token)
      return auth
    }
    refreshing = Promise.resolve(navigator.locks ? navigator.locks.request('studyloom-refresh', rotate) : rotate())
      .finally(() => { refreshing = null })
  }
  return refreshing
}

export async function apiError(response: Response) {
  const payload = await response.json().catch(() => null)
  const detail = payload?.errors?.[0]
    ? `${payload.errors[0].field.replaceAll('_', ' ')}: ${payload.errors[0].message}`
    : payload?.detail
  return new ApiError(
    response.status, typeof detail === 'string'
      ? detail : response.status === 413 ? 'This file exceeds the upload limit.' : 'The request failed. Please try again.',
  )
}

export async function request(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  const headers = new Headers(init.headers)
  headers.set('X-Studyloom-Request', '1')
  if (access) headers.set('Authorization', `Bearer ${access}`)
  if (typeof init.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`/api${path}`, { ...init, headers })
  if (response.status === 401 && retry && !path.startsWith('/auth/')) {
    if (await refresh()) return request(path, init, false)
    setAccess(null)
    window.dispatchEvent(new Event('studyloom-session-expired'))
  }
  if (!response.ok) throw await apiError(response)
  return response
}

export async function api<T = void>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  return response.status === 204 ? undefined as T : await response.json() as T
}

export const json = (method: string, data?: unknown): RequestInit => ({
  method, ...(data === undefined ? {} : { body: JSON.stringify(data) }),
})

export async function download(id: string, filename: string) {
  const response = await request(`/materials/${id}/download`)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 2000)
}

export async function streamTurn(
  path: string, body: unknown, onStatus: (message: string) => void,
  onDelta: (delta: string) => void, signal: AbortSignal,
): Promise<TurnResult> {
  const response = await request(path, { ...json('POST', body), signal })
  const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader()
  if (!reader) throw new Error('The answer stream could not start.')
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const [eventLine, dataLine] = buffer.slice(0, boundary).split('\n')
        buffer = buffer.slice(boundary + 2)
        if (eventLine?.startsWith('event: ') && dataLine?.startsWith('data: ')) {
          const data = JSON.parse(dataLine.slice(6))
          const type = eventLine.slice(7)
          if (type === 'status') onStatus(data.message)
          if (type === 'delta') onDelta(data.text)
          if (type === 'error') throw new Error(data.message)
          if (type === 'complete') return data as TurnResult
        }
        boundary = buffer.indexOf('\n\n')
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
  throw new Error('The connection closed. Reopen the conversation to check for your answer.')
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}
