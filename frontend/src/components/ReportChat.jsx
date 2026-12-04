import { useEffect, useRef, useState } from 'react'
import { CHAT_EXPIRED_DETAIL, messageFromResponse } from '../errors'
import { sessionFetch } from '../api'
import { createRunScope } from '../runScope'
import { CHAT_SAFETY_NOTE, historyBefore, measurementReference, readChatReply } from '../chatConversation'
import ChatAnswer from './ChatAnswer'
import {
  buildFindingQuestion,
  findingQuestionSuggestions,
} from '../askAboutFinding'

function ReportChat({
  analysisId,
  sessionToken,
  onSessionExpired,
  onAnalysisExpired,
  prefillRequest,
  onAttachFiles,
  attachmentErrors = [],
  counts,
  reportCount,
  hasIncompleteReports,
  resolveCitation = () => null,
  onOpenCitation,
}) {
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [isStopping, setIsStopping] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [failedRequest, setFailedRequest] = useState(null)
  const [scope, setScope] = useState(null)
  const [language, setLanguage] = useState('')
  const [deliveryStatus, setDeliveryStatus] = useState('')
  const [isExpired, setIsExpired] = useState(false)
  const composerRef = useRef(null)
  const attachInputRef = useRef(null)
  const activeMessageRef = useRef(null)
  const latestRef = useRef(null)
  const appliedPrefillNonce = useRef(null)
  const sendScopeRef = useRef(null)
  const stopControllerRef = useRef(null)
  if (sendScopeRef.current === null) {
    sendScopeRef.current = createRunScope()
  }

  useEffect(() => {
    resizeComposer()
  }, [draft])

  // Reset (or a new analysis identity, via parent key) cancels the send.
  useEffect(() => {
    const scope = sendScopeRef.current
    return () => {
      scope.cancel()
      stopControllerRef.current?.abort()
    }
  }, [])

  // "Ask about this" prefill: fills the composer without sending anything.
  // Applied once per request nonce so re-renders never clobber a typed
  // draft, and message history / send state are left untouched. A draft the
  // user already typed is preserved; the composer is still focused.
  useEffect(() => {
    if (!prefillRequest || appliedPrefillNonce.current === prefillRequest.nonce) {
      return
    }
    appliedPrefillNonce.current = prefillRequest.nonce
    if (draft.trim() === '' && !activeMessageRef.current) {
      setDraft(prefillRequest.text)
      setScope(prefillRequest.finding ?? null)
    }
    const node = composerRef.current
    if (node) {
      node.focus({ preventScroll: true })
      if (typeof node.scrollIntoView === 'function') {
        const reduceMotion =
          typeof window.matchMedia === 'function' &&
          window.matchMedia('(prefers-reduced-motion: reduce)').matches
        node.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' })
      }
    }
  }, [prefillRequest, draft])

  function markUserMessage(id, state) {
    setMessages((current) => current.map((item) => item.id === id ? { ...item, state } : item))
  }

  async function sendMessage(previous = null) {
    if (activeMessageRef.current || stopControllerRef.current || isExpired) return
    const text = previous?.text ?? draft.trim()
    if (!text) return

    if (!analysisId) {
      setErrorMessage(
        'This analysis is from before a recent update. Please analyze your reports again to enable chat.',
      )
      return
    }

    const question = previous ?? { id: crypto.randomUUID(), text, scope, language }
    const generation = crypto.randomUUID()
    const history = historyBefore(messages, question.id)
    const run = sendScopeRef.current.begin()
    const isRunCurrent = () => sendScopeRef.current.isCurrent(run.id)
    activeMessageRef.current = { question, generation }
    setErrorMessage('')
    setIsSending(true)
    setDeliveryStatus('Preparing an answer…')
    setFailedRequest(null)
    if (!previous) {
      setDraft('')
      setMessages((current) => [...current, { ...question, role: 'user', state: 'generating' }])
    } else if (!question.replaceId) {
      markUserMessage(question.id, 'generating')
    }

    function fail(copy) {
      if (!question.replaceId) markUserMessage(question.id, 'failed')
      setFailedRequest(question)
      setErrorMessage(copy)
      setDeliveryStatus('')
    }

    try {
      const response = await sessionFetch('/api/chat', sessionToken, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          analysis_id: analysisId,
          messages: history,
          message: text,
          version: 2,
          generation_id: generation,
          measurement_id: measurementReference(question.scope),
          language: question.language || null,
        }),
        signal: run.signal,
      })

      let data = null
      try {
        data = await response.json()
      } catch {
        data = null
      }

      // A superseded or cancelled send must never touch state.
      if (!isRunCurrent()) {
        return
      }

      if (!response.ok) {
        if (response.status === 401 && onSessionExpired) {
          onSessionExpired()
          return
        }
        if (data?.detail === CHAT_EXPIRED_DETAIL) {
          if (onAnalysisExpired) {
            onAnalysisExpired()
            return
          }
          setIsExpired(true)
        }
        fail(
          messageFromResponse(
            response,
            data,
            'Your question could not be answered right now. Please try again.',
          ),
        )
        return
      }

      const reply = readChatReply(data, analysisId, generation, resolveCitation)
      if (!reply) {
        fail('Scanora could not validate this answer. Try asking again.')
        return
      }

      setMessages((current) => {
        const answer = { id: question.replaceId ?? crypto.randomUUID(), role: 'assistant', state: 'completed',
          text: reply.answer, replyTo: question.id, reply }
        if (question.replaceId) return current.map((item) => item.id === question.replaceId ? answer : item)
        return [...current.map((item) => item.id === question.id ? { ...item, state: 'completed' } : item), answer]
      })
      const nearLatest = (latestRef.current?.getBoundingClientRect().top ?? 0) <= window.innerHeight + 160
      setDeliveryStatus('Answer ready.')
      if (nearLatest && !question.replaceId) {
        requestAnimationFrame(() => latestRef.current?.scrollIntoView?.({ block: 'nearest' }))
      }
    } catch (err) {
      if (!isRunCurrent()) {
        return
      }
      if (err && err.name === 'AbortError') {
        // Cancelled via reset/unmount; that flow already owns the state.
        return
      }
      fail('Scanora could not reach the server. Try again in a moment.')
    } finally {
      if (isRunCurrent()) {
        setIsSending(false)
        activeMessageRef.current = null
      }
    }
  }

  function stopSending() {
    const active = activeMessageRef.current
    if (!active) return
    sendScopeRef.current.cancel()
    activeMessageRef.current = null
    setIsSending(false)
    if (!active.question.replaceId) markUserMessage(active.question.id, 'cancelled')
    setFailedRequest(active.question)
    setErrorMessage('This question was stopped before an answer arrived.')
    setDeliveryStatus('Stopping request…')
    if (!sessionToken) {
      setDeliveryStatus('')
      return
    }
    const stopController = new AbortController()
    stopControllerRef.current = stopController
    setIsStopping(true)
    void sessionFetch('/api/chat/cancel', sessionToken, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ analysis_id: analysisId, generation_id: active.generation }),
      signal: AbortSignal.any([stopController.signal, AbortSignal.timeout(5000)]),
    }).then((response) => {
      if (!stopController.signal.aborted) {
        setDeliveryStatus(response.ok ? 'Stopped in Scanora.' : 'Scanora could not confirm the stop on the server.')
      }
    }).catch(() => {
      if (!stopController.signal.aborted) setDeliveryStatus('Scanora could not confirm the stop on the server.')
    }).finally(() => {
      stopControllerRef.current = null
      if (!stopController.signal.aborted) setIsStopping(false)
    })
  }

  function resizeComposer() {
    if (composerRef.current) {
      composerRef.current.style.height = 'auto'
      composerRef.current.style.height = `${Math.min(composerRef.current.scrollHeight, 180)}px`
    }
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.keyCode !== 229) {
      event.preventDefault()
      sendMessage()
    }
  }

  function handleSuggestedQuestion(question) {
    const finding = prefillRequest?.finding
    setDraft(finding && !measurementReference(finding) ? buildFindingQuestion(finding, question) : question)
    setScope(prefillRequest?.finding ?? null)
    composerRef.current?.focus()
  }

  function reviseQuestion(item) {
    setDraft(item.text)
    setScope(item.scope)
    setDeliveryStatus('Edit the draft to ask a new question. Earlier messages stay here.')
    composerRef.current?.focus()
  }

  const latestAnswer = messages.findLast((item) => item.role === 'assistant')
  const regenerate = (item) => {
    const precedingQuestion = messages.find((question) => question.id === item.replyTo)
    if (precedingQuestion) void sendMessage({ ...precedingQuestion, replaceId: item.id })
  }
  const suggestions = [
    hasIncompleteReports ? 'Which reports are included in this analysis?' : 'What do the printed reference ranges mean?',
    counts?.sourceConflicts ? 'Which of my results disagree with the source text?' : 'What information is missing from these results?',
    'What questions could I ask my clinician?',
  ]

  return (
    <section
      className="scanora-chat-section"
      aria-labelledby="report-chat-heading"
    >
      <div className="scanora-chat-panel">
        <div className="scanora-chat-header">
          <h2
            id="report-chat-heading"
            className="scanora-section-title font-heading font-semibold text-scanora-text"
          >
            Ask Scanora
          </h2>
          <label className="scanora-chat-language">
            Reply language
            <select value={language} onChange={(event) => setLanguage(event.target.value)}
              className="scanora-result-input scanora-focus-ring">
              <option value="">Match my question</option>
              <option value="en">English</option>
              <option value="hi" lang="hi">हिन्दी</option>
              <option value="hi-Latn" lang="hi-Latn">Hinglish</option>
            </select>
          </label>
        </div>
        <p className="scanora-supporting-copy max-w-2xl text-scanora-muted">
          Ask about a result, printed reference range or medical term.
        </p>
        <p className="scanora-chat-note">{CHAT_SAFETY_NOTE}</p>
        {analysisId && !isExpired && Number.isInteger(reportCount) && (
          <p className="scanora-chat-note">
            {reportCount} analyzed {reportCount === 1 ? 'report' : 'reports'} in this conversation{hasIncompleteReports && ' · Analysis incomplete'}
          </p>
        )}

        {attachmentErrors.length > 0 && (
          <div className="scanora-error" role="alert">
            <p>Some reports could not be added:</p>
            <ul className="list-disc pl-5">
              {attachmentErrors.map((error, index) => <li key={`${error}-${index}`}>{error}</li>)}
            </ul>
          </div>
        )}

        {!prefillRequest?.finding && messages.length === 0 && analysisId && !isExpired && (
          <div className="scanora-chat-starters">
            <h3>Questions to start with</h3>
            <ul className="scanora-question-suggestions flex flex-wrap gap-2">
              {suggestions.map((question) => (
                <li key={question}>
                  <button type="button" className="scanora-control scanora-control-secondary scanora-focus-ring"
                    onClick={() => handleSuggestedQuestion(question)}>{question}</button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {prefillRequest?.finding && (
          <div className="scanora-chat-starters">
            <p className="scanora-supporting-copy font-medium text-scanora-muted">
              Questions about <bdi>{prefillRequest.finding.name}</bdi>
              {prefillRequest.finding.sourceLabel && <span> from <bdi>{prefillRequest.finding.sourceLabel}</bdi></span>}
            </p>
            <p className="scanora-measurement-note">
              Extracted value <bdi>{prefillRequest.finding.value ?? 'Unavailable'}</bdi>
              {prefillRequest.finding.unit && <> · Unit <bdi>{prefillRequest.finding.unit}</bdi></>}
              {' · Printed reference range '}<bdi>{prefillRequest.finding.reference_range ?? 'Unavailable'}</bdi>.
              {prefillRequest.finding.reason && <> {prefillRequest.finding.reason}</>}
              {prefillRequest.finding.conflict && <> The report flag and printed-range comparison disagree.</>}
            </p>
            {draft.trim() && draft !== prefillRequest.text && (
              <button
                type="button"
                className="scanora-text-control scanora-focus-ring"
                disabled={isSending || isExpired}
                onClick={() => { setDraft(prefillRequest.text); setScope(prefillRequest.finding); composerRef.current?.focus() }}
              >
                Replace draft with finding question
              </button>
            )}
            <ul className="scanora-question-suggestions flex flex-wrap gap-2">
              {findingQuestionSuggestions(prefillRequest.finding).map((question) => (
                <li key={question}>
                  <button
                    type="button"
                    onClick={() => handleSuggestedQuestion(question)}
                    className="scanora-focus-ring inline-flex min-h-11 cursor-pointer items-center rounded-full border border-scanora-border bg-scanora-surface px-4 py-2 text-sm text-scanora-muted transition-colors hover:border-scanora-brand hover:text-scanora-brand"
                  >
                    {question}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {!analysisId && (
          <p className="scanora-supporting-copy text-scanora-muted">
            Chat is unavailable for analyses from before this update. Analyze your reports again to ask questions.
          </p>
        )}

        {isExpired && (
          <p className="scanora-supporting-copy text-scanora-muted">
            This analysis has expired. Analyze your reports again to keep asking questions.
          </p>
        )}

        {messages.length > 0 && (
          <ol className="scanora-chat-transcript" aria-label="Conversation messages">
            {messages.map((item) => (
              <li
                key={item.id}
                className={`scanora-chat-message flex flex-col gap-2 max-w-[88%] rounded-lg p-4 text-sm leading-relaxed ${
                  item.role === 'user'
                    ? 'ml-auto border border-scanora-brand/20 bg-scanora-brand-soft text-scanora-ink'
                    : 'mr-auto border border-scanora-border bg-scanora-surface-muted text-scanora-ink'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="scanora-file-limit font-semibold text-scanora-muted">
                    {item.role === 'user' ? 'You' : 'Scanora'}
                  </span>
                  {['failed', 'cancelled'].includes(item.state) && (
                    <span className="text-xs font-semibold text-scanora-error">
                      {item.state === 'cancelled' ? 'Stopped' : 'Answer unavailable'}
                    </span>
                  )}
                </div>
                {item.role === 'user' ? (
                  <>
                    <p className="whitespace-pre-wrap" dir="auto">{item.text}</p>
                    {item.scope && <p className="scanora-chat-note"><bdi>{item.scope.name}</bdi> · <bdi>{item.scope.sourceLabel}</bdi></p>}
                    {item.state !== 'generating' && !isExpired && (
                      <button type="button" className="scanora-text-control scanora-focus-ring"
                        disabled={isSending} onClick={() => reviseQuestion(item)}>Revise question</button>
                    )}
                  </>
                ) : (
                  <ChatAnswer reply={item.reply} resolveCitation={resolveCitation} onOpenCitation={onOpenCitation}
                    busy={isSending || isStopping || isExpired} onRegenerate={latestAnswer?.id === item.id && messages.at(-1)?.id === item.id
                      ? () => regenerate(item) : undefined} />
                )}
              </li>
            ))}
          </ol>
        )}

        <p role="status" aria-label="Chat status" ref={latestRef} className="scanora-chat-note">{deliveryStatus}</p>

        {errorMessage && (
          <div role="alert" className="scanora-error flex flex-col gap-2 px-4 py-4 text-sm leading-relaxed">
            <p className="break-words">{errorMessage}</p>
            {failedRequest && !isExpired && (
              <button
                type="button"
                onClick={() => sendMessage(failedRequest)}
                disabled={isSending || isStopping}
                className="scanora-focus-ring inline-flex min-h-11 cursor-pointer items-center rounded-md border border-scanora-error-border bg-scanora-surface px-4 py-2 text-sm font-medium text-scanora-error transition-colors duration-180 hover:bg-scanora-surface-muted disabled:opacity-60"
              >
                Try again
              </button>
            )}
          </div>
        )}
      </div>

      <div className="scanora-composer-wrap">
        {scope && (
          <div className="scanora-chat-scope">
            <p>About <bdi>{scope.name}</bdi> · <bdi>{scope.sourceLabel}</bdi></p>
            <button type="button" className="scanora-text-control scanora-focus-ring" disabled={isSending}
              onClick={() => { setScope(null); composerRef.current?.focus() }}>Clear finding</button>
          </div>
        )}
        <div className="scanora-composer">
          {onAttachFiles && (
            <>
              <input
                ref={attachInputRef}
                type="file"
                accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
                multiple
                className="sr-only"
                tabIndex={-1}
                aria-hidden="true"
                onChange={(event) => {
                  onAttachFiles(event.target.files)
                  event.target.value = ''
                }}
              />
              <button
                type="button"
                onClick={() => attachInputRef.current?.click()}
                disabled={isSending}
                className="scanora-attach-button scanora-focus-ring"
                aria-label="Attach more reports"
                title="Attach more reports"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                  <path strokeLinecap="round" d="M12 5v14M5 12h14" />
                </svg>
              </button>
            </>
          )}
          <label htmlFor="report-chat-input" className="sr-only">
            Ask a question about your report findings
          </label>
          <textarea
            id="report-chat-input"
            ref={composerRef}
            value={draft}
            onChange={(event) => {
              setDraft(event.target.value)
              resizeComposer()
            }}
            onKeyDown={handleKeyDown}
            placeholder="Ask a follow-up question about your report…"
            rows={1}
            maxLength={2000}
            autoComplete="off"
            dir="auto"
            disabled={isSending || !analysisId || isExpired}
            aria-describedby="report-chat-hint"
            className="scanora-composer-input scanora-focus-ring"
          />

          <button
            type="button"
            onClick={() => {
              if (isSending) {
                stopSending()
              } else {
                sendMessage()
              }
            }}
            disabled={!isSending && (isStopping || draft.trim() === '' || !analysisId || isExpired)}
            className="scanora-send-button scanora-focus-ring"
            aria-label={isSending ? 'Stop' : 'Send question'}
          >
            <svg
              className="scanora-send-icon"
              fill="none"
              viewBox="0 0 24 24"
              strokeWidth={isSending ? '0' : '2.5'}
              stroke="currentColor"
              aria-hidden="true"
            >
              {isSending ? (
                <rect x="6" y="6" width="12" height="12" rx="1" fill="currentColor" />
              ) : (
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
              )}
            </svg>
          </button>
        </div>
        <p id="report-chat-hint" className="scanora-file-limit text-scanora-faint">
          Press Enter to send, Shift + Enter for a new line.
        </p>
      </div>
    </section>
  )
}

export default ReportChat
