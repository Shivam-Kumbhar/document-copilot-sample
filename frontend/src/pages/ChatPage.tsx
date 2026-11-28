import { FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { LogOut, Menu, Plus, Send, X } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { api, type ChatMessage, type Thread } from '@/lib/api'
import { ApiError, streamRequest } from '@/lib/http'

type ChatPageProps = {
  onSignOut: () => void
}

export function ChatPage({ onSignOut }: ChatPageProps) {
  const [threads, setThreads] = useState<Thread[]>([])
  const [activeThread, setActiveThread] = useState<Thread | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSending, setIsSending] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const selectThread = useCallback(async (thread: Thread) => {
    setActiveThread(thread)
    setIsSidebarOpen(false)
    try {
      setMessages(await api.listMessages(thread.id))
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : 'Unable to load messages.')
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    async function initialize() {
      setIsLoading(true)
      setErrorMessage(null)
      try {
        const loadedThreads = await api.listThreads()
        if (cancelled) return
        setThreads(loadedThreads)
        if (loadedThreads[0]) {
          await selectThread(loadedThreads[0])
        }
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(
            error instanceof ApiError ? error.message : 'Unable to load your threads.',
          )
        }
      } finally {
        if (!cancelled) setIsLoading(false)
      }
    }
    void initialize()
    return () => {
      cancelled = true
    }
  }, [selectThread])

  async function createThread() {
    setErrorMessage(null)
    try {
      const thread = await api.createThread('New research thread')
      setThreads((current) => [thread, ...current])
      await selectThread(thread)
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : 'Unable to create a thread.')
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const content = draft.trim()
    if (!content || !activeThread || isSending) return

    setDraft('')
    setErrorMessage(null)
    setIsSending(true)
    const temporaryUserMessage: ChatMessage = {
      id: `temporary-user-${Date.now()}`,
      role: 'user',
      content,
      created_at: new Date().toISOString(),
    }
    const temporaryAssistantMessage: ChatMessage = {
      id: `temporary-assistant-${Date.now()}`,
      role: 'assistant',
      content: '',
      created_at: new Date().toISOString(),
    }
    setMessages((current) => [...current, temporaryUserMessage, temporaryAssistantMessage])

    try {
      const response = await streamRequest('/api/v1/chat/stream', {
        thread_id: activeThread.id,
        message: content,
      })
      if (!response.body) throw new Error('The chat stream was empty.')
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let assistantText = ''

      while (true) {
        const { done, value } = await reader.read()
        buffer += decoder.decode(value, { stream: !done })
        const events = buffer.split('\n\n')
        buffer = events.pop() ?? ''
        for (const event of events) {
          const dataLine = event.split('\n').find((line) => line.startsWith('data: '))
          if (!dataLine) continue
          const data = JSON.parse(dataLine.slice(6)) as { text?: string }
          if (data.text) {
            assistantText += data.text
            setMessages((current) =>
              current.map((message) =>
                message.id === temporaryAssistantMessage.id
                  ? { ...message, content: assistantText }
                  : message,
              ),
            )
          }
        }
        if (done) break
      }
      const persistedMessages = await api.listMessages(activeThread.id)
      setMessages(persistedMessages)
    } catch (error) {
      setMessages((current) =>
        current.filter(
          (message) =>
            message.id !== temporaryUserMessage.id &&
            message.id !== temporaryAssistantMessage.id,
        ),
      )
      setErrorMessage(error instanceof ApiError ? error.message : 'Unable to send your message.')
    } finally {
      setIsSending(false)
    }
  }

  return (
    <main className="chat-shell">
      <aside className={`thread-sidebar ${isSidebarOpen ? 'is-open' : ''}`}>
        <div className="sidebar-heading">
          <div>
            <p className="auth-kicker">Driftwood Capital</p>
            <h1>Research desk</h1>
          </div>
          <button className="mobile-close" type="button" onClick={() => setIsSidebarOpen(false)} aria-label="Close threads">
            <X size={18} />
          </button>
        </div>
        <Button className="new-thread" type="button" onClick={() => void createThread()}>
          <Plus size={16} /> New thread
        </Button>
        <div className="thread-list" aria-label="Conversation threads">
          {threads.map((thread) => (
            <button
              className={`thread-item ${activeThread?.id === thread.id ? 'is-active' : ''}`}
              key={thread.id}
              type="button"
              onClick={() => void selectThread(thread)}
            >
              <span>{thread.title || 'Untitled thread'}</span>
              <small>{new Date(thread.updated_at).toLocaleDateString()}</small>
            </button>
          ))}
          {!isLoading && threads.length === 0 && <p className="thread-empty">Your saved research threads will appear here.</p>}
        </div>
        <button className="sidebar-signout" type="button" onClick={onSignOut}>
          <LogOut size={16} /> Sign out
        </button>
      </aside>
      {isSidebarOpen && <button className="sidebar-scrim" type="button" aria-label="Close threads" onClick={() => setIsSidebarOpen(false)} />}
      <section className="chat-main">
        <header className="chat-header">
          <button className="mobile-menu" type="button" onClick={() => setIsSidebarOpen(true)} aria-label="Open threads">
            <Menu size={20} />
          </button>
          <div>
            <p className="auth-kicker">Document Copilot</p>
            <h2>{activeThread?.title || 'New research thread'}</h2>
          </div>
        </header>
        <div className="message-scroll">
          {errorMessage && <p className="chat-error" role="alert">{errorMessage}</p>}
          {isLoading && <p className="chat-status">Loading your research desk…</p>}
          {!isLoading && !activeThread && (
            <div className="chat-welcome">
              <span className="workspace-line" aria-hidden="true" />
              <p className="auth-kicker">Evidence-led research</p>
              <h3>Ask a question about your filings.</h3>
              <p>Create a thread to begin. Grounded answers and citations will appear here once retrieval is connected.</p>
              <Button type="button" onClick={() => void createThread()}><Plus size={16} /> Create first thread</Button>
            </div>
          )}
          {messages.map((message) => (
            <article className={`message ${message.role}`} key={message.id}>
              <span className="message-role">{message.role === 'user' ? 'You' : 'Copilot'}</span>
              <p>{message.content || (isSending ? 'Thinking…' : '')}</p>
            </article>
          ))}
          <div ref={messagesEndRef} />
        </div>
        <form className="composer" onSubmit={(event) => void handleSubmit(event)}>
          <label className="sr-only" htmlFor="chat-message">Ask your question</label>
          <textarea
            id="chat-message"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder={activeThread ? 'Ask about the SEC filings…' : 'Create a thread to begin'}
            disabled={!activeThread || isSending}
            rows={1}
          />
          <Button type="submit" size="icon-lg" disabled={!activeThread || !draft.trim() || isSending} aria-label="Send message">
            <Send size={17} />
          </Button>
        </form>
      </section>
    </main>
  )
}
