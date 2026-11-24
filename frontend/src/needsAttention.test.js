import { describe, expect, it } from 'vitest'
import {
  attentionKeyFinding,
  attentionNote,
  formatReferenceLine,
  isMissingLabel,
  isRangeAvailable,
  partitionValues,
} from './needsAttention'

describe('backend evaluation status display', () => {
  it('uses the backend statuses to partition results without recalculating them', () => {
    const values = [
      { evaluation_status: 'below_range' },
      { evaluation_status: 'above_range' },
      { evaluation_status: 'explicitly_flagged' },
      { evaluation_status: 'within_range' },
      { evaluation_status: 'qualitative' },
      { evaluation_status: 'unable_to_evaluate' },
    ]
    const groups = partitionValues(values)
    expect(groups.attention).toEqual(values.slice(0, 3))
    expect(groups.withinRange).toEqual([values[3]])
    expect(groups.unable).toEqual(values.slice(4))
  })

  it('treats a legacy response without evaluation metadata as unevaluated', () => {
    const legacy = { name: 'Glucose', value: '99', reference_range: '70 - 100' }
    expect(partitionValues([legacy])).toEqual({
      attention: [],
      unable: [legacy],
      withinRange: [],
    })
  })

  it('displays the backend status rather than interpreting the value', () => {
    const flagged = {
      name: 'Glucose',
      value: '5',
      evaluation_status: 'explicitly_flagged',
    }
    expect(attentionNote(flagged)).toBe('Explicitly flagged in the report.')
    expect(attentionKeyFinding(flagged)).toBe(
      'Glucose: Explicitly flagged in the report.',
    )
    expect(
      attentionNote({ value: '99', reference_range: '70 - 100' }),
    ).toBe('Evaluation is unavailable for this result.')
  })
})

describe('displaying source-provided reference information', () => {
  it('does not normalize the reported interval or unit', () => {
    expect(
      formatReferenceLine({
        reference_range: '1,0 – 2,0',
        unit: 'mg/dL',
      }),
    ).toBe('Reference: 1,0 – 2,0 mg/dL')
  })

  it('recognizes only missing labels and reports range presence', () => {
    expect(isMissingLabel('Not shown')).toBe(true)
    expect(isMissingLabel('0 - 10')).toBe(false)
    expect(isRangeAvailable({ reference_range: 'see note' })).toBe(true)
    expect(isRangeAvailable({ reference_range: 'Not shown' })).toBe(false)
  })
})
