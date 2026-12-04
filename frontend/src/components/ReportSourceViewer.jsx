import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { EVIDENCE_FIELD_LABELS, VERIFICATION_LABELS } from '../resultsModel'

function PdfUnavailable() {
  return <p role="status">PDF preview is unavailable. Download the original to inspect it locally.</p>
}

const PdfReport = lazy(() => import('./PdfReport').catch(() => ({ default: PdfUnavailable })))

export default function ReportSourceViewer({ source, measurement, file }) {
  const downloadRef = useRef(null)
  const imageRef = useRef(null)
  const [imageFailed, setImageFailed] = useState(false)
  const [zoom, setZoom] = useState(false)
  const isPdf = file ? file.name.toLowerCase().endsWith('.pdf') : false
  const attributedPage = measurement?.page ?? null
  const verification = measurement?.verification
  const canCreateUrl = Boolean(file) && typeof URL.createObjectURL === 'function'

  useEffect(() => {
    if (!canCreateUrl) return
    const localUrl = URL.createObjectURL(file)
    if (downloadRef.current) downloadRef.current.href = localUrl
    if (imageRef.current) imageRef.current.src = localUrl
    return () => URL.revokeObjectURL(localUrl)
  }, [canCreateUrl, file])

  return (
    <div className="scanora-source-viewer">
      {measurement && (
        <div className="scanora-source-attribution">
          <h3>{measurement.name}</h3>
          <p>{attributedPage === null ? 'Source page is unavailable.' : `Page ${attributedPage} reported by extraction.`}</p>
          {measurement.flag && <p>Original report flag: <bdi>{measurement.flag}</bdi></p>}
          {measurement.evidence ? (
            <>
              <p><strong>Extracted source text</strong></p>
              <blockquote>{measurement.evidence}</blockquote>
            </>
          ) : <p>Extracted source text is unavailable.</p>}
          {verification && (
            <div>
              <p><strong>{VERIFICATION_LABELS[verification.status]}</strong></p>
              {verification.evidence_text && (
                <>
                  <p>Independent native PDF text · Page {verification.page}</p>
                  <blockquote>{verification.evidence_text}</blockquote>
                  <dl>
                    {Object.entries(EVIDENCE_FIELD_LABELS).map(([field, label]) => (
                      <div key={field}>
                        <dt>{label}</dt>
                        <dd>{verification.fields?.[field] === 'matched' ? 'Matched' :
                          verification.fields?.[field] === 'conflict' ? 'Disagrees' : 'Unconfirmed'}</dd>
                      </div>
                    ))}
                  </dl>
                </>
              )}
            </div>
          )}
        </div>
      )}
      {!file && <p role="status">The original file is unavailable in this browser view. Files are held only for the current analysis while this view is open.</p>}
      {canCreateUrl && (
        <a ref={downloadRef} className="scanora-text-control scanora-focus-ring" download={file.name}>
          Download original report
        </a>
      )}
      {file && isPdf && (
        <Suspense fallback={<p role="status">Loading local PDF viewer…</p>}>
          <PdfReport file={file} attributedPage={attributedPage} />
        </Suspense>
      )}
      {file && !isPdf && (
        <>
          {attributedPage !== null && attributedPage !== 1 && <p>This is a single image. The extracted page cannot be confirmed.</p>}
          {imageFailed || !canCreateUrl ? <p role="status">Image preview is unavailable in this browser.</p> : (
            <>
              <button type="button" className="scanora-text-control scanora-focus-ring" onClick={() => setZoom(!zoom)}>
                {zoom ? 'Fit image' : 'Enlarge image'}
              </button>
              <div className="scanora-document-window" data-zoom={zoom} tabIndex={0} role="region" aria-label="Image preview">
                <img ref={imageRef} alt={`Original report image: ${source.label}`} onError={() => setImageFailed(true)} />
              </div>
            </>
          )}
        </>
      )}
    </div>
  )
}
