import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from 'react'
import { LogOut, Menu, Plus, Send, Trash2, X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { ChatMessageItem } from '@/components/ChatMessageItem'
import { MessageSkeleton } from '@/components/MessageSkeleton'
import {
  api,
  type ChatMessage,
  type Citation,
  type MessageData,
  type SourcePassage,
  type Thread,
} from '@/lib/api'
import { ApiError, streamRequest } from '@/lib/http'

type ChatPageProps = {
  onSignOut: () => void
}

type Failure = {
  message: string
  retry: 'threads' | 'messages' | null
}

type EventFrame = {
  name: string
  data: unknown
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function parseEventFrame(frame: string): EventFrame | null {
  let name = 'message'
  const dataLines: string[] = []

  for (const line of frame.split(/\r?\n/)) {
    if (line.startsWith(':')) continue
    const separator = line.indexOf(':')
    if (separator < 0) continue

    const field = line.slice(0, separator)
    const value = line.slice(separator + 1).replace(/^ /, '')
    if (field === 'event') name = value
    if (field === 'data') dataLines.push(value)
  }

  if (dataLines.length === 0) return null
  return { name, data: JSON.parse(dataLines.join('\n')) as unknown }
}

function parseCitation(value: unknown): Citation {
  if (
    !isRecord(value) ||
    typeof value.marker !== 'string' ||
    typeof value.chunk_id !== 'string' ||
    typeof value.quote !== 'string'
  ) {
    throw new Error('The chat stream returned an invalid citation.')
  }

  return {
    marker: value.marker,
    chunk_id: value.chunk_id,
    quote: value.quote,
  }
}

function isSourcePassage(value: unknown): value is SourcePassage {
  return (
    isRecord(value) &&
    typeof value.chunk_id === 'string' &&
    typeof value.document_id === 'string' &&
    typeof value.accession_number === 'string' &&
    typeof value.ticker === 'string' &&
    typeof value.fiscal_year === 'number' &&
    typeof value.filing_type === 'string' &&
    typeof value.company_name === 'string' &&
    (typeof value.section === 'string' || value.section === null) &&
    (typeof value.page_number === 'number' || value.page_number === null) &&
    (typeof value.source_start === 'number' || value.source_start === null) &&
    (typeof value.source_end === 'number' || value.source_end === null) &&
    (typeof value.source_url === 'string' || value.source_url === undefined) &&
    typeof value.chunk_text === 'string' &&
    typeof value.token_count === 'number'
  )
}

function parseSources(value: unknown): SourcePassage[] {
  if (!isRecord(value) || !Array.isArray(value.passages)) {
    throw new Error('The chat stream returned invalid source passages.')
  }
  if (!value.passages.every(isSourcePassage)) {
    throw new Error('The chat stream returned an invalid source passage.')
  }
  return value.passages
}

export function ChatPage({ onSignOut }: ChatPageProps) {
  const [threads, setThreads] = useState<Thread[]>([])
  const [activeThread, setActiveThread] = useState<Thread | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [isLoadingThreads, setIsLoadingThreads] = useState(true)
  const [isLoadingMessages, setIsLoadingMessages] = useState(false)
  const [isCreatingThread, setIsCreatingThread] = useState(false)
  const [deletingThreadId, setDeletingThreadId] = useState<string | null>(null)
  const [isSending, setIsSending] = useState(false)
  const [failure, setFailure] = useState<Failure | null>(null)
  const [isSessionExpired, setIsSessionExpired] = useState(false)
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)
  const [selectedSource, setSelectedSource] = useState<{
    messageId: string
    source: SourcePassage
  } | null>(null)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const threadRequestId = useRef(0)
  const messageRequestId = useRef(0)
  const streamController = useRef<AbortController | null>(null)

  const recordFailure = useCallback((
    error: unknown,
    fallback: string,
    retry: Failure['retry'] = null,
  ) => {
    if (error instanceof ApiError && error.status === 401) {
      setIsSessionExpired(true)
      setFailure({
        message: 'Your session has expired. Sign in again to continue.',
        retry: null,
      })
      return
    }

    setFailure({
      message: error instanceof ApiError ? error.message : fallback,
      retry,
    })
  }, [])

  const selectThread = useCallback(async (thread: Thread) => {
    const requestId = ++messageRequestId.current
    setActiveThread(thread)
    setMessages([])
    setSelectedSource(null)
    setFailure(null)
    setIsSidebarOpen(false)
    setIsLoadingMessages(true)

    try {
      const loadedMessages = await api.listMessages(thread.id)
      if (requestId === messageRequestId.current) setMessages(loadedMessages)
    } catch (error) {
      if (requestId === messageRequestId.current) {
        recordFailure(error, 'Unable to load messages.', 'messages')
      }
    } finally {
      if (requestId === messageRequestId.current) setIsLoadingMessages(false)
    }
  }, [recordFailure])

  const loadThreads = useCallback(async () => {
    const requestId = ++threadRequestId.current
    setIsLoadingThreads(true)
    setFailure(null)

    try {
      const loadedThreads = await api.listThreads()
      if (requestId !== threadRequestId.current) return
      setThreads(loadedThreads)
      if (loadedThreads[0]) {
        await selectThread(loadedThreads[0])
      } else {
        setActiveThread(null)
        setMessages([])
        setIsLoadingMessages(false)
      }
    } catch (error) {
      if (requestId === threadRequestId.current) {
        recordFailure(error, 'Unable to load your threads.', 'threads')
      }
    } finally {
      if (requestId === threadRequestId.current) setIsLoadingThreads(false)
    }
  }, [recordFailure, selectThread])

  useEffect(() => {
    void Promise.resolve().then(loadThreads)
    return () => {
      threadRequestId.current += 1
      messageRequestId.current += 1
      streamController.current?.abort()
    }
  }, [loadThreads])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: isSending ? 'auto' : 'smooth',
    })
  }, [isSending, messages])

  async function createThread() {
    setFailure(null)
    setIsCreatingThread(true)
    try {
      const thread = await api.createThread('New research thread')
      setThreads((current) => [thread, ...current])
      await selectThread(thread)
    } catch (error) {
      recordFailure(error, 'Unable to create a thread.')
    } finally {
      setIsCreatingThread(false)
    }
  }

  async function deleteThread(thread: Thread) {
    const title = thread.title || 'Untitled thread'
    if (!window.confirm(`Delete “${title}” and its messages? This cannot be undone.`)) {
      return
    }

    setFailure(null)
    setDeletingThreadId(thread.id)
    try {
      await api.deleteThread(thread.id)
      const remainingThreads = threads.filter((item) => item.id !== thread.id)
      setThreads(remainingThreads)
      if (activeThread?.id === thread.id) {
        setActiveThread(null)
        setMessages([])
        if (remainingThreads[0]) await selectThread(remainingThreads[0])
      }
    } catch (error) {
      recordFailure(error, 'Unable to delete this thread.')
    } finally {
      setDeletingThreadId(null)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const content = draft.trim()
    const thread = activeThread
    if (!content || !thread || isSending || isSessionExpired) return

    setDraft('')
    setFailure(null)
    setIsSending(true)
    const controller = new AbortController()
    streamController.current = controller
    const temporaryUserId = `temporary-user-${Date.now()}`
    const temporaryAssistantId = `temporary-assistant-${Date.now()}`
    const temporaryUserMessage: ChatMessage = {
      id: temporaryUserId,
      role: 'user',
      content,
      created_at: new Date().toISOString(),
    }
    const temporaryAssistantMessage: ChatMessage = {
      id: temporaryAssistantId,
      role: 'assistant',
      content: '',
      created_at: new Date().toISOString(),
      message_data: { citations: [], sources: [] },
    }
    setMessages((current) => [
      ...current,
      temporaryUserMessage,
      temporaryAssistantMessage,
    ])

    try {
      const response = await streamRequest(
        '/api/v1/chat/stream',
        { thread_id: thread.id, message: content },
        controller.signal,
      )
      if (!response.body) throw new Error('The chat stream was empty.')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let assistantText = ''
      let messageData: MessageData = { citations: [], sources: [] }
      let didComplete = false
      let didReceiveAnswer = false

      function updateTemporaryAssistant(
        update: (message: ChatMessage) => ChatMessage,
      ) {
        setMessages((current) =>
          current.map((message) =>
            message.id === temporaryAssistantId ? update(message) : message,
          ),
        )
      }

      function processFrame(frame: string) {
        const event = parseEventFrame(frame)
        if (!event) return
        if (!isRecord(event.data)) {
          throw new Error('The chat stream returned invalid event data.')
        }

        if (event.name === 'answer') {
          if (typeof event.data.text !== 'string' || didReceiveAnswer) {
            throw new Error('The chat stream returned an invalid answer.')
          }
          assistantText = event.data.text
          didReceiveAnswer = true
          updateTemporaryAssistant((message) => ({
            ...message,
            content: assistantText,
          }))
          return
        }

        if (event.name === 'citation') {
          const citation = parseCitation(event.data)
          messageData = {
            ...messageData,
            citations: [...(messageData.citations ?? []), citation],
          }
          updateTemporaryAssistant((message) => ({
            ...message,
            message_data: messageData,
          }))
          return
        }

        if (event.name === 'sources') {
          messageData = {
            ...messageData,
            sources: parseSources(event.data),
          }
          updateTemporaryAssistant((message) => ({
            ...message,
            message_data: messageData,
          }))
          return
        }

        if (event.name === 'done') {
          const evidenceStatus = event.data.evidence_status
          if (
            !didReceiveAnswer ||
            (evidenceStatus !== 'sufficient' &&
              evidenceStatus !== 'insufficient' &&
              evidenceStatus !== 'conflicting')
          ) {
            throw new Error('The chat stream returned an invalid completion event.')
          }
          messageData = { ...messageData, evidence_status: evidenceStatus }
          updateTemporaryAssistant((message) => ({
            ...message,
            message_data: messageData,
          }))
          didComplete = true
          return
        }

        throw new Error(`The chat stream returned an unknown event: ${event.name}`)
      }

      while (true) {
        const { done, value } = await reader.read()
        buffer += decoder.decode(value, { stream: !done })
        buffer = buffer.replace(/\r\n/g, '\n')
        let frameBoundary = buffer.indexOf('\n\n')
        while (frameBoundary !== -1) {
          processFrame(buffer.slice(0, frameBoundary))
          buffer = buffer.slice(frameBoundary + 2)
          frameBoundary = buffer.indexOf('\n\n')
        }
        if (done) {
          if (buffer.trim()) processFrame(buffer)
          break
        }
      }

      if (!didComplete) {
        throw new Error('The chat stream ended before the answer was complete.')
      }
      const persistedMessages = await api.listMessages(thread.id)
      setMessages(persistedMessages)
      setIsSessionExpired(false)
    } catch (error) {
      if (controller.signal.aborted) return
      setMessages((current) =>
        current.filter(
          (message) =>
            message.id !== temporaryUserId &&
            message.id !== temporaryAssistantId,
        ),
      )
      recordFailure(error, 'Unable to send your message.', 'messages')
      try {
        const persistedMessages = await api.listMessages(thread.id)
        setMessages(persistedMessages)
      } catch (loadError) {
        recordFailure(loadError, 'Unable to reload the conversation.', 'messages')
      }
    } finally {
      if (!controller.signal.aborted) {
        streamController.current = null
        setIsSending(false)
      }
    }
  }

  function retryFailedLoad() {
    if (failure?.retry === 'threads') {
      void loadThreads()
    } else if (failure?.retry === 'messages' && activeThread) {
      void selectThread(activeThread)
    }
  }

  return (
    <main className="chat-shell">
      <aside
        className={`thread-sidebar${isSidebarOpen ? ' is-open' : ''}${isSidebarCollapsed ? ' is-collapsed' : ''}`}
        aria-label="Conversation threads"
      >
        <div className="sidebar-heading">
          <div>
            <p className="auth-kicker">Document Copilot</p>
            <h1>Research desk</h1>
          </div>
          <button
            className="mobile-close"
            type="button"
            onClick={() => setIsSidebarOpen(false)}
            aria-label="Close threads"
          >
            <X size={18} />
          </button>
        </div>
        <Button
          className="new-thread"
          type="button"
          onClick={() => void createThread()}
          disabled={isCreatingThread || isSending || isSessionExpired}
        >
          <Plus size={16} />
          {isCreatingThread ? 'Creating…' : 'New thread'}
        </Button>
        <div className="thread-list">
          {isLoadingThreads ? (
            <div className="thread-skeletons" role="status" aria-label="Loading threads">
              <span />
              <span />
              <span />
            </div>
          ) : (
            threads.map((thread) => (
              <div
                className={`thread-item${activeThread?.id === thread.id ? ' is-active' : ''}`}
                key={thread.id}
              >
                <button
                  className="thread-select"
                  type="button"
                  onClick={() => void selectThread(thread)}
                  disabled={isSending || deletingThreadId !== null || isSessionExpired}
                  aria-current={activeThread?.id === thread.id ? 'page' : undefined}
                >
                  <span>{thread.title || 'Untitled thread'}</span>
                  <small>{new Date(thread.updated_at).toLocaleDateString()}</small>
                </button>
                <button
                  className="thread-delete"
                  type="button"
                  onClick={() => void deleteThread(thread)}
                  disabled={isSending || deletingThreadId !== null || isSessionExpired}
                  aria-label={`Delete ${thread.title || 'untitled thread'}`}
                  title="Delete thread"
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))
          )}
          {!isLoadingThreads && threads.length === 0 && (
            <p className="thread-empty">Your saved research threads will appear here.</p>
          )}
        </div>
        <button className="sidebar-signout" type="button" onClick={onSignOut}>
          <LogOut size={16} /> Sign out
        </button>
      </aside>
      {isSidebarOpen && (
        <button
          className="sidebar-scrim"
          type="button"
          aria-label="Close threads"
          onClick={() => setIsSidebarOpen(false)}
        />
      )}
      <section className="chat-main">
        <header className="chat-header">
          <button
            className="desktop-sidebar-toggle"
            type="button"
            onClick={() => setIsSidebarCollapsed((current) => !current)}
            aria-label={isSidebarCollapsed ? 'Show thread sidebar' : 'Hide thread sidebar'}
            title={isSidebarCollapsed ? 'Show threads' : 'Hide threads'}
          >
            <Menu size={19} />
          </button>
          <button
            className="mobile-menu"
            type="button"
            onClick={() => setIsSidebarOpen(true)}
            aria-label="Open threads"
          >
            <Menu size={20} />
          </button>
          <div>
            <p className="auth-kicker">Document Copilot</p>
            <h2>{activeThread?.title || 'New research thread'}</h2>
          </div>
        </header>
        {isSessionExpired && (
          <div className="session-expired" role="alert">
            <span>Your session has expired. Sign in again to continue.</span>
            <Button type="button" variant="outline" onClick={onSignOut}>
              Sign in again
            </Button>
          </div>
        )}
        <div className="message-scroll" role="log" aria-live="polite" aria-busy={isLoadingMessages}>
          {failure && !isSessionExpired && (
            <div className="chat-error" role="alert">
              <span>{failure.message}</span>
              {failure.retry && !isSessionExpired && (
                <button className="retry-button" type="button" onClick={retryFailedLoad}>
                  Retry
                </button>
              )}
            </div>
          )}
          {(isLoadingThreads || isLoadingMessages) && <MessageSkeleton />}
          {!isLoadingThreads && !isLoadingMessages && !activeThread && (
            <div className="chat-welcome">
              <span className="workspace-line" aria-hidden="true" />
              <p className="auth-kicker">Evidence-led research</p>
              <h3>Ask a question about your filings.</h3>
              <p>
                Create a thread to begin. Your answers and cited filing passages
                will appear here.
              </p>
              <Button
                type="button"
                onClick={() => void createThread()}
                disabled={isCreatingThread || isSessionExpired}
              >
                <Plus size={16} />
                {isCreatingThread ? 'Creating…' : 'Create first thread'}
              </Button>
            </div>
          )}
          {messages.map((message) => (
            <ChatMessageItem
              key={message.id}
              message={message}
              isSending={isSending}
              selectedSourceId={
                selectedSource?.messageId === message.id
                  ? selectedSource.source.chunk_id
                  : null
              }
              onSourceSelect={(source) =>
                setSelectedSource({ messageId: message.id, source })
              }
              onSourceClose={() => setSelectedSource(null)}
            />
          ))}
          <div ref={messagesEndRef} />
        </div>
        <form className="composer" onSubmit={(event) => void handleSubmit(event)}>
          <label className="sr-only" htmlFor="chat-message">
            Ask your question
          </label>
          <textarea
            id="chat-message"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder={
              activeThread ? 'Ask about the SEC filings…' : 'Create a thread to begin'
            }
            disabled={!activeThread || isSending || isSessionExpired}
            rows={1}
          />
          <Button
            type="submit"
            size="icon-lg"
            disabled={
              !activeThread || !draft.trim() || isSending || isSessionExpired
            }
            aria-label="Send message"
          >
            <Send size={17} />
          </Button>
        </form>
      </section>
    </main>
  )
}
