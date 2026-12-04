import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { act } from 'react'
import ReportChat from './ReportChat'
import { CHAT_EXPIRED_DETAIL } from '../errors'

let pendingRequests

function mockFetch() {
  pendingRequests = []
  vi.stubGlobal(
    'fetch',
    vi.fn(
      (url, opts) =>
        new Promise((resolve, reject) => {
          pendingRequests.push({ url, opts, reject, resolve(response) {
            resolve({ ...response, json: async () => {
              const data = await response.json()
              if (!response.ok || data.version) return data
              const request = JSON.parse(opts.body)
              return { version: 2, analysis_version: request.analysis_id, generation_id: request.generation_id,
                kind: 'education', language: 'en', citations: [], ...data }
            } })
          } })
          opts?.signal?.addEventListener('abort', () => {
            const err = new Error('The operation was aborted.')
            err.name = 'AbortError'
            reject(err)
          })
        }),
    ),
  )
}

function answerResponse(answer) {
  return { ok: true, json: async () => ({ answer }) }
}

async function sendMessage(text) {
  fireEvent.change(
    screen.getByPlaceholderText(/follow-up question/i),
    { target: { value: text } },
  )
  fireEvent.click(screen.getByRole('button', { name: 'Send question' }))
  await screen.findByText(text)
}

beforeEach(() => {
  sessionStorage.clear()
  mockFetch()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('chat send concurrency', () => {
  it('does not append another user message when regenerating an answer', async () => {
    render(<ReportChat analysisId="a1" />)
    await sendMessage('Repeatable question')
    pendingRequests[0].resolve(answerResponse('First answer'))
    await screen.findByText('First answer')
    fireEvent.click(screen.getByRole('button', { name: 'Try another answer' }))
    expect(screen.getAllByText('Repeatable question')).toHaveLength(1)
    const request = JSON.parse(fetch.mock.calls[1][1].body)
    expect(request.messages).toEqual([])
    expect(request.generation_id).not.toBe(JSON.parse(fetch.mock.calls[0][1].body).generation_id)
    pendingRequests[1].resolve(answerResponse('Updated answer'))
    await screen.findByText('Updated answer')
    expect(screen.queryByText('First answer')).toBeNull()
  })

  it('does not submit Enter during IME composition', () => {
    render(<ReportChat analysisId="a1" />)
    const box = screen.getByRole('textbox')
    fireEvent.change(box, { target: { value: 'रिपोर्ट का मतलब' } })
    fireEvent.keyDown(box, { key: 'Enter', isComposing: true })
    expect(fetch).not.toHaveBeenCalled()
  })

  it('keeps the explicit stop live before retrying', async () => {
    render(<ReportChat analysisId="a1" sessionToken="fixture-session" />)
    await sendMessage('Stop with acknowledgement')
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
    expect(pendingRequests[1].url).toBe('/api/chat/cancel')
    expect(screen.getByRole('button', { name: 'Try again' }).disabled).toBe(true)
    pendingRequests[1].resolve({ ok: true })
    await screen.findByText('Stopped in Scanora.')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(pendingRequests[1].opts.signal.aborted).toBe(false)
    expect(pendingRequests[2].url).toBe('/api/chat')
  })

  it('shows the answer on success (existing flow still works)', async () => {
    render(<ReportChat analysisId="a1" />)
    await sendMessage('What is this?')
    pendingRequests[0].resolve(answerResponse('It is explained.'))
    await screen.findByText('It is explained.')
    await sendMessage('Can you simplify that?')
    expect(JSON.parse(pendingRequests[1].opts.body).messages).toEqual([{ role: 'user', content: 'What is this?' }])
    pendingRequests[1].resolve(answerResponse('Here is a simpler explanation.'))
    await screen.findByText('Here is a simpler explanation.')
    expect(screen.getAllByText(/Educational information only/)).toHaveLength(1)
  })

  it('a late response after reset cannot update the chat', async () => {
    const first = render(<ReportChat analysisId="a1" />)
    await sendMessage('First question')

    const signal = fetch.mock.calls[0][1].signal
    expect(JSON.parse(fetch.mock.calls[0][1].body).analysis_id).toBe('a1')

    // Reset (identity gone): the in-flight send is cancelled.
    first.unmount()
    expect(signal.aborted).toBe(true)

    // The late answer from the previous analysis resolves afterwards.
    await act(async () => {
      pendingRequests[0].resolve(answerResponse('STALE ANSWER'))
    })

    // A new chat for the current analysis is unaffected.
    render(<ReportChat analysisId="a2" />)
    expect(screen.queryByText('STALE ANSWER')).toBeNull()
    expect(screen.queryByText('First question')).toBeNull()

    await sendMessage('Second question')
    pendingRequests[1].resolve(answerResponse('FRESH ANSWER'))
    await screen.findByText('FRESH ANSWER')
    expect(screen.queryByText('STALE ANSWER')).toBeNull()
  })

  it('a late error after reset does not surface', async () => {
    const first = render(<ReportChat analysisId="a1" />)
    await sendMessage('First question')
    first.unmount()

    await act(async () => {
      pendingRequests[0].reject(new Error('network down'))
    })

    render(<ReportChat analysisId="a2" />)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText('First question')).toBeNull()
  })

  it('a failed send can still be retried (not stuck)', async () => {
    render(<ReportChat analysisId="a1" />)
    await sendMessage('Retry me')
    pendingRequests[0].reject(new Error('network down'))
    await screen.findByRole('alert')

    fireEvent.click(screen.getByRole('button', { name: /try again/i }))
    const retryPayload = JSON.parse(fetch.mock.calls[1][1].body)
    expect(retryPayload.message).toBe('Retry me')
    expect(retryPayload.messages).toEqual([])
    pendingRequests[1].resolve(answerResponse('Recovered answer'))
    await screen.findByText('Recovered answer')
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('treats a successful response with a blank answer as a retryable failure', async () => {
    render(<ReportChat analysisId="a1" />)
    await sendMessage('Try again after malformed response')
    pendingRequests[0].resolve(answerResponse('  '))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('button', { name: /try again/i })).toBeTruthy()
    expect(screen.queryByText('  ')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /try again/i }))
    expect(JSON.parse(fetch.mock.calls[1][1].body).messages).toEqual([])
    pendingRequests[1].resolve(answerResponse('Valid answer'))
    await screen.findByText('Valid answer')
  })

  it('stops an in-flight chat request and keeps the question available to retry', async () => {
    render(<ReportChat analysisId="a1" />)
    await sendMessage('Stop this question')

    fireEvent.click(screen.getByRole('button', { name: 'Stop' }))

    expect(fetch.mock.calls[0][1].signal.aborted).toBe(true)
    expect(screen.getByText('This question was stopped before an answer arrived.')).toBeTruthy()
    expect(screen.getByRole('button', { name: /try again/i })).toBeTruthy()
    pendingRequests[0].resolve(answerResponse('Late answer'))
    expect(screen.queryByText('Late answer')).toBeNull()
  })
})

describe('composer prefill, expiry, and hints', () => {
  function composer() {
    return screen.getByPlaceholderText(/follow-up question/i)
  }

  it('preserves a typed draft when ask-about-this arrives', () => {
    const { rerender } = render(<ReportChat analysisId="a1" prefillRequest={null} />)
    fireEvent.change(composer(), { target: { value: 'My own question' } })
    rerender(
      <ReportChat
        analysisId="a1"
        prefillRequest={{ text: 'Prefilled question?', nonce: 1 }}
      />,
    )
    expect(composer().value).toBe('My own question')
    expect(document.activeElement).toBe(composer())
    expect(fetch).not.toHaveBeenCalled()
  })

  it('still prefills an empty composer', () => {
    const { rerender } = render(<ReportChat analysisId="a1" prefillRequest={null} />)
    rerender(
      <ReportChat
        analysisId="a1"
        prefillRequest={{ text: 'Prefilled question?', nonce: 1 }}
      />,
    )
    expect(composer().value).toBe('Prefilled question?')
  })

  it('shows finding-specific suggested questions that only fill the composer', () => {
    render(
      <ReportChat
        analysisId="a1"
        prefillRequest={{
          text: 'Can you explain my RBC result?',
          finding: {
            name: 'RBC',
            value: '4.17',
            unit: 'million/cmm',
            reference_range: '4.7 - 6.2',
            evaluation_status: 'below_range',
          },
          nonce: 1,
        }}
      />,
    )

    expect(screen.getByRole('button', { name: 'What is RBC?' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Why might my RBC be low?' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Why might my RBC be low?' }))
    expect(composer().value).toBe(
      'About my RBC result; value 4.17 million/cmm; reference range 4.7 - 6.2: Why might my RBC be low?',
    )
    expect(fetch).not.toHaveBeenCalled()
  })

  it('disables the composer with guidance when the analysis expired', async () => {
    render(<ReportChat analysisId="a1" />)
    await sendMessage('Hello?')
    pendingRequests[0].resolve({
      ok: false,
      status: 400,
      json: async () => ({ detail: CHAT_EXPIRED_DETAIL }),
    })
    await screen.findByText('This analysis has expired. Analyze your reports again to keep asking questions.')
    expect(composer().disabled).toBe(true)
    expect(screen.getByRole('button', { name: 'Send question' }).disabled).toBe(true)
    expect(screen.queryByRole('button', { name: /try again/i })).toBeNull()
  })

  it('shows the Enter-to-send hint associated with the composer', () => {
    render(<ReportChat analysisId="a1" />)
    expect(screen.getByText(/press enter to send/i)).toBeTruthy()
    expect(composer().getAttribute('aria-describedby')).toBe('report-chat-hint')
  })

  it('limits the composer to the backend message length', () => {
    render(<ReportChat analysisId="a1" />)
    expect(composer().maxLength).toBe(2000)
  })
})
