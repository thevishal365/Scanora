const MISSING_LABELS = new Set([
  'not provided',
  'not shown',
  'unclear',
  'n/a',
  'na',
  '-',
  '—',
  '',
])

const ATTENTION_STATUSES = new Set([
  'below_range',
  'above_range',
  'explicitly_flagged',
])

const STATUS_NOTES = {
  below_range: 'Below the provided reference range.',
  above_range: 'Above the provided reference range.',
  explicitly_flagged: 'Explicitly flagged in the report.',
  within_range: 'Within the provided reference range.',
  qualitative: 'Qualitative result; no numerical comparison was made.',
  unable_to_evaluate: 'Unable to evaluate from the available information.',
}

export function isMissingLabel(text) {
  return MISSING_LABELS.has(String(text ?? '').trim().toLowerCase())
}

export function isRangeAvailable(item) {
  return !isMissingLabel(item?.reference_range)
}

export function partitionValues(values) {
  const attention = []
  const unable = []
  const withinRange = []
  if (!Array.isArray(values)) {
    return { attention, unable, withinRange }
  }

  for (const item of values) {
    if (ATTENTION_STATUSES.has(item?.evaluation_status)) {
      attention.push(item)
    } else if (item?.evaluation_status === 'within_range') {
      withinRange.push(item)
    } else {
      // Old responses lack the backend status; keep them unevaluated, not normal.
      unable.push(item)
    }
  }
  return { attention, unable, withinRange }
}

export function formatReferenceLine(item) {
  const range = String(item?.reference_range ?? '').trim()
  const unit = String(item?.unit ?? '').trim()
  if (!range || isMissingLabel(range)) {
    return null
  }
  return `Reference: ${range}${unit && !isMissingLabel(unit) ? ` ${unit}` : ''}`
}

export function attentionNote(item) {
  return STATUS_NOTES[item?.evaluation_status] ?? 'Evaluation is unavailable for this result.'
}

export function attentionKeyFinding(item) {
  const name = String(item?.name ?? 'This result').trim() || 'This result'
  return `${name}: ${attentionNote(item)}`
}
