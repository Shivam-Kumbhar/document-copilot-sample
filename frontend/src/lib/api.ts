import { request } from './http'

export type Thread = {
  id: string
  title: string | null
  created_at: string
  updated_at: string
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

export const api = {
  get: <T>(path: string): Promise<T> => request<T>(path),
  post: <T>(path: string, body: unknown): Promise<T> =>
    request<T>(path, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  put: <T>(path: string, body: unknown): Promise<T> =>
    request<T>(path, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  patch: <T>(path: string, body: unknown): Promise<T> =>
    request<T>(path, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  delete: <T>(path: string): Promise<T> =>
    request<T>(path, { method: 'DELETE' }),
  listThreads: (): Promise<Thread[]> => request<Thread[]>('/api/v1/threads'),
  createThread: (title?: string): Promise<Thread> =>
    request<Thread>('/api/v1/threads', {
      method: 'POST',
      body: JSON.stringify({ title }),
    }),
  listMessages: (threadId: string): Promise<ChatMessage[]> =>
    request<ChatMessage[]>(`/api/v1/threads/${threadId}/messages`),
  deleteThread: (threadId: string): Promise<void> =>
    request<void>(`/api/v1/threads/${threadId}`, { method: 'DELETE' }),
}
