import { isMissingLabel } from './needsAttention'

export const STATUS_LABELS = {
  within_range: 'Within printed reference range',
  below_range: 'Below printed reference range',
  above_range: 'Above printed reference range',
  qualitative: 'Qualitative result',
  unable_to_evaluate: 'Unable to evaluate',
}

const REASONS = {
  value_missing: 'The extraction did not include a value for this measurement.',
  value_unreadable: 'Scanora could not read the value reliably.',
  value_unavailable: 'A usable extracted value is unavailable.',
  unsupported_measurement: 'Scanora could not interpret the extracted value as a reliable number.',
  reference_missing: 'A printed reference range was unavailable.',
  unsupported_reference: 'Scanora could not determine an applicable interval from the extracted reference text.',
  unit_mismatch: 'The units or labels on the value and reference range could not be matched.',
  overlapping_value: 'The qualified value overlaps a reference boundary.',
  source_conflict: 'Native PDF text disagrees with information needed for this comparison.',
  qualitative: 'This result is described in words or grades.',
}

const WITHIN_FLAGS = new Set(['n', 'normal', 'within range'])
const COMPARISON_FIELDS = ['name', 'value', 'unit', 'reference_range', 'source', 'page']
export const VERIFICATION_LABELS = {
  source_matched: 'Matched native PDF text',
  partially_matched: 'Partially matched native PDF text',
  not_independently_verified: 'No independent match',
  verification_unavailable: 'Independent verification unavailable',
  source_conflict: 'Source text disagrees',
}
export const VERIFICATION_REASONS = {
  image_no_ocr: 'Independent text extraction is unavailable for images.',
  no_native_text: 'No machine-readable PDF text was found.',
  invalid_pdf_text: 'Scanora could not read the native PDF text reliably.',
  unsupported_text_structure: 'The PDF structure limited independent text inspection.',
  text_inspection_limit: 'Scanora reached the limit for independent PDF text inspection.',
  text_inspection_busy: 'Independent PDF text inspection was at capacity.',
  no_associated_row: 'Scanora could not associate the test and its fields with a single native text row.',
  ambiguous_row: 'More than one native text row may refer to this test.',
  page_unconfirmed: 'Scanora could not confirm the extracted page from native PDF text.',
  page_out_of_bounds: 'The extracted page is outside the original PDF.',
  insufficient_fields: 'Native text supported only some of the extracted fields.',
}
export const EVIDENCE_FIELD_LABELS = {
  name: 'Test name', value: 'Value or qualifier', unit: 'Unit', reference_range: 'Printed reference range',
  printed_flag: 'Original flag', source: 'Source file', page: 'Page',
}

function text(value) {
  return typeof value === 'string' && value.trim() ? value : null
}

function measurementModel(raw, group, index) {
  const verification = Object.hasOwn(VERIFICATION_LABELS, raw.verification?.status) ? raw.verification : null
  const comparisonConflict = verification?.status === 'source_conflict' &&
    COMPARISON_FIELDS.some((field) => verification.fields?.[field] === 'conflict')
  const wireStatus = comparisonConflict ? 'unable_to_evaluate' : raw.comparison_status ?? raw.evaluation_status
  const status = Object.hasOwn(STATUS_LABELS, wireStatus) ? wireStatus : 'unable_to_evaluate'
  const flagText = raw.report_flag ?? raw.printed_flag
  const flag = isMissingLabel(flagText) ? null : text(flagText)
  const flagRecorded = Boolean(flag) || (raw.comparison_status == null && raw.evaluation_status === 'explicitly_flagged')
  const outside = status === 'above_range' || status === 'below_range'
  const conflict = raw.flag_conflict === true && flagRecorded
  const flagNeedsReview = flagRecorded && !WITHIN_FLAGS.has(flag?.trim().toLowerCase())
  const reason = (comparisonConflict ? REASONS.source_conflict
    : Object.hasOwn(REASONS, raw.comparison_reason) ? REASONS[raw.comparison_reason] : null)
    ?? (status === 'unable_to_evaluate' ? 'The available result information did not establish a comparison.' : null)

  return {
    id: JSON.stringify([group.key, index]),
    groupKey: group.key,
    sourceId: group.sourceId,
    sourceLabel: group.label,
    ordinal: index + 1,
    name: text(raw.name) ?? 'Unnamed measurement',
    value: text(raw.value),
    unit: isMissingLabel(raw.unit) ? null : text(raw.unit),
    reference_range: isMissingLabel(raw.reference_range) ? null : text(raw.reference_range),
    status,
    reason,
    page: Number.isSafeInteger(raw.page) && raw.page > 0 ? raw.page : null,
    evidence: text(raw.evidence_text),
    extractionStatus: raw.extraction_status,
    range_position: comparisonConflict ? null : raw.range_position,
    verification,
    flag,
    flagRecorded,
    conflict,
    finding: outside || flagNeedsReview || conflict || verification?.status === 'source_conflict',
  }
}

function countMeasurements(items) {
  const counts = { total: items.length, within: 0, outside: 0, qualitative: 0, unevaluated: 0, flags: 0, conflicts: 0, findings: 0 }
  for (const item of items) {
    if (item.status === 'within_range') counts.within += 1
    else if (item.status === 'qualitative') counts.qualitative += 1
    else if (item.status === 'unable_to_evaluate') counts.unevaluated += 1
    else counts.outside += 1
    if (item.flagRecorded) counts.flags += 1
    if (item.conflict) counts.conflicts += 1
    if (item.finding) counts.findings += 1
  }
  const sourceConflicts = items.filter((item) => item.verification?.status === 'source_conflict').length
  if (sourceConflicts) counts.sourceConflicts = sourceConflicts
  return counts
}

export function buildResultsModel(analysis) {
  const reports = Array.isArray(analysis?.reports) ? analysis.reports : []
  const groups = reports.filter((report) => report && typeof report === 'object').map((report, index) => {
    const sourceId = text(report.source_id)
    const group = {
      key: sourceId ?? 'unattributed-' + index,
      sourceId,
      label: text(report.source_label) ?? 'Report ' + (index + 1),
      sourceTextStatus: report.source_text_status,
    }
    const values = Array.isArray(report.important_values) ? report.important_values : []
    const measurements = values.flatMap((row, rowIndex) => row && typeof row === 'object'
      ? [measurementModel(row, group, rowIndex)]
      : [])
    return { ...group, measurements, counts: countMeasurements(measurements) }
  })
  const measurements = groups.flatMap((group) => group.measurements)
  const warnings = Array.isArray(analysis?.warnings) ? analysis.warnings.filter((warning) => text(warning)) : []
  return { groups, measurements, warnings, counts: countMeasurements(measurements) }
}

export function filterMeasurements(measurements, { report = '', query = '', status = '', flag = '' }) {
  const name = query.trim().toLowerCase()
  return measurements.filter((item) =>
    (!report || item.groupKey === report) &&
    (!name || item.name.toLowerCase().includes(name)) &&
    (!status || item.status === status) &&
    (!flag || (flag === 'marked' ? item.flagRecorded : item.conflict)),
  )
}

export function rangeGraphic({ status, range_position: fraction }) {
  if (!Number.isFinite(fraction) || fraction < 0 || fraction > 1) return null
  if (status === 'below_range') return 7
  if (status === 'above_range') return 93
  if (status === 'within_range') return 16 + fraction * 68
  return null
}
