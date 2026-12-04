import { lazy, Suspense, useRef, useState } from 'react'
import { STATUS_LABELS, VERIFICATION_LABELS } from '../resultsModel'

const ChatMarkdown = lazy(() => import('./ChatMarkdown').catch(() => ({
  default: ({ children }) => <p className="whitespace-pre-wrap">{children}</p>,
})))
const headings = {
  report: 'About your report',
  education: 'General information',
  insufficient: 'Information limits',
  urgent: 'Urgent help',
  safety: 'Discuss with a healthcare professional',
}

export default function ChatAnswer({ reply, resolveCitation, onOpenCitation, onRegenerate, busy }) {
  const content = useRef(null)
  const [copyStatus, setCopyStatus] = useState('')
  const cited = reply.citations.map(resolveCitation).filter(Boolean)

  async function copyAnswer() {
    setCopyStatus('')
    try {
      const body = content.current.innerText ?? content.current.textContent
      const sources = cited.map((row) => [
        row.name, row.sourceLabel, row.page !== null ? 'Page ' + row.page : '', row.value,
        row.unit, row.reference_range, STATUS_LABELS[row.status], VERIFICATION_LABELS[row.verification?.status],
        row.reason, row.flag && 'Original report flag ' + row.flag,
        row.conflict && 'The original report flag and range comparison disagree.',
      ].filter(Boolean).join(' · '))
      await navigator.clipboard.writeText([body, ...sources].join('\n\n').trim())
      setCopyStatus('Answer copied.')
    } catch {
      setCopyStatus('Could not copy the answer.')
    }
  }

  return (
    <>
      <div ref={content}>
        <p className="scanora-chat-category">{headings[reply.kind]}</p>
        <div className="scanora-chat-markdown" lang={reply.language}>
          <Suspense fallback={<p className="whitespace-pre-wrap">{reply.answer}</p>}>
            <ChatMarkdown>{reply.answer}</ChatMarkdown>
          </Suspense>
        </div>
        {reply.coverage?.unprocessed_reports > 0 && (
          <p className="scanora-chat-note">This analysis is incomplete. {reply.coverage.unprocessed_reports} uploaded {reply.coverage.unprocessed_reports === 1 ? 'report was' : 'reports were'} unavailable.</p>
        )}
        {reply.kind === 'report' && reply.coverage?.omitted_measurements > 0 && (
          <p className="scanora-chat-note">This answer used a selection of the extracted measurements.</p>
        )}
        <p className="scanora-chat-note">Educational information only. Discuss medical decisions with a qualified healthcare professional.</p>
      </div>
      {cited.length > 0 && (
        <ul className="scanora-chat-citations" aria-label="Report sources">
          {cited.map((row) => (
            <li key={row.id}>
              <p><strong><bdi>{row.name}</bdi></strong> · <bdi>{row.sourceLabel}</bdi>{row.page !== null && ' · Page ' + row.page}</p>
              <dl>
                <div><dt>Extracted value</dt><dd><bdi>{row.value ?? 'Unavailable'}</bdi>{row.unit && <> <bdi>{row.unit}</bdi></>}</dd></div>
                <div><dt>Printed reference range</dt><dd><bdi>{row.reference_range ?? 'Unavailable'}</bdi></dd></div>
              </dl>
              <p>{STATUS_LABELS[row.status]}{row.flag && <> · Original report flag <bdi>{row.flag}</bdi></>}</p>
              <p>{VERIFICATION_LABELS[row.verification?.status] ?? 'Independent verification unavailable'}</p>
              {row.reason && <p>{row.reason}</p>}
              {row.conflict && <p>The original report flag and range comparison disagree.</p>}
              <button type="button" className="scanora-text-control scanora-focus-ring" aria-haspopup="dialog"
                aria-label={'View source for ' + row.name} onClick={(event) => onOpenCitation(event, row)}>View source</button>
            </li>
          ))}
        </ul>
      )}
      <div className="scanora-chat-actions">
        <button type="button" className="scanora-text-control scanora-focus-ring" onClick={copyAnswer}>Copy answer</button>
        {onRegenerate && <button type="button" disabled={busy} className="scanora-text-control scanora-focus-ring"
          onClick={onRegenerate}>Try another answer</button>}
        <span className="scanora-chat-note" role="status">{copyStatus}</span>
      </div>
    </>
  )
}
