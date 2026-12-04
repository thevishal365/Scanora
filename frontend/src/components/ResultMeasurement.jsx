import { EVIDENCE_FIELD_LABELS, rangeGraphic, STATUS_LABELS, VERIFICATION_LABELS, VERIFICATION_REASONS } from '../resultsModel'

function ReferencePosition({ measurement }) {
  const marker = rangeGraphic(measurement)
  if (marker === null) return null
  return (
    <div className="scanora-reference">
      <div
        className="scanora-reference-track"
        role="img"
        aria-label={STATUS_LABELS[measurement.status] + '. Result ' + measurement.value + '. Printed reference ' + measurement.reference_range + '.'}
      >
        <span className="scanora-reference-zone" />
        <span className="scanora-reference-marker" style={{ left: marker + '%' }} />
      </div>
      <div className="scanora-reference-labels" aria-hidden="true">
        <span>Below</span><span>Printed interval</span><span>Above</span>
      </div>
    </div>
  )
}

export default function ResultMeasurement({ item, showRange, onSource, onExplain, canExplain }) {
  const tone = item.conflict ? 'conflict'
    : item.verification?.status === 'source_conflict' ? 'conflict'
    : item.status === 'below_range' || item.status === 'above_range' || item.finding ? 'attention'
    : item.status === 'within_range' ? 'within' : 'neutral'
  return (
    <li className="scanora-measurement" data-tone={tone}>
      <div className="scanora-measurement-grid">
        <div className="scanora-measurement-name">
          <h4><bdi>{item.name}</bdi></h4>
          <p className="scanora-measurement-tag">{STATUS_LABELS[item.status]}</p>
        </div>
        <dl className="scanora-measurement-fields">
          <div>
            <dt>Extracted value</dt>
            <dd><bdi>{item.value ?? 'Unavailable'}</bdi></dd>
            {item.unit && <dd className="scanora-measurement-unit">Unit <bdi>{item.unit}</bdi></dd>}
          </div>
          <div>
            <dt>Printed reference range</dt>
            <dd><bdi>{item.reference_range ?? 'Unavailable'}</bdi></dd>
          </div>
        </dl>
      </div>

      {item.flagRecorded && (
        <p className="scanora-measurement-note">
          {item.flag ? <>Original report flag <strong><bdi>{item.flag}</bdi></strong></> : 'An original report flag was recorded.'}
          {item.conflict && <span className="scanora-flag-conflict">The flag and printed-range comparison disagree. Check the original report.</span>}
        </p>
      )}
      {item.reason && <p className="scanora-measurement-note">{item.reason}</p>}
      {item.verification && (
        <p className="scanora-measurement-note">
          <strong>{VERIFICATION_LABELS[item.verification.status]}</strong>
          {item.verification.status === 'source_conflict' && <>
            {' · '}{Object.entries(EVIDENCE_FIELD_LABELS).filter(([field]) => item.verification.fields?.[field] === 'conflict')
              .map(([, label]) => label).join(', ')}. Check the original report.
          </>}
          {Object.hasOwn(VERIFICATION_REASONS, item.verification.reason) && (
            <> {VERIFICATION_REASONS[item.verification.reason]}</>
          )}
        </p>
      )}
      {showRange && <ReferencePosition measurement={item} />}
      <div className="scanora-measurement-actions">
        {canExplain && (
          <button type="button" className="scanora-text-control scanora-focus-ring" onClick={() => onExplain(item)}
            aria-label={'Explain this finding: ' + item.name}>
            Explain this finding
          </button>
        )}
        <button type="button" className="scanora-text-control scanora-focus-ring" aria-haspopup="dialog"
          aria-label={'View source' + (item.page !== null ? ' · Page ' + item.page : '') + ' for ' + item.name}
          onClick={(event) => onSource(event, item.groupKey, item)}>
          View source{item.page !== null && <span className="scanora-source-page"> · Page {item.page}</span>}
        </button>
      </div>
      {!showRange && rangeGraphic(item) !== null && (
        <details className="scanora-range-details">
          <summary className="scanora-focus-ring">Reference interval graphic</summary>
          <ReferencePosition measurement={item} />
        </details>
      )}
    </li>
  )
}
