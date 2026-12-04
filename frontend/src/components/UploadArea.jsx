import { useRef, useState } from 'react'
import { ACCEPTED_REPORTS, MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES } from '../reportFiles'

const mib = (bytes) => bytes / (1024 * 1024)

function UploadArea({ inputId, errorId, errors, hasFiles, onFilesChosen }) {
  const inputRef = useRef(null)
  const dragDepth = useRef(0)
  const [isDragging, setIsDragging] = useState(false)
  const hintId = `${inputId}-hint`
  const hasErrors = errors.length > 0

  function onDragEnter(event) {
    if (!Array.from(event.dataTransfer.types ?? []).includes('Files')) return
    event.preventDefault()
    dragDepth.current += 1
    setIsDragging(true)
  }

  function onDragLeave() {
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setIsDragging(false)
  }

  return (
    <div className="scanora-upload-field">
      <div
        className="scanora-dropzone"
        data-dragging={isDragging}
        data-compact={hasFiles}
        onDragEnter={onDragEnter}
        onDragLeave={onDragLeave}
        onDragOver={(event) => {
          event.preventDefault()
          event.dataTransfer.dropEffect = 'copy'
        }}
        onDrop={(event) => {
          event.preventDefault()
          dragDepth.current = 0
          setIsDragging(false)
          onFilesChosen(event.dataTransfer.files)
        }}
      >
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          name="reports"
          aria-label="Medical report files"
          accept={ACCEPTED_REPORTS}
          multiple
          hidden
          onChange={(event) => {
            onFilesChosen(event.target.files)
            event.target.value = ''
          }}
        />
        {!hasFiles && (
          <span className="scanora-upload-glyph" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10m-7-7 7 7h-7V3m-1 15v-6m-2.5 2.5L12 12l2.5 2.5" />
            </svg>
          </span>
        )}
        <span className="scanora-dropzone-title">
          {isDragging ? 'Drop your reports to add them' : 'Drag and drop reports here'}
        </span>
        <button
          id={`${inputId}-choose`}
          type="button"
          className={`scanora-control scanora-focus-ring ${hasFiles ? 'scanora-control-secondary' : 'scanora-control-primary'}`}
          aria-describedby={hasErrors ? `${hintId} ${errorId}` : hintId}
          onClick={() => inputRef.current?.click()}
        >
          {hasFiles ? 'Add reports' : 'Choose files'}
        </button>
      </div>
      <p id={hintId} className="scanora-upload-limits">
        JPG, JPEG, PNG or PDF. Up to {MAX_FILES} files, {mib(MAX_FILE_BYTES)} MB per file and {mib(MAX_TOTAL_BYTES)} MB total.
      </p>
      <div id={errorId} role="alert" aria-label="File validation">
        {hasErrors && (
          <div className="scanora-error">
            <p className="scanora-alert-title">Some files could not be added</p>
            <ul>
              {errors.map((error, index) => <li key={index}>{error}</li>)}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

export default UploadArea
