import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import App from './App'

const JPEG_MAGIC = [0xff, 0xd8, 0xff, 0xe0, 0x00, 0x00, 0x00, 0x00]

function makeJpg(name) {
  return new File([new Uint8Array(JPEG_MAGIC)], name, { type: 'image/jpeg' })
}

let pendingRequests
let taskStatusResponses
let stopResponse
let deleteResponse
let chatResponse

function analysisResponse(id, summary) {
  taskStatusResponses.set(id, [
    {
      ok: true,
      json: async () => ({
        status: 'completed',
        success: true,
        analysis: {
          overall_summary: summary,
          reports: [
            {
              source_id: 'source-1',
              source_label: 'cbc.jpg',
              report_name: 'CBC',
              summary: 'Report summary',
              key_findings: [],
              important_values: [
                {
                  name: `Finding ${id}`,
                  value: '18',
                  unit: 'g/dL',
                  reference_range: '12 - 16',
                  evaluation_status: 'above_range',
                },
              ],
              simple_explanation: 'Plain explanation',
            },
          ],
        },
        analysis_id: id,
      }),
    },
  ])
  return {
    ok: true,
    status: 202,
    json: async () => ({ task_id: id, status: 'processing' }),
  }
}

function jsonResponse(data, status = 200) {
  return { ok: status < 400, status, json: async () => data }
}

function mockFetch() {
  pendingRequests = []
  taskStatusResponses = new Map()
  const reserved = new Map()
  let nextTask = 0
  let nextSession = 0
  stopResponse = () => jsonResponse({ status: 'cancelled' })
  deleteResponse = () => jsonResponse(null, 204)
  chatResponse = () => jsonResponse({ answer: 'Fixture report answer' })
  vi.stubGlobal('fetch', vi.fn(async (url, opts) => {
    switch (url) {
      case '/api/session':
        if (opts.method === 'DELETE') return deleteResponse(opts)
        return jsonResponse({ session_token: `session-${++nextSession}`, session_seconds: 3600, result_seconds: 1800 }, 201)
      case '/api/privacy':
        return jsonResponse({ session_seconds: 5400, result_seconds: 1200 })
      case '/api/analyze/reserve':
        return jsonResponse({ task_id: `reserved-${++nextTask}`, status: 'queued' }, 201)
      case '/api/analyze/status': {
        const { task_id } = JSON.parse(opts.body)
        const responses = taskStatusResponses.get(reserved.get(task_id)) || []
        return responses.shift() || jsonResponse({ detail: 'Task not found' }, 404)
      }
      case '/api/analyze/cancel':
        return stopResponse(opts)
      case '/api/analyze/delete':
        return jsonResponse(null, 204)
      case '/api/chat': {
        const response = await chatResponse(opts)
        const { analysis_id, generation_id } = JSON.parse(opts.body)
        return { ...response, json: async () => {
          const data = await response.json()
          return response.ok ? { version: 2, analysis_version: analysis_id, generation_id,
            kind: 'education', language: 'en', citations: [], ...data } : data
        } }
      }
      case '/api/chat/cancel':
        return jsonResponse(null, 204)
      case '/api/analyze':
        return new Promise((resolve, reject) => {
          pendingRequests.push({
            url, opts, reject,
            resolve: (response) => resolve({
              ...response,
              json: async () => {
                const data = await response.json()
                const taskId = opts.headers['X-Scanora-Task']
                reserved.set(taskId, data?.task_id)
                return data?.task_id ? { ...data, task_id: taskId } : data
              },
            }),
          })
          opts.signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        })
      default:
        throw new Error(`Unexpected request ${url}`)
    }
  }))
}

function fileInput(container) {
  return container.querySelector('input[type="file"]')
}

async function addFile(container, name) {
  fireEvent.change(fileInput(container), { target: { files: [makeJpg(name)] } })
  await screen.findByText(name)
}

async function clickAnalyze() {
  const nextUpload = pendingRequests.length + 1
  fireEvent.click(screen.getByRole('button', { name: /^(analyze [0-9]+ reports?|retry analysis)$/i }))
  await waitFor(() => expect(pendingRequests).toHaveLength(nextUpload))
}

function askReportQuestion() {
  const composer = screen.getByRole('textbox')
  fireEvent.change(composer, { target: { value: 'What does this report say?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send question' }))
}

async function expectSessionStatus(message) {
  await waitFor(() => {
    expect(screen.getByRole('status', { name: 'Session status' }).textContent.trim()).toMatch(message)
  })
}

function openClearSession() {
  fireEvent.click(screen.getByRole('button', { name: 'Clear Session' }))
  return within(screen.getByRole('dialog', { name: 'Clear this session?' }))
}

function attachFromChat(container, files) {
  const fileInputs = container.querySelectorAll('input[type="file"]')
  fireEvent.change(fileInputs[fileInputs.length - 1], { target: { files } })
}

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  mockFetch()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('upload landing page', () => {
  it('gives the empty workspace a single file action and keeps the processing disclosure visible', () => {
    const { container } = render(<App />)
    const main = screen.getByRole('main')
    const workspace = within(screen.getByRole('region', { name: 'Upload your reports' }))
    expect(main.contains(screen.getByRole('heading', { level: 1, name: 'Understand your medical reports.' }))).toBe(true)
    expect(screen.getByRole('link', { name: 'Scanora home' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Skip to main content' })).toBeTruthy()
    expect(workspace.getByText(/Drag and drop reports here/)).toBeTruthy()
    expect(workspace.getByText(/Up to 10 files, 10 MB per file and 30 MB total/)).toBeTruthy()
    expect(workspace.getByText(/Google Gemini for processing/)).toBeTruthy()
    expect(workspace.queryByRole('button', { name: /analyze/i })).toBeNull()
    expect(screen.getByRole('button', { name: 'Privacy & safety' })).toBeTruthy()
    const native = container.querySelector('input[type="file"]')
    const openPicker = vi.spyOn(native, 'click')
    fireEvent.click(workspace.getByRole('button', { name: 'Choose files' }))
    expect(openPicker).toHaveBeenCalledTimes(1)
    expect(native.multiple).toBe(true)
    expect(native.accept).toContain('application/pdf')
  })

  it('adds valid dropped files, reports an invalid type and supports removal with focus recovery', async () => {
    const { container } = render(<App />)
    const longName = `Synthetic${'LongReportName'.repeat(14)}.jpg`
    const zone = container.querySelector('.scanora-dropzone')
    const transfer = { types: ['Files'], files: [makeJpg(longName), makeJpg('second.jpg')] }
    fireEvent.dragEnter(zone, { dataTransfer: transfer })
    expect(screen.getByText('Drop your reports to add them')).toBeTruthy()
    fireEvent.drop(zone, { dataTransfer: transfer })
    await screen.findByText(longName)
    const selection = screen.getByRole('status', { name: 'File selection' })
    expect(selection.textContent).toBe('2 files added. 2 selected.')
    const invalid = new File(['synthetic'], 'notes.txt', { type: 'text/plain' })
    fireEvent.change(fileInput(container), { target: { files: [invalid] } })
    await screen.findByText(/Text files are not supported/)
    expect(screen.getByRole('alert', { name: 'File validation' }).textContent).toContain('Text files are not supported')
    expect(selection.textContent).toBe('')
    const remove = screen.getByRole('button', { name: `Remove ${longName}` })
    remove.focus()
    fireEvent.click(remove)
    expect(screen.queryByText(longName)).toBeNull()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Remove second.jpg' }))
    expect(selection.textContent).toContain('1 file selected')
    fireEvent.click(screen.getByRole('button', { name: 'Clear files' }))
    expect(screen.queryByText('second.jpg')).toBeNull()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Choose files' }))
  })

  it('waits for a newly picked report before allowing analysis of the full selection', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    const second = makeJpg('second.jpg')
    let readSignature
    vi.spyOn(second, 'slice').mockReturnValue({
      arrayBuffer: () => new Promise((resolve) => { readSignature = resolve }),
    })
    fireEvent.change(fileInput(container), { target: { files: [second] } })
    expect(screen.getByRole('button', { name: /Checking files/ }).disabled).toBe(true)
    expect(screen.getByRole('button', { name: 'Remove first.jpg' }).disabled).toBe(true)
    await waitFor(() => expect(readSignature).toBeTypeOf('function'))
    await act(async () => readSignature(new Uint8Array(JPEG_MAGIC).buffer))
    await clickAnalyze()
    expect(pendingRequests[0].opts.body.getAll('files').map((file) => file.name)).toEqual(['first.jpg', 'second.jpg'])
  })
})

describe('medical disclaimer modal', () => {
  it('shows actual retention and closes with the confirmation button', async () => {
    render(<App />)

    const opener = screen.getByRole('button', { name: 'Privacy & safety' })
    opener.focus()
    fireEvent.click(opener)

    const dialog = screen.getByRole('dialog')
    expect(dialog.contains(document.activeElement)).toBe(true)
    expect(document.activeElement).toBe(within(dialog).getByRole('button', { name: 'Close' }))
    expect(
      screen.getByRole('heading', {
        name: 'Privacy and medical limitations',
      }),
    ).toBeTruthy()
    expect(screen.getByText(/AI may misread report values/)).toBeTruthy()
    expect(await screen.findByText(/up to 20 minutes, within a session of up to 90 minutes/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(dialog.open).toBe(false)
    expect(document.activeElement).toBe(opener)
  })

  it('closes on Escape or when the backdrop is clicked', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Privacy & safety' }))

    const dialog = screen.getByRole('dialog')
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(dialog.open).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: 'Privacy & safety' }))
    const reopenedDialog = screen.getByRole('dialog')
    fireEvent.click(reopenedDialog)
    expect(reopenedDialog.open).toBe(false)
  })

  it('keeps the disclaimer available from completed results', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-disclaimer', 'Summary'))
    await screen.findByRole('heading', { name: 'Report results' })

    fireEvent.click(screen.getByRole('button', { name: 'Medical Disclaimer' }))

    const dialog = screen.getByRole('dialog')
    expect(dialog.open).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(dialog.open).toBe(false)
  })

  it('restores focus to the results heading when analysis completes with privacy open', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    fireEvent.click(screen.getByRole('button', { name: 'How your reports are handled' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Privacy and medical limitations' }))
    pendingRequests[0].resolve(analysisResponse('id-dialog-result', 'Summary'))
    const heading = await screen.findByText('Report results')
    fireEvent.click(dialog.getByRole('button', { name: 'Close' }))
    expect(document.activeElement).toBe(heading)
  })
})

describe('analysis concurrency guards', () => {
  it('blocks add/remove/clear while analysis is in flight', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()

    // Loading state is active.
    expect(screen.getByRole('button', { name: 'Stop analysis' }).disabled).toBe(false)

    // The progress workspace keeps the submitted filenames available without attachment controls.
    fireEvent.click(screen.getByText('View selected reports'))
    expect(screen.getByText('cbc.jpg')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Add reports' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Clear files' })).toBeNull()

    // The in-flight request still completes normally.
    pendingRequests[0].resolve(analysisResponse('id-1', 'Summary One'))
    await screen.findByRole('heading', { name: 'Report results' })
    await screen.findByText(/Finding id-1/)
    expect(screen.queryByRole('button', { name: 'Privacy & safety' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Clear Session' })).toBeTruthy()
  })

  it('aborts the request on unmount and ignores the late success', async () => {
    const first = render(<App />)
    await addFile(first.container, 'cbc.jpg')
    await clickAnalyze()

    const signal = pendingRequests[0].opts.signal
    first.unmount()
    expect(signal.aborted).toBe(true)

    // Late success after reset must not resurrect anything.
    pendingRequests[0].resolve(analysisResponse('id-late', 'Late Summary'))
    await new Promise((resolve) => setTimeout(resolve, 20))

    const second = render(<App />)
    expect(second.container.querySelector('input[type="file"]')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Choose files' }).disabled).toBe(false)
    expect(
      screen.queryByRole('heading', { name: 'Report results' }),
    ).toBeNull()
    expect(screen.queryByText('Late Summary')).toBeNull()

    // The app is not stuck: a fresh analysis works.
    await addFile(second.container, 'fresh.jpg')
    await clickAnalyze()
    pendingRequests[1].resolve(analysisResponse('id-fresh', 'Fresh Summary'))
    await screen.findByText(/Finding id-fresh/)
  })

  it('ignores a late error after unmount', async () => {
    const first = render(<App />)
    await addFile(first.container, 'cbc.jpg')
    await clickAnalyze()
    first.unmount()

    pendingRequests[0].reject(new Error('network down'))
    await new Promise((resolve) => setTimeout(resolve, 20))

    render(<App />)
    expect(screen.queryByText(/could not reach the server/i)).toBeNull()
    expect(screen.getByRole('button', { name: 'Choose files' }).disabled).toBe(false)
  })

  it('an error does not stick: the next analysis can succeed', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve({ ok: false, status: 500, json: async () => ({}) })
    await screen.findByRole('alert', { name: 'Analysis error' })

    // Retry with a fresh run: previous failure cannot overwrite it.
    await clickAnalyze()
    pendingRequests[1].resolve(analysisResponse('id-2', 'Recovered Summary'))
    await screen.findByText(/Finding id-2/)
    expect(screen.queryByRole('alert', { name: 'Analysis error' })).toBeNull()
  })

  it('a new analysis after start-over shows only the latest results', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-a', 'Summary Alpha'))
    await screen.findByText(/Finding id-a/)

    fireEvent.click(openClearSession().getByRole('button', { name: 'Clear Session' }))
    await expectSessionStatus(/^Session cleared\.$/)
    await addFile(container, 'second.jpg')
    await clickAnalyze()
    pendingRequests[1].resolve(analysisResponse('id-b', 'Summary Beta'))
    await screen.findByText(/Finding id-b/)
    expect(screen.queryByText('Finding id-a')).toBeNull()
  })

  it('stages a new file and preserves the result and chat when replacement is cancelled', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-attach', 'Original Summary'))
    await screen.findByText(/Finding id-attach/)
    askReportQuestion()
    await screen.findByText('Fixture report answer')
    const chatRequest = fetch.mock.calls.find(([url]) => url === '/api/chat')[1]
    expect(chatRequest.headers).toMatchObject({ Authorization: 'Bearer session-1' })
    expect(JSON.parse(chatRequest.body)).toMatchObject({
      analysis_id: 'id-attach', messages: [], message: 'What does this report say?', version: 2,
      generation_id: expect.any(String),
    })
    attachFromChat(container, [makeJpg('second.jpg')])

    await screen.findByText('second.jpg')
    expect(screen.getByText(/Selected files \(1\)/)).toBeTruthy()
    expect(screen.getByText(/Finding id-attach/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Review replacement' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Replace this analysis?' }))
    expect(dialog.getByText(/only the newly selected files/)).toBeTruthy()
    expect(document.activeElement).toBe(dialog.getByRole('button', { name: 'Cancel' }))
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByText(/Finding id-attach/)).toBeTruthy()
    expect(screen.getByText('Fixture report answer')).toBeTruthy()
    expect(screen.getByText('second.jpg')).toBeTruthy()
    expect(fetch.mock.calls.some(([, opts]) => opts.method === 'DELETE')).toBe(false)
    expect(sessionStorage.length).toBe(0)
    expect(localStorage.length).toBe(0)

    fireEvent.click(screen.getByRole('button', { name: 'Review replacement' }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Replace Analysis' }))
    await waitFor(() => expect(pendingRequests).toHaveLength(2))
    expect(fetch).toHaveBeenCalledWith('/api/session', expect.objectContaining({
      method: 'DELETE', headers: { Authorization: 'Bearer session-1' },
    }))
    expect(pendingRequests[1].opts.headers.Authorization).toBe('Bearer session-2')
    expect(pendingRequests[1].opts.body.getAll('files').map((file) => file.name)).toEqual(['second.jpg'])
    pendingRequests[1].resolve(analysisResponse('id-replace', 'Replacement Summary'))
    await screen.findByText(/Finding id-replace/)
    expect(screen.queryByText('Fixture report answer')).toBeNull()
  })

  it('keeps results and existing valid attachments when a new file fails validation', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-invalid-attach', 'Original Summary'))
    await screen.findByText(/Finding id-invalid-attach/)
    attachFromChat(container, [makeJpg('staged.jpg')])
    await screen.findByText('staged.jpg')
    attachFromChat(container, [new File(['not a report'], 'notes.docx', {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    })])

    await screen.findByText(/Word documents are not supported/)
    expect(screen.getByText(/Finding id-invalid-attach/)).toBeTruthy()
    expect(screen.getByText('staged.jpg')).toBeTruthy()
    expect(screen.getByText(/Selected files \(1\)/)).toBeTruthy()
  })

  it('restores focus after removing the last staged file while chat is sending', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-pending-chat', 'Summary'))
    const heading = await screen.findByRole('heading', { level: 1, name: 'Report results' })
    attachFromChat(container, [makeJpg('staged.jpg')])
    await screen.findByText('staged.jpg')
    let reply
    chatResponse = () => new Promise((resolve) => { reply = resolve })
    askReportQuestion()
    expect(screen.getByRole('button', { name: 'Attach more reports' }).disabled).toBe(true)
    const remove = screen.getByRole('button', { name: 'Remove staged.jpg' })
    remove.focus()
    fireEvent.click(remove)
    expect(document.activeElement).toBe(heading)
    await act(async () => reply(jsonResponse({ answer: 'Fixture report answer' })))
  })

  it('preserves the current analysis when session deletion cannot be confirmed', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-retain', 'Original Summary'))
    await screen.findByText(/Finding id-retain/)
    deleteResponse = () => jsonResponse(null, 503)
    fireEvent.click(openClearSession().getByRole('button', { name: 'Clear Session' }))
    await screen.findByText(/could not confirm session deletion/)
    expect(screen.getByText(/Finding id-retain/)).toBeTruthy()
  })

  it('recovers from a revoked or expired session on the next attempt', async () => {
    const { container } = render(<App />)
    await addFile(container, 'first.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(jsonResponse(null, 401))
    await expectSessionStatus(/Your Scanora session has expired/)
    expect(screen.getByText('first.jpg')).toBeTruthy()
    await clickAnalyze()
    expect(pendingRequests[1].opts.headers.Authorization).toBe('Bearer session-2')
    pendingRequests[1].resolve(analysisResponse('id-after-expiry', 'New Summary'))
    await screen.findByText(/Finding id-after-expiry/)
  })
})

describe('analysis loading state', () => {
  it('polls the task until the server returns the completed analysis', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    const submission = analysisResponse('id-poll', 'Polled Summary')
    const completed = taskStatusResponses.get('id-poll')[0]
    taskStatusResponses.set('id-poll', [
      { ok: true, json: async () => ({ status: 'processing' }) },
      completed,
    ])

    await clickAnalyze()
    pendingRequests[0].resolve(submission)
    expect(screen.getByRole('status', { name: 'Analysis status' })).toBeTruthy()
    await screen.findByText(/Finding id-poll/, {}, { timeout: 3000 })
    expect(
      fetch.mock.calls.filter(([url]) =>
        url === '/api/analyze/status',
      ),
    ).toHaveLength(2)
  })

  it('shows the safe error returned by a failed analysis task', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    const submission = analysisResponse('id-failed', 'Unused Summary')
    taskStatusResponses.set('id-failed', [
      {
        ok: true,
        json: async () => ({
          status: 'failed',
          error: 'The analysis service is temporarily unavailable.',
        }),
      },
    ])

    await clickAnalyze()
    pendingRequests[0].resolve(submission)
    expect(
      await screen.findByText('The analysis service is temporarily unavailable.'),
    ).toBeTruthy()
  })

  it('shows a status endpoint error and ends loading', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    const submission = analysisResponse('id-expired-task', 'Unused Summary')
    taskStatusResponses.set('id-expired-task', [
      {
        ok: false,
        status: 404,
        json: async () => ({ detail: 'Task not found' }),
      },
    ])

    await clickAnalyze()
    pendingRequests[0].resolve(submission)

    expect(await screen.findByText('Task not found')).toBeTruthy()
    expect(screen.queryByRole('status', { name: 'Analysis status' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Report results' })).toBeNull()
  })

  it('shows staged loading while the analysis runs', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()

    const heading = screen.getByRole('heading', { name: 'Analyzing your reports' })
    expect(document.activeElement).toBe(heading)
    expect(screen.getByText('1 report selected')).toBeTruthy()
    expect(screen.getByRole('status', { name: 'Analysis status' }).textContent).toContain('Uploading your reports')
    expect(screen.getByRole('button', { name: 'Clear Session' })).toBeTruthy()
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.getByRole('button', { name: 'Stop analysis' })).toBeTruthy()

    pendingRequests[0].resolve(analysisResponse('id-1', 'Summary One'))
    await screen.findByRole('heading', { name: 'Report results' })
    expect(screen.getByRole('button', { name: 'Medical Disclaimer' })).toBeTruthy()
    expect(screen.queryByText('Designed by')).toBeNull()
    expect(screen.queryByText('Not a substitute for professional medical evaluation')).toBeNull()
  })

  it('hides loading when the analysis succeeds', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    expect(screen.getByRole('status', { name: 'Analysis status' })).toBeTruthy()

    pendingRequests[0].resolve(analysisResponse('id-1', 'Summary One'))
    await screen.findByText(/Finding id-1/)
    expect(screen.queryByRole('status', { name: 'Analysis status' })).toBeNull()
  })

  it('hides loading when the analysis fails', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    expect(screen.getByRole('status', { name: 'Analysis status' })).toBeTruthy()

    pendingRequests[0].resolve({ ok: false, status: 500, json: async () => ({}) })
    await screen.findByRole('alert', { name: 'Analysis error' })
    expect(screen.queryByRole('status', { name: 'Analysis status' })).toBeNull()
  })

  it('cancellation leaves no stale loading state behind', async () => {
    const first = render(<App />)
    await addFile(first.container, 'cbc.jpg')
    await clickAnalyze()
    expect(screen.getByRole('status', { name: 'Analysis status' })).toBeTruthy()
    first.unmount()

    render(<App />)
    expect(screen.queryByRole('status', { name: 'Analysis status' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Choose files' }).disabled).toBe(false)
  })

  it('requests server cancellation, ignores later upload completion, and permits a new run', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    const upload = pendingRequests[0]

    fireEvent.click(screen.getByRole('button', { name: 'Stop analysis' }))
    expect(upload.opts.signal.aborted).toBe(true)
    expect(fetch).toHaveBeenCalledWith('/api/analyze/cancel', expect.objectContaining({
      body: JSON.stringify({ task_id: upload.opts.headers['X-Scanora-Task'] }),
      headers: expect.objectContaining({ Authorization: 'Bearer session-1' }),
    }))
    await expectSessionStatus(/Analysis cancelled. Gemini may still process/)
    expect(screen.getByRole('button', { name: 'Analyze 1 report' })).toBeTruthy()

    await clickAnalyze()
    upload.resolve(analysisResponse('id-stale-stop', 'Old Summary'))
    pendingRequests[1].resolve(analysisResponse('id-after-stop', 'New Summary'))
    await screen.findByText(/Finding id-after-stop/)
    expect(screen.queryByText(/Finding id-stale-stop/)).toBeNull()
  })

  it('shows cancellation pending until the backend acknowledges it', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    let reply
    stopResponse = () => new Promise((resolve) => { reply = resolve })
    fireEvent.click(screen.getByRole('button', { name: 'Stop analysis' }))
    expect(screen.getByRole('status', { name: 'Session status' }).textContent).toContain('Requesting cancellation')
    expect(screen.queryByText(/Analysis cancelled/)).toBeNull()
    await act(async () => reply(jsonResponse({ status: 'completed' })))
    await expectSessionStatus(/finished before cancellation/)
    expect(screen.queryByRole('heading', { name: 'Report results' })).toBeNull()
  })

  it('offers a retry if the network fails during cancellation', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    stopResponse = () => { throw new TypeError('network down') }
    fireEvent.click(screen.getByRole('button', { name: 'Stop analysis' }))
    await screen.findByText(/could not confirm cancellation/)
    stopResponse = () => jsonResponse({ status: 'cancelled' })
    fireEvent.click(screen.getByRole('button', { name: 'Retry stop' }))
    await expectSessionStatus(/Analysis cancelled/)
  })

  it('a stale response cannot resurrect loading or results', async () => {
    const first = render(<App />)
    await addFile(first.container, 'cbc.jpg')
    await clickAnalyze()
    first.unmount()

    pendingRequests[0].resolve(analysisResponse('id-late', 'Late Summary'))
    await new Promise((resolve) => setTimeout(resolve, 20))

    const second = render(<App />)
    expect(second.container.querySelector('input[type="file"]')).toBeTruthy()
    expect(screen.queryByRole('status', { name: 'Analysis status' })).toBeNull()
    expect(
      screen.queryByRole('heading', { name: 'Report results' }),
    ).toBeNull()
    expect(screen.queryByText('Late Summary')).toBeNull()
  })
})

describe('busy file controls and focus management', () => {
  it('keeps submitted files visible in progress and brings back file controls on recovery', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()

    fireEvent.click(screen.getByText('View selected reports'))
    expect(screen.getByText('cbc.jpg')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Remove cbc.jpg' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Add reports' })).toBeNull()
    expect(screen.getByRole('status', { name: 'Analysis status' }).textContent).toContain('Uploading')
    pendingRequests[0].resolve(jsonResponse({}, 503))
    const error = await screen.findByRole('alert', { name: 'Analysis error' })
    expect(document.activeElement).toBe(error)
    expect(screen.getByRole('button', { name: 'Retry analysis' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Remove cbc.jpg' })).toBeTruthy()
  })

  it('moves focus to the results heading on success', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-1', 'Summary One'))
    await screen.findByRole('heading', { name: 'Report results' })
    expect(document.activeElement?.textContent).toMatch(/report results/i)
  })

  it('moves focus to the upload heading on start over', async () => {
    const { container } = render(<App />)
    await addFile(container, 'cbc.jpg')
    await clickAnalyze()
    pendingRequests[0].resolve(analysisResponse('id-1', 'Summary One'))
    await screen.findByRole('heading', { name: 'Report results' })

    fireEvent.click(openClearSession().getByRole('button', { name: 'Clear Session' }))
    await expectSessionStatus(/^Session cleared\.$/)
    expect(document.activeElement?.textContent).toMatch(/understand your medical reports/i)
  })
})
