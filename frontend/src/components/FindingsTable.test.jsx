import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import AnalysisResultView from './AnalysisResultView'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('findings presentation', () => {
  it('shows directional results, qualitative flags and both sides of an original flag disagreement', () => {
    render(<AnalysisResultView analysis={{ reports: [{
      source_id: 'source-1',
      source_label: 'a.jpg',
      important_values: [
        {name:'Hemoglobin', value:'18.1', unit:'g/dL', reference_range:'12.0 - 16.0',
          evaluation_status:'explicitly_flagged', comparison_status:'above_range', report_flag:'L', flag_conflict:true, range_position:1},
        {name:'HBsAg', value:'Reactive', unit:'Not shown', reference_range:'Not shown', printed_flag:'*',
          evaluation_status:'explicitly_flagged', comparison_status:'qualitative'},
        {name:'Calcium', value:'9.5 H', unit:'mg/dL', reference_range:'Not shown',
          evaluation_status:'explicitly_flagged', comparison_status:'unable_to_evaluate', report_flag:'H', comparison_reason:'reference_missing'},
      ],
    }] }} analysisId="analysis-id" />)
    const list = screen.getByRole('list', { name: 'Measurements from a.jpg' })
    expect(within(list).getByText('18.1')).toBeTruthy()
    expect(within(list).getByText('Reactive')).toBeTruthy()
    expect(within(list).getByText('9.5 H')).toBeTruthy()
    expect(within(list).getByText(/flag and printed-range comparison disagree/)).toBeTruthy()
    expect(within(list).getByText('A printed reference range was unavailable.')).toBeTruthy()
    expect(within(list).getAllByRole('img')).toHaveLength(1)
    fireEvent.click(within(list).getByRole('button', { name: 'View source for HBsAg' }))
    const dialog = screen.getByRole('dialog', { name: 'Source report' })
    expect(within(dialog).getByText('Source page is unavailable.')).toBeTruthy()
    expect(within(dialog).getByText(/original file is unavailable/)).toBeTruthy()
  })
})
