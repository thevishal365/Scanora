import { attentionNote, isMissingLabel, isRangeAvailable } from './needsAttention'

function findingDetails(item) {
  const rawName = String(item?.name ?? '').trim()
  const value = String(item?.value ?? '').trim()
  const unit = String(item?.unit ?? '').trim()
  const shownUnit = unit && !isMissingLabel(unit) ? ` ${unit}` : ''
  const details = [rawName ? `${rawName} result` : 'report result']

  if (value) {
    details.push(`value ${value}${shownUnit}`)
  }
  if (isRangeAvailable(item)) {
    details.push(`reference range ${String(item.reference_range).trim()}`)
  }
  if (typeof item?.sourceId === 'string' && /^source-\d+$/.test(item.sourceId)) {
    details.push(`report source ${item.sourceId}`)
    if (Number.isSafeInteger(item.ordinal) && item.ordinal > 0) details.push(`extracted measurement ${item.ordinal}`)
    if (Number.isSafeInteger(item.page) && item.page > 0) details.push(`extracted page ${item.page}`)
    if (item.flag) details.push(`extracted report flag ${item.flag}`)
    if (item.conflict) details.push('the report flag and printed-range comparison disagree')
    else if (item.status === 'unable_to_evaluate') details.push('a printed-range comparison could not be established')
  }

  return { name: rawName || 'this result', context: details.join('; ') }
}

export function buildFindingQuestion(item, question) {
  if (isIdentifiedFinding(item)) {
    const target = `extracted measurement ${item.ordinal} from report ${item.sourceId}`
    return question ? `About ${target}: ${question}` : `Can you explain ${target}?`
  }
  const { context } = findingDetails(item)

  if (question) {
    return `About my ${context}: ${question}`
  }

  return `Can you explain my ${context}?`
}

export function isIdentifiedFinding(item) {
  return typeof item?.sourceId === 'string' && /^source-[1-9]\d*$/.test(item.sourceId)
    && Number.isSafeInteger(item.ordinal) && item.ordinal > 0
}

export function findingQuestionSuggestions(item) {
  if (isIdentifiedFinding(item)) {
    return [
      'What does this test measure?',
      item.conflict ? 'What should I check in the original report?' : 'What does the printed range tell me about this result?',
      'What information is needed to interpret this result?',
    ]
  }
  const { name } = findingDetails(item)
  const note = attentionNote({ evaluation_status: item?.status ?? item?.evaluation_status })
  const isPlatelets = name.toLowerCase() === 'platelets'
  const findingName = isPlatelets ? 'platelet count' : name
  const direction = !item?.conflict && note.startsWith('Below')
    ? 'low'
    : !item?.conflict && note.startsWith('Above')
      ? 'high'
      : null

  return [
    isPlatelets ? 'What are platelets?' : `What is ${name}?`,
    direction
      ? `Why might my ${findingName} be ${direction}?`
      : item?.conflict
        ? 'What should I check in the original report?'
        : item?.status && !item.flagRecorded
          ? 'What information is needed to interpret this result?'
          : `Why might my ${findingName} be flagged?`,
    `What does my ${isPlatelets ? 'platelet' : name} result mean?`,
  ]
}
