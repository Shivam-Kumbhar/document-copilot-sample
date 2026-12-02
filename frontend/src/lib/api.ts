import { request } from './http'

export type Thread = {
  id: string
  title: string | null
  created_at: string
  updated_at: string
}

export type Citation = {
  marker: string
  chunk_id: string
  quote: string
}

export type SourcePassage = {
  chunk_id: string
  document_id: string
  accession_number: string
  ticker: string
  fiscal_year: number
  filing_type: string
  company_name: string
  section: string | null
  page_number: number | null
  source_start: number | null
  source_end: number | null
  source_url?: string
  chunk_text: string
  token_count: number
}

export type MessageData = {
  evidence_status?: 'sufficient' | 'insufficient' | 'conflicting'
  citations?: Citation[]
  sources?: SourcePassage[]
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
  message_data?: MessageData | null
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
