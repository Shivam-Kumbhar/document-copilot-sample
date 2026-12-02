import { useRef, useState, type ReactNode } from 'react'
import { X } from 'lucide-react'

import type { ChatMessage, Citation, SourcePassage } from '@/lib/api'

type ChatMessageItemProps = {
  message: ChatMessage
  isSending: boolean
  selectedSourceId: string | null
  onSourceSelect: (source: SourcePassage) => void
  onSourceClose: () => void
}

type CitationReferenceProps = {
  citation: Citation
  source: SourcePassage
  sourceElementId: string
  isExpanded: boolean
  onClick: () => void
}

function getFilingUrl(sourceUrl?: string): string | null {
  if (!sourceUrl) return null
  try {
    const url = new URL(sourceUrl)
    if (
      url.protocol !== 'https:' ||
      (url.hostname !== 'sec.gov' && !url.hostname.endsWith('.sec.gov'))
    ) {
      return null
    }
    return url.toString()
  } catch {
    return null
  }
}

function CitationReference({
  citation,
  source,
  sourceElementId,
  isExpanded,
  onClick,
}: CitationReferenceProps) {
  const triggerRef = useRef<HTMLButtonElement>(null)
  const [popoverPosition, setPopoverPosition] = useState<{
    left: number
    top: number
  } | null>(null)
  const [isPopoverOpen, setIsPopoverOpen] = useState(false)
  const filingUrl = getFilingUrl(source.source_url)

  function showPopover() {
    const trigger = triggerRef.current
    if (!trigger) return

    const bounds = trigger.getBoundingClientRect()
    const popoverWidth = Math.min(300, window.innerWidth - 24)
    const left = Math.max(
      12,
      Math.min(bounds.left, window.innerWidth - popoverWidth - 12),
    )
    const popoverHeight = 180
    const top =
      bounds.bottom + popoverHeight + 12 <= window.innerHeight
        ? bounds.bottom + 8
        : Math.max(12, bounds.top - popoverHeight - 8)

    setPopoverPosition({ left, top })
    setIsPopoverOpen(true)
  }

  return (
    <span
      className="citation-wrap"
      onMouseEnter={showPopover}
      onMouseLeave={() => setIsPopoverOpen(false)}
      onFocus={showPopover}
      onBlur={(event) => {
        const target = event.relatedTarget
        if (!(target instanceof Node) || !event.currentTarget.contains(target)) {
          setIsPopoverOpen(false)
        }
      }}
    >
      <button
        ref={triggerRef}
        className="citation-marker"
        type="button"
        aria-label={`View source for citation ${citation.marker}`}
        aria-describedby={
          isPopoverOpen ? `citation-tooltip-${sourceElementId}` : undefined
        }
        aria-expanded={isExpanded}
        aria-controls={sourceElementId}
        onClick={onClick}
      >
        {citation.marker}
      </button>
      {isPopoverOpen && popoverPosition && (
        <span
          className="citation-popover"
          role="tooltip"
          id={`citation-tooltip-${sourceElementId}`}
          style={{ left: popoverPosition.left, top: popoverPosition.top }}
        >
          <span className="citation-excerpt">“{citation.quote}”</span>
          <span className="citation-section">
            {source.company_name} · {source.filing_type} · FY{source.fiscal_year}
            {source.section ? ` · ${source.section}` : ''}
          </span>
          {filingUrl ? (
            <a href={filingUrl} target="_blank" rel="noreferrer">
              Open SEC filing
            </a>
          ) : (
            <span className="source-link-unavailable">Filing link unavailable</span>
          )}
        </span>
      )}
    </span>
  )
}

function renderAnswer(
  message: ChatMessage,
  selectedSourceId: string | null,
  onSourceSelect: (source: SourcePassage) => void,
): ReactNode {
  const citations = message.message_data?.citations ?? []
  const sources = message.message_data?.sources ?? []
  const citationByMarker = new Map(
    citations.map((citation) => [citation.marker, citation]),
  )

  return message.content.split(/(\[\d+\])/g).map((part, index) => {
    const citation = citationByMarker.get(part)
    const source = citation
      ? sources.find((passage) => passage.chunk_id === citation.chunk_id)
      : undefined

    if (!citation || !source) return part

    return (
      <CitationReference
        key={`${message.id}-${index}`}
        citation={citation}
        source={source}
        sourceElementId={`source-${message.id}-${source.chunk_id}`}
        isExpanded={selectedSourceId === source.chunk_id}
        onClick={() => onSourceSelect(source)}
      />
    )
  })
}

export function ChatMessageItem({
  message,
  isSending,
  selectedSourceId,
  onSourceSelect,
  onSourceClose,
}: ChatMessageItemProps) {
  const sources = message.message_data?.sources ?? []
  const activeSource =
    sources.find((source) => source.chunk_id === selectedSourceId) ?? null
  const activeFilingUrl = activeSource
    ? getFilingUrl(activeSource.source_url)
    : null

  return (
    <article
      className={`message ${message.role}`}
      aria-label={`${message.role === 'user' ? 'Your' : 'Copilot'} message`}
    >
      <span className="message-role">
        {message.role === 'user' ? 'You' : 'Copilot'}
      </span>
      <p>
        {message.content
          ? renderAnswer(message, selectedSourceId, onSourceSelect)
          : isSending
            ? 'Researching the filings…'
            : ''}
      </p>
      {activeSource && (
        <section
          className="source-viewer"
          id={`source-${message.id}-${activeSource.chunk_id}`}
          aria-label="Selected source passage"
        >
          <div className="source-viewer-heading">
            <strong>
              {activeSource.company_name} · {activeSource.filing_type} ·
              {' '}FY{activeSource.fiscal_year}
            </strong>
            <button type="button" onClick={onSourceClose} aria-label="Close source passage">
              <X size={16} />
            </button>
          </div>
          <p className="source-section">
            {activeSource.section || 'Section not specified'}
            {activeSource.page_number
              ? ` · Page ${activeSource.page_number}`
              : ''}
          </p>
          <p className="source-passage">{activeSource.chunk_text}</p>
          {activeFilingUrl ? (
            <a href={activeFilingUrl} target="_blank" rel="noreferrer">
              Open SEC filing
            </a>
          ) : (
            <span className="source-link-unavailable">Filing link unavailable</span>
          )}
        </section>
      )}
      {message.role === 'assistant' && sources.length > 0 && (
        <details className="source-list">
          <summary>
            Evidence passages <span>{sources.length}</span>
          </summary>
          <div className="source-list-content">
            {sources.map((source) => {
              const filingUrl = getFilingUrl(source.source_url)
              return (
                <article className="source-item" key={source.chunk_id}>
                  <h3>
                    {source.company_name} · {source.filing_type} ·
                    {' '}FY{source.fiscal_year}
                  </h3>
                  <p className="source-section">
                    {source.section || 'Section not specified'}
                    {source.page_number ? ` · Page ${source.page_number}` : ''}
                  </p>
                  <p>{source.chunk_text}</p>
                  {filingUrl && (
                    <a href={filingUrl} target="_blank" rel="noreferrer">
                      Open SEC filing
                    </a>
                  )}
                </article>
              )
            })}
          </div>
        </details>
      )}
    </article>
  )
}
