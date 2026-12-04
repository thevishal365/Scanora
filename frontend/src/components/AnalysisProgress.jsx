import { useEffect, useRef } from 'react'

const statusCopy = {
  starting: 'Starting your scan…',
  uploading: 'Uploading your reports…',
  queued: 'Your reports are queued for analysis.',
  processing: 'Reading your reports…',
}

function AnalysisProgress({ phase = 'processing', files = [], progress, onStop }) {
  const headingRef = useRef(null)

  useEffect(() => {
    headingRef.current?.focus()
  }, [])

  return (
    <section aria-labelledby="analysis-progress-title" className="scanora-analysis-progress">
      <h2 id="analysis-progress-title" data-active-heading ref={headingRef} tabIndex={-1} className="scanora-workspace-title">
        Analyzing your reports
      </h2>
      <p className="scanora-progress-count">
        {files.length} {files.length === 1 ? 'report' : 'reports'} selected
      </p>
      <div className="scanora-progress-status" role="status" aria-label="Analysis status" aria-atomic="true">
        <span className="scanora-progress-indicator" aria-hidden="true" />
        <div className="scanora-progress-details">
          <p>{statusCopy[phase]}</p>
          {progress?.total > 1 && (
            <p>{progress.completed} completed · {progress.failed} failed · {progress.processing} processing · {progress.queued} queued</p>
          )}
        </div>
      </div>
      <p className="scanora-workspace-copy">
        Scanora extracts visible values and checks them against the ranges in your reports where available.
      </p>
      {files.length > 0 && (
        <details className="scanora-progress-files">
          <summary className="scanora-focus-ring">View selected reports</summary>
          <ul>{files.map((name, index) => <li key={index}><bdi>{name}</bdi></li>)}</ul>
        </details>
      )}
      <button type="button" onClick={onStop} className="scanora-control scanora-control-secondary scanora-focus-ring">
        Stop analysis
      </button>
    </section>
  )
}

export default AnalysisProgress
