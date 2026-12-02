import { env } from './env'
import { supabase } from './supabase'

export class ApiError extends Error {
  readonly status: number
  readonly isNetworkError: boolean

  constructor(message: string, status = 0, isNetworkError = false) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.isNetworkError = isNetworkError
  }
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const { data, error: sessionError } = await supabase.auth.getSession()
  if (sessionError) {
    throw new ApiError('Your session could not be restored. Please sign in again.', 401)
  }

  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (data.session?.access_token) {
    headers.set('Authorization', `Bearer ${data.session.access_token}`)
  }

  let response: Response
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      ...init,
      headers,
    })
  } catch {
    throw new ApiError(
      'Unable to reach the Document Copilot API.',
      0,
      true,
    )
  }

  const contentType = response.headers.get('content-type') ?? ''
  const payload = contentType.includes('application/json')
    ? await response.json()
    : await response.text()

  if (!response.ok) {
    const message =
      typeof payload === 'object' &&
      payload !== null &&
      'detail' in payload &&
      typeof payload.detail === 'string'
        ? payload.detail
        : 'The request could not be completed.'
    throw new ApiError(message, response.status)
  }

  return payload as T
}

export async function streamRequest(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  const { data, error: sessionError } = await supabase.auth.getSession()
  if (sessionError || !data.session?.access_token) {
    throw new ApiError('Your session has expired. Please sign in again.', 401)
  }

  const headers = new Headers({
    Accept: 'text/event-stream',
    'Content-Type': 'application/json',
    Authorization: `Bearer ${data.session.access_token}`,
  })

  let response: Response
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
    })
  } catch {
    throw new ApiError('Unable to reach the Document Copilot API.', 0, true)
  }

  if (!response.ok) {
    let message = 'The chat request could not be completed.'
    if (response.headers.get('content-type')?.includes('application/json')) {
      const payload: unknown = await response.json()
      if (
        typeof payload === 'object' &&
        payload !== null &&
        'detail' in payload &&
        typeof payload.detail === 'string'
      ) {
        message = payload.detail
      }
    }
    throw new ApiError(message, response.status)
  }

  return response
}
