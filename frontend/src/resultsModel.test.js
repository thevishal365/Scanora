import { describe, expect, it } from 'vitest'
import { buildResultsModel, filterMeasurements, rangeGraphic } from './resultsModel'

const row = (value, updates = {}) => ({
  name: 'Analyte', value, unit: 'µmol/L', reference_range: '5.0 – 10.0', ...updates,
})

describe('results presentation model', () => {
  it('groups identical names by addressed source, keeps verbatim values and reconciles status counts', () => {
    const model = buildResultsModel({ reports: [
      { source_id: 'source-2', source_label: 'second.pdf', important_values: [
        row('<0.01', { comparison_status: 'below_range', page: 3 }),
        row('5.00', { comparison_status: 'within_range', report_flag: 'H', flag_conflict: true, range_position: 0 }),
      ] },
      { source_id: 'source-1', important_values: [
        row('Trace', { comparison_status: 'qualitative', unit: 'Not shown' }),
        row('7.0', { comparison_status: 'unable_to_evaluate', comparison_reason: 'unit_mismatch' }),
        row('5.0', { comparison_status: 'within_range' }),
      ] },
    ] })
    expect(model.groups.map((group) => group.sourceId)).toEqual(['source-2', 'source-1'])
    expect(model.measurements.map((result) => result.value)).toEqual(['<0.01', '5.00', 'Trace', '7.0', '5.0'])
    expect(new Set(model.measurements.map((item) => item.id)).size).toBe(5)
    expect(model.counts).toEqual({ total: 5, within: 2, outside: 1, qualitative: 1, unevaluated: 1, flags: 1, conflicts: 1, findings: 2 })
    expect(model.groups[0].measurements[0]).toMatchObject({ page: 3, unit: 'µmol/L' })
  })

  it('does not infer a comparison from missing metadata or an earlier flag-only status', () => {
    const { measurements, counts } = buildResultsModel({ reports: [
      { source_id: 'source-1', important_values: [
        row('5'), row('5', { evaluation_status: 'explicitly_flagged', printed_flag: 'H' }),
        row('5', { evaluation_status: 'within_range', comparison_status: 'unexpected' }),
      ] },
    ] })
    expect(measurements.map((item) => item.status)).toEqual(Array(3).fill('unable_to_evaluate'))
    expect(counts.within).toBe(0)
    expect(measurements[1].finding).toBe(true)
  })

  it('combines report, name, comparison and original flag filters', () => {
    const { measurements } = buildResultsModel({ reports: [
      { source_id: 'source-1', important_values: [row('10', { evaluation_status: 'above_range', printed_flag: 'H' })] },
      { source_id: 'source-2', important_values: [row('7', { evaluation_status: 'above_range' })] },
    ] })
    expect(filterMeasurements(measurements, { report: 'source-1', query: 'aNaLy', status: 'above_range', flag: 'marked' })).toHaveLength(1)
    expect(filterMeasurements(measurements, { report: 'source-2', flag: 'marked' })).toHaveLength(0)
  })

  it('places exact boundary points at the interval edges and outside values in categorical lanes', () => {
    expect(rangeGraphic({ status: 'within_range', range_position: 0 })).toBe(16)
    expect(rangeGraphic({ status: 'within_range', range_position: 1 })).toBe(84)
    expect(rangeGraphic({ status: 'above_range', range_position: 1 })).toBe(93)
    expect(rangeGraphic({ status: 'below_range', range_position: 0 })).toBe(7)
    expect(rangeGraphic({ status: 'above_range', range_position: null })).toBeNull()
    expect(rangeGraphic({ status: 'within_range', range_position: Number.POSITIVE_INFINITY })).toBeNull()
  })
})
