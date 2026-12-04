import { useEffect, useRef, useState } from 'react'
import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

GlobalWorkerOptions.workerSrc = workerUrl

const MAX_PREVIEW_PIXELS = 2_500_000
const MAX_PREVIEW_EDGE = 2400

export default function PdfReport({ file, attributedPage }) {
  const [documentState, setDocumentState] = useState(null)
  const [pageNumber, setPageNumber] = useState(1)
  const [zoom, setZoom] = useState(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const [renderState, setRenderState] = useState(null)
  const canvasRef = useRef(null)

  useEffect(() => {
    let live = true
    let loadingTask

    async function load() {
      try {
        const data = new Uint8Array(await file.arrayBuffer())
        if (!live) return
        loadingTask = getDocument({
          data,
          enableXfa: false,
          useWasm: false,
          isEvalSupported: false,
          useWorkerFetch: false,
          verbosity: 0,
          maxImageSize: 20_000_000,
        })
        const pdf = await loadingTask.promise
        if (!live) return
        const pageAvailable = attributedPage !== null && attributedPage <= pdf.numPages
        setPageNumber(pageAvailable ? attributedPage : 1)
        setDocumentState({ pdf, pageAvailable })
      } catch {
        if (live) setLoadFailed(true)
      }
    }

    void load()
    return () => {
      live = false
      if (loadingTask) void loadingTask.destroy().catch(() => {})
    }
  }, [file, attributedPage])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!documentState || !canvas) return
    let live = true
    let task
    let page

    async function render() {
      try {
        page = await documentState.pdf.getPage(pageNumber)
        if (!live) return
        const { width, height } = page.getViewport({ scale: 1 })
        const scale = Math.min(1200 / width, MAX_PREVIEW_EDGE / height, Math.sqrt(MAX_PREVIEW_PIXELS / (width * height)))
        if (!Number.isFinite(scale) || scale <= 0) throw new Error()
        const viewport = page.getViewport({ scale })
        canvas.width = Math.max(1, Math.floor(viewport.width))
        canvas.height = Math.max(1, Math.floor(viewport.height))
        task = page.render({ canvas, viewport })
        await task.promise
        if (live) setRenderState({ page: pageNumber, failed: false })
      } catch {
        if (live) setRenderState({ page: pageNumber, failed: true })
      }
    }

    void render()
    return () => {
      live = false
      task?.cancel()
      page?.cleanup()
      canvas.width = 0
      canvas.height = 0
    }
  }, [documentState, pageNumber])

  if (loadFailed) return <p role="status">PDF preview is unavailable. Download the original to inspect it locally.</p>
  if (!documentState) return <p role="status">Opening PDF…</p>

  const { pdf, pageAvailable } = documentState
  const currentRender = renderState?.page === pageNumber ? renderState : null
  return (
    <>
      {attributedPage !== null && !pageAvailable && <p>The extracted page does not exist in this PDF.</p>}
      <div className="scanora-source-controls">
        <button
          type="button"
          className="scanora-control scanora-control-secondary scanora-focus-ring"
          disabled={pageNumber <= 1}
          onClick={() => { setRenderState(null); setPageNumber(pageNumber - 1) }}
        >Previous page</button>
        <span role="status">Page {pageNumber} of {pdf.numPages}</span>
        <button
          type="button"
          className="scanora-control scanora-control-secondary scanora-focus-ring"
          disabled={pageNumber >= pdf.numPages}
          onClick={() => { setRenderState(null); setPageNumber(pageNumber + 1) }}
        >Next page</button>
        <button type="button" className="scanora-text-control scanora-focus-ring" onClick={() => setZoom(!zoom)}>
          {zoom ? 'Fit page' : 'Enlarge page'}
        </button>
      </div>
      {!currentRender && <p role="status">Rendering page…</p>}
      {currentRender?.failed && <p role="status">This page could not be previewed. Download the original to inspect it locally.</p>}
      <div className="scanora-document-window" data-zoom={zoom} tabIndex={0} role="region" aria-label="PDF preview">
        <canvas key={pageNumber} ref={canvasRef} role="img" aria-label={`Original PDF page ${pageNumber}`} hidden={currentRender?.failed === true} />
      </div>
    </>
  )
}
