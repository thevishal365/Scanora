import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import AnalysisResultView from './components/AnalysisResultView'
import AnalysisProgress from './components/AnalysisProgress'
import ImagePreviewList from './components/ImagePreviewList'
import ScanoraDialog from './components/ScanoraDialog'
import { clearLegacyScanoraStorage } from './chatStorage'
import ScanoraBrand from './components/ScanoraBrand'
import UploadArea from './components/UploadArea'
import { messageFromResponse } from './errors'
import { sessionFetch, taskAction } from './api'
import { formatFileSize, splitReportFiles } from './reportFiles'
import { canMutateFiles, createRunScope } from './runScope'
import { APP_ACTIONS, APP_STATES, appStateReducer } from './appState'

const FILE_INPUT_ID = 'report-images'
const FILE_ERROR_ID = 'report-images-error'
const SESSION_EXPIRED = 'Your Scanora session has expired. Start a new analysis to continue.'
const ANALYSIS_ERROR = 'Your reports could not be analyzed. Please try again.'

class AnalysisIssue extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

function waitForNextPoll(signal) {
  return new Promise((resolve) => {
    if (signal.aborted) {
      resolve()
      return
    }
    const finish = () => {
      clearTimeout(timer)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    const timer = setTimeout(finish, 1000)
    signal.addEventListener('abort', finish, { once: true })
  })
}

function retentionLabel(seconds) {
  if (seconds === 3600) return '1 hour'
  if (seconds === 60) return '1 minute'
  if (seconds === 1) return '1 second'
  if (seconds % 3600 === 0) return `${seconds / 3600} hours`
  if (seconds % 60 === 0) return `${seconds / 60} minutes`
  return `${seconds} seconds`
}

async function readResponse(response, fallback) {
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new AnalysisIssue(messageFromResponse(response, data, fallback), response.status)
  }
  return data
}

function App() {
  const [selectedItems, setSelectedItems] = useState([])
  const [submittedFiles, setSubmittedFiles] = useState([])
  const [phase, setPhase] = useState('starting')
  const [progress, setProgress] = useState(null)
  const [retrySource, setRetrySource] = useState(null)
  const [fileAnnouncement, setFileAnnouncement] = useState('')
  const [isCheckingFiles, setIsCheckingFiles] = useState(false)
  const [showDisclaimerModal, setShowDisclaimerModal] = useState(false)
  const [privacy, setPrivacy] = useState(null)
  const [confirmation, setConfirmation] = useState(null)
  const [isResetting, setIsResetting] = useState(false)
  const [fileErrors, setFileErrors] = useState([])
  const [errorMessage, setErrorMessage] = useState('')
  const [notice, setNotice] = useState(null)
  const [appState, dispatch] = useReducer(appStateReducer, APP_STATES.IDLE)
  const [result, setResult] = useState(null)
  const [session, setSession] = useState(null)
  const sessionRef = useRef(null)
  const runScope = useRef(null)
  const activeRun = useRef(null)
  const cancellation = useRef(null)
  const fileItems = useRef([])
  const fileGeneration = useRef(0)
  const fileQueue = useRef(Promise.resolve())
  const remainingFileChecks = useRef(0)
  const resetPending = useRef(false)
  const analysisErrorRef = useRef(null)
  const confirmationOpener = useRef(null)
  const disclaimerOpener = useRef(null)
  const shouldFocusUploadRef = useRef(false)
  if (runScope.current === null) {
    runScope.current = createRunScope()
  }
  const isAnalyzing = appState === APP_STATES.ANALYZING

  const resetLocal = useCallback((keepFiles = false) => {
    runScope.current.cancel()
    clearLegacyScanoraStorage()
    activeRun.current = null
    cancellation.current = null
    fileGeneration.current += 1
    sessionRef.current = null
    setSession(null)
    setResult(null)
    setRetrySource(null)
    setProgress(null)
    setSubmittedFiles([])
    setFileAnnouncement('')
    if (!keepFiles) {
      fileItems.current = []
      setSelectedItems([])
    }
    setFileErrors([])
    setErrorMessage('')
    setNotice(null)
    shouldFocusUploadRef.current = true
    dispatch({ type: APP_ACTIONS.RESET_SCAN })
  }, [])

  const expireSession = useCallback(() => {
    resetLocal(true)
    setNotice({ kind: 'info', text: SESSION_EXPIRED })
  }, [resetLocal])

  const expireResult = useCallback(() => {
    if (activeRun.current?.retry) {
      runScope.current.cancel()
      activeRun.current = null
    }
    setResult(null)
    setRetrySource(null)
    setProgress(null)
    setSubmittedFiles([])
    setNotice({ kind: 'info', text: 'Your previous analysis has expired. Please analyze your reports again.' })
    shouldFocusUploadRef.current = true
    dispatch({ type: APP_ACTIONS.RESET_SCAN })
  }, [])

  useEffect(() => {
    clearLegacyScanoraStorage()
    return () => {
      runScope.current.cancel()
      activeRun.current = null
      fileGeneration.current += 1
    }
  }, [])

  useEffect(() => {
    const expiresAt = Math.min(session?.expiresAt ?? Infinity, result?.expiresAt ?? Infinity)
    if (!Number.isFinite(expiresAt)) return
    const timer = setTimeout(() => {
      if (session.expiresAt <= Date.now()) {
        expireSession()
      } else {
        // A completed result can expire before its still-valid session.
        expireResult()
      }
    }, Math.max(0, expiresAt - Date.now()))
    return () => clearTimeout(timer)
  }, [session, result, expireSession, expireResult])

  useEffect(() => {
    if (shouldFocusUploadRef.current && appState === APP_STATES.IDLE && !confirmation) {
      document.getElementById('upload-heading')?.focus()
      shouldFocusUploadRef.current = false
    }
  }, [appState, confirmation])

  useEffect(() => {
    if (appState === APP_STATES.ERROR && errorMessage) {
      analysisErrorRef.current?.focus()
    }
  }, [appState, errorMessage])

  async function openDisclaimer(event) {
    disclaimerOpener.current = event.currentTarget
    setShowDisclaimerModal(true)
    if (!privacy) {
      try {
        const response = await sessionFetch('/api/privacy', null, { signal: AbortSignal.timeout(5000) })
        if (response.ok) setPrivacy(await response.json())
      } catch {
        // Disclosure stays available when the API is unreachable.
      }
    }
  }

  function updateSelected(items) {
    fileItems.current = items
    setSelectedItems(items)
  }

  function addFiles(fileList) {
    if (!canMutateFiles(appState) || activeRun.current || resetPending.current || !fileList?.length) return
    const files = Array.from(fileList)
    const generation = fileGeneration.current
    remainingFileChecks.current += 1
    setIsCheckingFiles(true)
    fileQueue.current = fileQueue.current.then(async () => {
      if (generation !== fileGeneration.current) return
      const existing = fileItems.current
      const { accepted, errors } = await splitReportFiles(files, {
        count: existing.length,
        bytes: existing.reduce((sum, item) => sum + item.file.size, 0),
      })
      if (generation !== fileGeneration.current) return
      if (accepted.length) {
        const newItems = accepted.map((file) => ({
          id: crypto.randomUUID(),
          file,
          sizeLabel: formatFileSize(file.size),
        }))
        const next = [...fileItems.current, ...newItems]
        updateSelected(next)
        setFileAnnouncement(`${accepted.length} ${accepted.length === 1 ? 'file' : 'files'} added. ${next.length} selected.`)
        setErrorMessage('')
        dispatch({ type: APP_ACTIONS.FILES_CHANGED })
      } else {
        setFileAnnouncement('')
      }
      setFileErrors(errors.map((entry) => `${entry.file}: ${entry.reason}`))
    }).catch(() => {
      if (generation === fileGeneration.current) {
        setFileAnnouncement('')
        setFileErrors(['A selected file could not be read.'])
      }
    }).finally(() => {
      remainingFileChecks.current -= 1
      if (remainingFileChecks.current === 0) setIsCheckingFiles(false)
    })
  }

  function replaceSelection(items, announcement) {
    if (!canMutateFiles(appState) || activeRun.current || resetPending.current || remainingFileChecks.current > 0) return
    fileGeneration.current += 1
    updateSelected(items)
    setFileAnnouncement(announcement)
    dispatch({ type: APP_ACTIONS.FILES_CHANGED })
  }

  function focusFilePicker() {
    const picker = document.getElementById(`${FILE_INPUT_ID}-choose`)
      ?? document.querySelector('.scanora-attach-button:not(:disabled)')
      ?? document.getElementById('report-findings-heading')
    picker?.focus()
  }

  function removeFile(id, event) {
    const row = event.currentTarget.closest('li')
    const neighbor = row?.nextElementSibling ?? row?.previousElementSibling
    const items = fileItems.current
    const removed = items.find((item) => item.id === id)
    if (!removed) return
    const next = items.filter((item) => item.id !== id)
    replaceSelection(next, `${removed.file.name} removed. ${next.length} ${next.length === 1 ? 'file' : 'files'} selected.`)
    if (neighbor) neighbor.querySelector('button')?.focus()
    else focusFilePicker()
  }

  function clearFiles() {
    replaceSelection([], 'Selected files cleared.')
    focusFilePicker()
  }

  function openConfirmation(event, action) {
    confirmationOpener.current = event.currentTarget
    setConfirmation(action)
  }

  async function confirmSessionAction() {
    if (resetPending.current) return
    const replace = confirmation === 'replace'
    const files = fileItems.current
    const token = sessionRef.current?.token
    resetPending.current = true
    setIsResetting(true)
    setNotice(null)
    try {
      if (token) {
        const response = await sessionFetch('/api/session', token, {
          method: 'DELETE',
          signal: AbortSignal.timeout(10000),
        })
        if (!response.ok && response.status !== 401) throw new Error()
      }
      confirmationOpener.current = null
      resetLocal(replace)
      setConfirmation(null)
      if (replace) void handleAnalyze(files, true)
      else setNotice({ kind: 'success', text: 'Session cleared.' })
    } catch {
      setConfirmation(null)
      setNotice({ kind: 'error', text: 'Scanora could not confirm session deletion. Try clearing the session again.' })
    } finally {
      resetPending.current = false
      setIsResetting(false)
    }
  }

  async function requestStop(target) {
    setNotice({ kind: 'pending', text: 'Requesting cancellation…' })
    try {
      const response = await taskAction('cancel', target.taskId, target.token, AbortSignal.timeout(10000))
      const data = await readResponse(response, 'Cancellation could not be confirmed.')
      if (cancellation.current !== target) return
      if (data.status === 'cancelled') {
        setNotice({ kind: 'success', text: 'Analysis cancelled. Gemini may still process a request already sent.' })
      } else if (data.status === 'completed' || data.status === 'partially_completed') {
        if (target.retry) {
          const deleted = await taskAction('delete', target.taskId, target.token, AbortSignal.timeout(10000))
          if (!deleted.ok) throw new Error()
          if (cancellation.current === target) {
            setNotice({ kind: 'info', text: 'The retry finished before cancellation. Your previous analysis is still open.' })
          }
        } else {
          setNotice({ kind: 'info', text: 'Analysis finished before cancellation. Clear the session to remove its results.' })
        }
      } else if (data.status === 'failed' || data.status === 'expired') {
        setNotice({ kind: 'info', text: 'Analysis had already ended.' })
      } else {
        throw new Error()
      }
    } catch (error) {
      if (cancellation.current !== target) return
      if (error.status === 401) {
        expireSession()
      } else if (error.status === 404) {
        setNotice({ kind: 'info', text: 'This analysis is no longer available.' })
      } else {
        setNotice({ kind: 'cancel-error', text: 'Scanora could not confirm cancellation. The analysis may still be running.' })
      }
    }
  }

  function stopAnalysis() {
    const target = activeRun.current
    if (!target) return
    runScope.current.cancel()
    activeRun.current = null
    if (target.retry) {
      setRetrySource(null)
    } else {
      shouldFocusUploadRef.current = true
      dispatch({ type: APP_ACTIONS.STOP_ANALYSIS })
    }
    setErrorMessage('')
    if (target.taskId) {
      cancellation.current = target
      void requestStop(target)
    } else {
      setNotice({ kind: 'info', text: 'Stopped before report upload.' })
    }
  }

  async function handleAnalyze(files = fileItems.current, replacing = false, retry = null) {
    if (activeRun.current || remainingFileChecks.current > 0 || (resetPending.current && !replacing)) return
    if (!files.length) {
      dispatch({ type: APP_ACTIONS.ANALYSIS_FAILED })
      setErrorMessage('Choose at least one report before analyzing.')
      return
    }
    const run = runScope.current.begin()
    const isRunCurrent = () => runScope.current.isCurrent(run.id)
    const target = { taskId: null, token: null, retry }
    activeRun.current = target
    cancellation.current = null
    if (!retry) fileGeneration.current += 1
    setNotice(null)
    setErrorMessage('')
    setPhase('starting')
    setProgress(null)
    setSubmittedFiles(files.map((item) => item.file.name))
    if (retry) setRetrySource(retry.sourceId)
    else dispatch({ type: APP_ACTIONS.START_ANALYSIS })

    try {
      let currentSession = sessionRef.current
      if (!currentSession || currentSession.expiresAt <= Date.now()) {
        if (retry) {
          expireSession()
          return
        }
        const response = await sessionFetch('/api/session', null, { method: 'POST', signal: run.signal })
        const data = await readResponse(response, 'A Scanora session could not be started.')
        if (!isRunCurrent()) return
        if (!data?.session_token || !Number.isFinite(data.session_seconds)) throw new AnalysisIssue(ANALYSIS_ERROR)
        currentSession = { token: data.session_token, expiresAt: Date.now() + data.session_seconds * 1000 }
        sessionRef.current = currentSession
        setSession(currentSession)
        setPrivacy({ session_seconds: data.session_seconds, result_seconds: data.result_seconds })
      }
      target.token = currentSession.token

      const reservation = await sessionFetch('/api/analyze/reserve', target.token, {
        method: 'POST',
        signal: run.signal,
      })
      const reserved = await readResponse(reservation, ANALYSIS_ERROR)
      if (!isRunCurrent()) return
      if (!reserved?.task_id) throw new AnalysisIssue(ANALYSIS_ERROR)
      target.taskId = reserved.task_id
      const formData = new FormData()
      files.forEach((item) => formData.append('files', item.file))
      setPhase('uploading')
      const upload = await sessionFetch('/api/analyze', target.token, {
        method: 'POST',
        headers: {
          'X-Scanora-Task': target.taskId,
          ...(retry && { 'X-Scanora-Retry-Task': retry.previous.taskId, 'X-Scanora-Retry-Source': retry.sourceId }),
        },
        body: formData,
        signal: run.signal,
      })
      const uploaded = await readResponse(upload, ANALYSIS_ERROR)
      if (!isRunCurrent()) return
      if (uploaded?.task_id !== target.taskId) {
        if (!retry || !uploaded?.task_id || !['completed', 'partially_completed'].includes(uploaded.status)) {
          throw new AnalysisIssue(ANALYSIS_ERROR)
        }
        void taskAction('delete', target.taskId, target.token, AbortSignal.timeout(10000)).catch(() => {})
        target.taskId = uploaded.task_id
      }
      if (uploaded.status === 'queued' || uploaded.status === 'processing') setPhase(uploaded.status)

      while (isRunCurrent()) {
        const statusRequestedAt = Date.now()
        const status = await taskAction('status', target.taskId, target.token, run.signal)
        const task = await readResponse(status, ANALYSIS_ERROR)
        if (!isRunCurrent()) return
        if (task?.status === 'queued' || task?.status === 'processing') {
          setPhase(task.status)
          setProgress(task.progress ?? null)
          await waitForNextPoll(run.signal)
          continue
        }
        if (task?.status === 'failed') throw new AnalysisIssue(typeof task.error === 'string' ? task.error : ANALYSIS_ERROR)
        if (task?.status === 'expired') throw new AnalysisIssue('Analysis took too long. Please try again.')
        if (!['completed', 'partially_completed'].includes(task?.status) || !task.success || !task.analysis || !task.analysis_id) {
          throw new AnalysisIssue(ANALYSIS_ERROR)
        }
        const serverExpiresAt = Number.isFinite(task.expires_in_seconds)
          ? Math.min(currentSession.expiresAt, statusRequestedAt + task.expires_in_seconds * 1000)
          : currentSession.expiresAt
        const expiresAt = Math.min(serverExpiresAt, retry?.previous.expiresAt ?? Infinity)
        if (expiresAt <= Date.now()) throw new AnalysisIssue('This analysis expired. Please try again.')
        // Upload IDs are positional and assigned by the backend before extraction.
        const originals = retry
          ? new Map(retry.previous.originals).set(retry.sourceId, files[0].file)
          : new Map(files.map((item, index) => [`source-${index + 1}`, item.file]))
        setResult({ analysis: task.analysis, id: task.analysis_id, taskId: target.taskId, expiresAt, originals })
        if (retry) {
          setRetrySource(null)
          setNotice({ kind: 'success', text: 'Report added. Questions now use the updated analysis.' })
          void taskAction('delete', retry.previous.taskId, target.token, AbortSignal.timeout(10000)).catch(() => {})
          return
        }
        updateSelected([])
        setFileAnnouncement('')
        setFileErrors([])
        dispatch({ type: APP_ACTIONS.FINISH_ANALYSIS })
        return
      }
    } catch (error) {
      if (!isRunCurrent()) return
      if (error.status === 401) {
        expireSession()
        return
      }
      if (target.taskId) {
        void taskAction('delete', target.taskId, target.token, AbortSignal.timeout(10000)).catch(() => {})
      }
      const message = error instanceof TypeError
        ? 'Scanora could not reach the server. Please try again.'
        : error instanceof AnalysisIssue ? error.message : ANALYSIS_ERROR
      if (retry) {
        setRetrySource(null)
        setNotice({ kind: 'error', text: message })
      } else {
        dispatch({ type: APP_ACTIONS.ANALYSIS_FAILED })
        setErrorMessage(message)
      }
    } finally {
      if (activeRun.current === target) activeRun.current = null
    }
  }

  const showingResults = appState === APP_STATES.SUCCESS && Boolean(result)
  const hasSession = Boolean(session) || isAnalyzing || showingResults
  const noticeIsError = notice?.kind === 'error' || notice?.kind === 'cancel-error'
  const fileList = (
    <ImagePreviewList items={selectedItems} onRemove={removeFile} onClearAll={clearFiles} disabled={isCheckingFiles} />
  )

  const noticeUi = notice && (
    <div className="scanora-session-notice" data-tone={noticeIsError ? 'error' : notice.kind}>
      <p role={noticeIsError ? 'alert' : undefined} aria-hidden={noticeIsError ? undefined : true}>{notice.text}</p>
      {notice.kind === 'cancel-error' && (
        <button type="button" className="scanora-control scanora-control-secondary scanora-focus-ring" onClick={() => requestStop(cancellation.current)}>
          Retry stop
        </button>
      )}
    </div>
  )

  return (
    <div className={`scanora-page ${showingResults ? 'scanora-page-active' : 'scanora-page-landing'}`}>
      <a href="#scanora-main" className="scanora-skip-link scanora-focus-ring">Skip to main content</a>
      <header className="scanora-header">
        <div className="scanora-header-inner">
          <ScanoraBrand />
          {hasSession ? (
            <button
              type="button"
              aria-haspopup="dialog"
              className="scanora-control scanora-control-secondary scanora-focus-ring"
              onClick={(event) => openConfirmation(event, 'clear')}
            >
              Clear Session
            </button>
          ) : (
            <button
              type="button"
              aria-haspopup="dialog"
              aria-controls="medical-disclaimer-dialog"
              className="scanora-text-control scanora-focus-ring"
              onClick={openDisclaimer}
            >
              Privacy &amp; safety
            </button>
          )}
        </div>
      </header>

      <main id="scanora-main" tabIndex={-1} className="scanora-main">
        <p className="sr-only" role="status" aria-label="Session status" aria-atomic="true">
          {!noticeIsError && notice?.text}
        </p>
        <p className="sr-only" role="status" aria-label="File selection" aria-atomic="true">
          {isCheckingFiles ? 'Checking selected files…' : fileAnnouncement}
        </p>
        {showingResults ? (
          <section className="scanora-thread" aria-label="Report analysis conversation">
            {noticeUi}
            <AnalysisResultView
              key={result.id}
              analysis={result.analysis}
              analysisId={result.id}
              originals={result.originals}
              retrySource={retrySource}
              onStopRetry={stopAnalysis}
              onRetry={(sourceId, file) => handleAnalyze([{ file }], false, { sourceId, previous: result })}
              sessionToken={session?.token}
              onSessionExpired={expireSession}
              onAnalysisExpired={expireResult}
              onAttachFiles={addFiles}
              attachmentErrors={fileErrors}
              onOpenDisclaimer={openDisclaimer}
            >
              {selectedItems.length > 0 && (
                <section aria-labelledby="replacement-files-title" className="scanora-replacement">
                  <h2 id="replacement-files-title" className="scanora-section-title">Files for the next analysis</h2>
                  {fileList}
                  <button
                    type="button"
                    aria-haspopup="dialog"
                    disabled={isCheckingFiles}
                    className="scanora-control scanora-control-secondary scanora-focus-ring"
                    onClick={(event) => openConfirmation(event, 'replace')}
                  >
                    Review replacement
                  </button>
                </section>
              )}
            </AnalysisResultView>
          </section>
        ) : (
          <>
            <div className="scanora-landing">
              <div className="scanora-intro">
                <h1 id="upload-heading" tabIndex={-1} className="scanora-page-title">Understand your medical reports.</h1>
                <p className="scanora-hero-copy">
                  See which values fall outside the ranges printed on your report and ask what they mean in plain language.
                </p>
              </div>

              <section className="scanora-upload-card" aria-label="Upload your reports">
                {isAnalyzing ? (
                  <AnalysisProgress phase={phase} progress={progress} files={submittedFiles} onStop={stopAnalysis} />
                ) : (
                  <>
                    <h2 className="scanora-workspace-title">Upload your reports</h2>
                    <p className="scanora-workspace-copy">Choose clear images or PDFs with readable text.</p>
                    {noticeUi}
                    <UploadArea
                      inputId={FILE_INPUT_ID}
                      errorId={FILE_ERROR_ID}
                      errors={fileErrors}
                      hasFiles={selectedItems.length > 0}
                      onFilesChosen={addFiles}
                    />
                    {fileList}
                    {appState === APP_STATES.ERROR && errorMessage && (
                      <div className="scanora-error scanora-focus-ring" role="alert" aria-label="Analysis error" tabIndex={-1} ref={analysisErrorRef}>
                        <p className="scanora-alert-title">Analysis could not finish</p>
                        <p>{errorMessage}</p>
                      </div>
                    )}
                    {selectedItems.length > 0 && (
                      <button type="button" disabled={isCheckingFiles} className="scanora-control scanora-control-primary scanora-upload-submit scanora-focus-ring" onClick={() => handleAnalyze()}>
                        {isCheckingFiles ? 'Checking files…' : appState === APP_STATES.ERROR ? 'Retry analysis' : `Analyze ${selectedItems.length} ${selectedItems.length === 1 ? 'report' : 'reports'}`}
                      </button>
                    )}
                  </>
                )}
                <div className="scanora-workspace-privacy">
                  <p>Your reports go to Scanora and Google Gemini for processing. Scanora keeps your results temporarily.</p>
                  {hasSession && (
                    <button
                      type="button"
                      className="scanora-text-control scanora-focus-ring"
                      aria-haspopup="dialog"
                      aria-controls="medical-disclaimer-dialog"
                      onClick={openDisclaimer}
                    >
                      How your reports are handled
                    </button>
                  )}
                </div>
              </section>
              <div className="scanora-reading-note">
                <h2>Checking your results</h2>
                <p>AI can misread results. Check important values against your report and discuss health decisions with a qualified healthcare professional.</p>
              </div>
            </div>
            <footer className="scanora-landing-footer">
              <span>No account needed</span>
              <span>Created by <a className="scanora-focus-ring" href="https://x.com/thevishal365" target="_blank" rel="noopener noreferrer">Vishal</a> with LLMs</span>
            </footer>
          </>
        )}
      </main>

      <ScanoraDialog
        id="session-confirmation"
        open={Boolean(confirmation)}
        returnFocusRef={confirmationOpener}
        title={confirmation === 'replace' ? 'Replace this analysis?' : 'Clear this session?'}
        description={confirmation === 'replace'
          ? 'Scanora will clear the current analysis and chat, then analyze only the newly selected files.'
          : 'Scanora will remove your selected files, analysis and chat, and cancel any active Scanora analysis.'}
        busy={isResetting}
        onDismiss={() => setConfirmation(null)}
      >
        <div className="scanora-session-actions" aria-busy={isResetting}>
          <button type="button" data-dialog-focus className="scanora-control scanora-control-secondary scanora-focus-ring" disabled={isResetting} onClick={() => setConfirmation(null)}>
            Cancel
          </button>
          <button type="button" className="scanora-control scanora-control-primary scanora-focus-ring" disabled={isResetting} onClick={confirmSessionAction}>
              {isResetting ? 'Clearing…' : confirmation === 'replace' ? 'Replace Analysis' : 'Clear Session'}
          </button>
        </div>
      </ScanoraDialog>

      <ScanoraDialog
        id="medical-disclaimer-dialog"
        open={showDisclaimerModal}
        returnFocusRef={disclaimerOpener}
        title="Privacy and medical limitations"
        description="AI may misread report values or give incorrect explanations. Use Scanora as an educational reading aid and consult a qualified healthcare professional for medical interpretation and decisions."
        onDismiss={() => setShowDisclaimerModal(false)}
      >
        <p className="scanora-disclaimer-copy">
          Scanora uploads your reports to its backend and sends report contents to Google Gemini for analysis. Report context and chat messages may be sent to Gemini for follow-up answers.
        </p>
        <p className="scanora-disclaimer-copy">
          {privacy?.session_seconds && privacy?.result_seconds
            ? `Scanora keeps completed report data for up to ${retentionLabel(privacy.result_seconds)}, within a session of up to ${retentionLabel(privacy.session_seconds)}.`
            : "Scanora keeps report data temporarily, within the server's session and result limits."}
          {' '}While results are open, originals are held in this browser for source inspection. Clear Session removes Scanora data from your browser and the session data held by Scanora. Gemini handles data already submitted under its own terms and service configuration.
          {' '}<a className="scanora-focus-ring" href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noreferrer">Gemini API terms</a>
        </p>
        <div className="scanora-session-actions">
          <button type="button" data-dialog-focus className="scanora-control scanora-control-primary scanora-focus-ring" onClick={() => setShowDisclaimerModal(false)}>
            Close
          </button>
        </div>
      </ScanoraDialog>
    </div>
  )
}

export default App
