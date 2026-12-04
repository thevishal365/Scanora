import { useEffect, useMemo, useRef, useState } from 'react'
import { isIdentifiedFinding } from '../askAboutFinding'
import { buildResultsModel, filterMeasurements, STATUS_LABELS, VERIFICATION_REASONS } from '../resultsModel'
import PageFooter from './PageFooter'
import ReportChat from './ReportChat'
import ReportSourceViewer from './ReportSourceViewer'
import ResultMeasurement from './ResultMeasurement'
import ScanoraDialog from './ScanoraDialog'

const PAGE_SIZE = 24
const NOTE_BATCH = 16
const EMPTY_FILTERS = { report: '', query: '', status: '', flag: '' }
const VIEWS = [['findings', 'Findings'], ['all', 'All results'], ['sources', 'Source documents']]
const FILTER_STATUS_LABELS = { ...STATUS_LABELS, within_range: 'Within printed range', below_range: 'Below printed range', above_range: 'Above printed range' }
const EMPTY_FILES = new Map()

function ReportOverview({ reports, counts }) {
  return (
    <section className="scanora-report-overview" aria-labelledby="overview-title">
      <h2 id="overview-title" className="scanora-section-title">Analysis overview</h2>
      <p>{counts.total} extracted {counts.total === 1 ? 'measurement' : 'measurements'} from {reports} {reports === 1 ? 'report' : 'reports'}.</p>
      <dl className="scanora-overview-totals" aria-label="Extracted measurement counts">
        <div><dt>Within printed range</dt><dd>{counts.within}</dd></div>
        <div data-attention={counts.outside > 0}><dt>Outside printed range</dt><dd>{counts.outside}</dd></div>
        <div><dt>Qualitative</dt><dd>{counts.qualitative}</dd></div>
        <div><dt>Unevaluated</dt><dd>{counts.unevaluated}</dd></div>
      </dl>
      <p className="scanora-overview-notes">
        {counts.flags} with an original report flag{counts.conflicts > 0 && `, including ${counts.conflicts} ${counts.conflicts === 1 ? 'disagreement' : 'disagreements'}`}.
        {' '}Flag counts can overlap the totals above.
      </p>
      {counts.sourceConflicts > 0 && (
        <p className="scanora-overview-notes">
          Native PDF text disagrees with {counts.sourceConflicts} extracted {counts.sourceConflicts === 1 ? 'measurement' : 'measurements'}.
        </p>
      )}
      <details className="scanora-results-help">
        <summary className="scanora-focus-ring">How to read these results</summary>
        <p>A printed reference range is the interval listed by the laboratory. Scanora uses the values and units it extracts from your reports.</p>
        <p>Qualitative results use words or grades. Unevaluated rows lack a reliable comparison. An extracted flag is a marker from a report, and it can disagree with the comparison.</p>
        <p>A match in native PDF text supports the transcription. AI extraction and the PDF text layer can both miss information. Check the original when they disagree.</p>
        <p>AI can miss or misread information. Check your original report and discuss medical decisions with a qualified healthcare professional.</p>
      </details>
    </section>
  )
}

function IncompleteAnalysis({ failed, successful, originals, retrySource, onRetry, onStopRetry }) {
  return (
    <section className="scanora-report-overview" aria-labelledby="incomplete-results-title">
      <h2 id="incomplete-results-title" className="scanora-section-title">Analysis incomplete</h2>
      <p>{successful} of {successful + failed.length} uploaded reports were analyzed. The results below cover those reports.</p>
      {onRetry && <p>A successful retry updates the analysis and starts a new report chat.</p>}
      <ul className="scanora-source-list">
        {failed.map(({ source_id: sourceId, source_label: label, error }) => (
          <li key={sourceId}>
            <div>
              <h3><bdi>{label}</bdi></h3>
              <p>{error}</p>
            </div>
            {retrySource === sourceId ? (
              <div>
                <p role="status">Retrying this report…</p>
                <button type="button" className="scanora-text-control scanora-focus-ring" onClick={onStopRetry}>Stop retry</button>
              </div>
            ) : onRetry && (originals.has(sourceId) ? (
              <button type="button" className="scanora-control scanora-control-secondary scanora-focus-ring"
                disabled={Boolean(retrySource)} onClick={() => onRetry(sourceId, originals.get(sourceId))}
                aria-label={'Retry report: ' + label}>Retry report</button>
            ) : (
              <label>
                Select the original file to retry
                <input className="scanora-result-input scanora-focus-ring" type="file" accept=".pdf,.png,.jpg,.jpeg"
                  disabled={Boolean(retrySource)} onChange={(event) => {
                    const [file] = event.currentTarget.files
                    event.currentTarget.value = ''
                    if (file) onRetry(sourceId, file)
                  }} />
              </label>
            ))}
          </li>
        ))}
      </ul>
    </section>
  )
}

function ResultFilters({ groups, view, filters, onChange, onReset }) {
  return (
    <div className="scanora-result-filters" aria-label="Filter results" role="group">
      {view === 'all' && (
        <label>Search tests
          <input type="search" value={filters.query} onChange={(event) => onChange('query', event.target.value)}
            className="scanora-result-input scanora-focus-ring" placeholder="Enter a test name" />
        </label>
      )}
      {groups.length > 1 && (
        <label>Report
          <select value={filters.report} onChange={(event) => onChange('report', event.target.value)}
            className="scanora-result-input scanora-focus-ring">
            <option value="">All reports</option>
            {groups.map((group, index) => <option key={group.key} value={group.key}>{'Report ' + (index + 1) + ' · ' + group.label}</option>)}
          </select>
        </label>
      )}
      {view === 'all' && (
        <>
          <label>Status
            <select value={filters.status} onChange={(event) => onChange('status', event.target.value)}
              className="scanora-result-input scanora-focus-ring">
              <option value="">All statuses</option>
              {Object.entries(FILTER_STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label>Report flags
            <select value={filters.flag} onChange={(event) => onChange('flag', event.target.value)}
              className="scanora-result-input scanora-focus-ring">
              <option value="">Any flag</option>
              <option value="marked">Flag recorded</option>
              <option value="conflict">Flag disagreement</option>
            </select>
          </label>
        </>
      )}
      {(filters.report || (view === 'all' && (filters.query || filters.status || filters.flag))) && (
        <button type="button" onClick={onReset} className="scanora-text-control scanora-focus-ring">Reset filters</button>
      )}
    </div>
  )
}

export default function AnalysisResultView({
  analysis, analysisId, onAttachFiles, attachmentErrors, onOpenDisclaimer, sessionToken,
  onSessionExpired, onAnalysisExpired, originals = EMPTY_FILES, children, retrySource, onRetry, onStopRetry,
}) {
  const { groups, measurements, warnings, counts } = useMemo(() => buildResultsModel(analysis), [analysis])
  const [view, setView] = useState('findings')
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [page, setPage] = useState(0)
  const [noteCount, setNoteCount] = useState(NOTE_BATCH)
  const [sourceRequest, setSourceRequest] = useState(null)
  const [prefillRequest, setPrefillRequest] = useState(null)
  const sourceOpener = useRef(null)
  const headingRef = useRef(null)
  const viewHeading = useRef(null)

  useEffect(() => { headingRef.current?.focus() }, [])

  const displayed = useMemo(() => view === 'findings'
    ? filterMeasurements(measurements.filter((item) => item.finding), { report: filters.report })
    : filterMeasurements(measurements, filters), [measurements, filters, view])
  const first = page * PAGE_SIZE
  const pageMeasurements = displayed.slice(first, first + PAGE_SIZE)
  const rowLabel = view === 'findings' ? 'finding' : 'measurement'
  const source = groups.find((group) => group.key === sourceRequest?.key)
  const activeFilters = filters.report || (view === 'all' && (filters.status || filters.flag || filters.query.trim()))

  function showView(next) {
    setView(next)
    setPage(0)
  }

  function changeFilter(key, value) {
    setFilters({ ...filters, [key]: value })
    setPage(0)
  }

  function openSource(event, key, measurement = null) {
    sourceOpener.current = event.currentTarget
    setSourceRequest({ key, measurement })
  }

  function explain(measurement) {
    setPrefillRequest((current) => ({
      nonce: (current?.nonce ?? 0) + 1,
      finding: measurement,
      text: 'Can you explain this finding?',
    }))
  }

  return (
    <div className="scanora-results scanora-results-workspace">
      <header className="scanora-results-intro">
        <h1 id="report-findings-heading" ref={headingRef} tabIndex={-1} className="scanora-results-title">Report results</h1>
        <p>Review what Scanora extracted from your reports. A result inside or outside a printed range does not establish your health or a diagnosis.</p>
      </header>

      {analysis.failed_reports?.length > 0 && (
        <IncompleteAnalysis failed={analysis.failed_reports} successful={groups.length} originals={originals}
          retrySource={retrySource} onRetry={onRetry} onStopRetry={onStopRetry} />
      )}
      <ReportOverview reports={groups.length} counts={counts} />

      <nav className="scanora-result-navigation" aria-label="Result views">
        {VIEWS.map(([key, label]) => (
          <button key={key} type="button" aria-pressed={key === view} onClick={() => showView(key)}
            className="scanora-focus-ring">{label}</button>
        ))}
      </nav>

      <section className="scanora-result-content" aria-labelledby="result-view-heading">
        <h2 id="result-view-heading" tabIndex={-1} ref={viewHeading} className="scanora-section-title">
          {VIEWS.find(([key]) => key === view)[1]}
        </h2>

        {view === 'sources' ? (
          <>
            <p>Originals can be inspected in this browser while the completed analysis is open. Extracted locations may need checking against the document.</p>
            {groups.length === 0 && <p>No source reports are available for this analysis.</p>}
            <ul className="scanora-source-list">
              {groups.map((group) => (
                <li key={group.key}>
                  <div>
                    <h3><bdi>{group.label}</bdi></h3>
                    <p>{group.counts.total} extracted · {group.counts.findings} findings · {group.counts.unevaluated} unevaluated</p>
                    <p>{originals.has(group.sourceId) ? 'Original available in this browser' : 'Original file unavailable'}</p>
                    {Object.hasOwn(VERIFICATION_REASONS, group.sourceTextStatus) && <p>{VERIFICATION_REASONS[group.sourceTextStatus]}</p>}
                  </div>
                  <button type="button" className="scanora-control scanora-control-secondary scanora-focus-ring"
                    aria-haspopup="dialog" onClick={(event) => openSource(event, group.key)}>
                    {originals.has(group.sourceId) ? 'Open original' : 'Source details'}
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <>
            {(view === 'all' || groups.length > 1) && (
              <ResultFilters groups={groups} view={view} filters={filters} onChange={changeFilter}
                onReset={() => { setFilters(EMPTY_FILTERS); setPage(0) }} />
            )}
            {displayed.length > 0 ? (
              <p role="status" className="scanora-result-count">
                Showing {pageMeasurements.length === 1 ? first + 1 : `${first + 1}–${first + pageMeasurements.length}`} of {displayed.length} {displayed.length === 1 ? rowLabel : rowLabel + 's'}
              </p>
            ) : (
              <div className="scanora-results-empty" role="status">
                <p>{activeFilters ? 'No measurements match these filters.' : view === 'all' || counts.total === 0
                  ? 'No measurements were extracted from these reports.'
                  : 'No extracted measurements with a comparable interval fell outside it, and no report flags require review.'}</p>
                {!activeFilters && view === 'findings' && counts.unevaluated > 0 &&
                  <p>{counts.unevaluated} {counts.unevaluated === 1 ? 'measurement remains' : 'measurements remain'} unevaluated.</p>}
                {!activeFilters && view === 'findings' && counts.total > 0 && (
                  <button type="button" className="scanora-text-control scanora-focus-ring" onClick={() => { showView('all'); viewHeading.current?.focus() }}>Browse all results</button>
                )}
              </div>
            )}

            {groups.map((group) => {
              const rows = pageMeasurements.filter((item) => item.groupKey === group.key)
              if (!rows.length) return null
              return (
                <section className="scanora-report-group" key={group.key}>
                  <div className="scanora-report-group-heading">
                    <h3><bdi>{group.label}</bdi></h3>
                    <p>{group.counts.total} extracted · {group.counts.findings} findings · {group.counts.unevaluated} unevaluated</p>
                  </div>
                  <ul aria-label={'Measurements from ' + group.label}>
                    {rows.map((item) => <ResultMeasurement key={item.id} item={item} showRange={view === 'findings'}
                      onSource={openSource} onExplain={explain} canExplain={Boolean(analysisId) && isIdentifiedFinding(item)} />)}
                  </ul>
                </section>
              )
            })}
            {displayed.length > PAGE_SIZE && (
              <div className="scanora-results-paging" role="group" aria-label="Measurement navigation">
                <button type="button" disabled={page === 0} className="scanora-control scanora-control-secondary scanora-focus-ring"
                  onClick={() => { setPage(page - 1); viewHeading.current?.focus() }}>Previous results</button>
                <button type="button" disabled={first + PAGE_SIZE >= displayed.length}
                  className="scanora-control scanora-control-secondary scanora-focus-ring"
                  onClick={() => { setPage(page + 1); viewHeading.current?.focus() }}>Next results</button>
              </div>
            )}
          </>
        )}
      </section>

      {warnings.length > 0 && (
        <details className="scanora-extraction-notes">
          <summary className="scanora-focus-ring">Extraction notes ({warnings.length})</summary>
          <ul>{warnings.slice(0, noteCount).map((warning, index) => <li key={index}>{warning}</li>)}</ul>
          {noteCount < warnings.length && (
            <button type="button" className="scanora-text-control scanora-focus-ring"
              onClick={() => setNoteCount(noteCount + NOTE_BATCH)}>Show more extraction notes</button>
          )}
        </details>
      )}

      {children}
      <ReportChat key={analysisId ?? 'legacy'} analysisId={analysisId} sessionToken={sessionToken}
        onSessionExpired={onSessionExpired} onAnalysisExpired={onAnalysisExpired}
        onAttachFiles={onAttachFiles} attachmentErrors={attachmentErrors}
        prefillRequest={prefillRequest} counts={counts} reportCount={groups.length}
        hasIncompleteReports={Boolean(analysis.failed_reports?.length)}
        resolveCitation={(citation) => measurements.find((row) =>
          row.sourceId === citation?.source_id && row.ordinal === citation?.ordinal && row.page === citation?.page)}
        onOpenCitation={(event, row) => openSource(event, row.groupKey, row)} />
      <PageFooter onOpenDisclaimer={onOpenDisclaimer} showAttribution={false} />

      <ScanoraDialog id="source-document" wide open={Boolean(source)} title="Source report"
        description="Compare the page and evidence shown here with the original report."
        returnFocusRef={sourceOpener} onDismiss={() => setSourceRequest(null)}>
        <div className="scanora-source-dialog-header">
          <button type="button" className="scanora-control scanora-control-secondary scanora-focus-ring"
            data-dialog-focus onClick={() => setSourceRequest(null)}>Close source</button>
          {source && (
            groups.length > 1 ? (
              <label>Source file
                <select value={source.key} onChange={(event) => setSourceRequest({ key: event.target.value, measurement: null })}
                  className="scanora-result-input scanora-focus-ring">
                  {groups.map((group, index) => <option key={group.key} value={group.key}>{'Report ' + (index + 1) + ' · ' + group.label}</option>)}
                </select>
              </label>
            ) : <p className="scanora-source-filename"><bdi>{source.label}</bdi></p>
          )}
        </div>
        {source && <ReportSourceViewer key={source.key} source={source} measurement={sourceRequest.measurement}
          file={originals.get(source.sourceId)} />}
      </ScanoraDialog>
    </div>
  )
}
