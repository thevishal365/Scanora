import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import AnalysisResultView from './AnalysisResultView'

function value(name, result, unit, referenceRange, evaluationStatus, extra = {}) {
  return { name, value: result, unit, reference_range: referenceRange, evaluation_status: evaluationStatus, ...extra }
}

function report(sourceId, reportName, importantValues) {
  return {
    source_id: sourceId,
    source_label: sourceId + '.jpg',
    report_name: reportName,
    summary: 'Report summary',
    key_findings: ['Repeated key observation'],
    important_values: importantValues,
    simple_explanation: 'Long report explanation',
  }
}

function renderResults(reports, warnings = [], props = {}) {
  return render(<AnalysisResultView analysis={{ overall_summary: 'Long overall summary', reports, warnings }}
    analysisId="analysis-id" onOpenDisclaimer={() => {}} {...props} />)
}

const item = (name, result, status, extra = {}) => value(name, result, 'g/dL', '12 - 16', status, extra)
const showAll = () => fireEvent.click(screen.getByRole('button', { name: 'All results' }))

beforeEach(() => {
  sessionStorage.clear()
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('results workspace', () => {
  it('suppresses the range display and keeps both excerpts on an independent conflict', () => {
    renderResults([report('source-1', 'CBC', [item('Hemoglobin', '18.10', 'above_range', {
      page: 1, range_position: 1, evidence_text: 'Hemoglobin 18.10',
      verification: { status: 'source_conflict', fields: { value: 'conflict' }, page: 1, evidence_text: 'Hemoglobin | 13.10' },
    })])])
    const measurements = screen.getByRole('list', { name: /Measurements from/ })
    expect(within(measurements).getByText('Source text disagrees')).toBeTruthy()
    expect(within(measurements).getByText('Unable to evaluate')).toBeTruthy()
    expect(within(measurements).queryByRole('img')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'View source · Page 1 for Hemoglobin' }))
    const dialog = screen.getByRole('dialog', { name: 'Source report' })
    expect(within(dialog).getByText('Hemoglobin 18.10')).toBeTruthy()
    expect(within(dialog).getByText('Hemoglobin | 13.10')).toBeTruthy()
  })

  it('retries only the failed report and keeps its original file', () => {
    const onRetry = vi.fn()
    const file = new File(['synthetic'], 'failed.pdf', { type: 'application/pdf' })
    renderResults([], [], {
      analysis: { reports: [report('source-1', 'CBC', [])],
        failed_reports: [{ source_id: 'source-2', source_label: 'failed.pdf', error: 'Try a clearer report.' }] },
      originals: new Map([['source-2', file]]),
      onRetry,
    })
    expect(screen.getByText('1 of 2 uploaded reports were analyzed. The results below cover those reports.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry report: failed.pdf' }))
    expect(onRetry).toHaveBeenCalledExactlyOnceWith('source-2', file)
  })

  it('keeps original extraction warnings available', () => {
    renderResults([], ['source-1: page attribution is missing for Glucose.'])
    fireEvent.click(screen.getByText('Extraction notes (1)'))
    expect(screen.getByText('source-1: page attribution is missing for Glucose.')).toBeTruthy()
  })

  it('keeps an unreadable value outside the findings list and available in All results', () => {
    renderResults([report('source-1', 'CBC', [
      item('Hemoglobin', '18.1 H', 'unable_to_evaluate', { extraction_status: 'unreadable', comparison_reason: 'value_unreadable' }),
    ])])
    expect(screen.getByText('1 measurement remains unevaluated.')).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Hemoglobin' })).toBeNull()
    showAll()
    expect(screen.getByText('18.1 H')).toBeTruthy()
    expect(within(screen.getByRole('list', { name: /Measurements from/ })).getByText('Unable to evaluate')).toBeTruthy()
    expect(screen.getByText('Scanora could not read the value reliably.')).toBeTruthy()
  })

  it('shows findings and every extracted value without exposing generated summary or patient labels', () => {
    renderResults([report('source-1', 'Patient: Synthetic Example — CBC', [
      value('RBC', '4.17', 'million/cmm', '4.7 - 6.2', 'below_range'),
      item('Hemoglobin', '14.00', 'within_range'),
    ])])
    expect(screen.getByRole('heading', { name: 'Report results', level: 1 })).toBeTruthy()
    const findings = screen.getByRole('list', { name: 'Measurements from source-1.jpg' })
    expect(within(findings).getByText('4.17')).toBeTruthy()
    expect(within(findings).getByText('Below printed reference range')).toBeTruthy()
    expect(within(findings).queryByText('Hemoglobin')).toBeNull()
    showAll()
    expect(screen.getByText('14.00')).toBeTruthy()
    expect(screen.queryByText(/Synthetic Example|Long overall summary|Report summary|Repeated key observation|Long report explanation/)).toBeNull()
    expect(screen.getByRole('heading', { name: 'Ask Scanora', level: 2 })).toBeTruthy()
  })

  it('keeps no-findings copy scoped to observed comparisons', () => {
    renderResults([report('source-1', 'CBC', [item('Hemoglobin', '14', 'within_range')])])
    expect(screen.getByText(/No extracted measurements with a comparable interval fell outside it/)).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Measurements from source-1.jpg' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Browse all results' }))
    expect(screen.getByRole('heading', { name: 'Hemoglobin' })).toBeTruthy()
  })

  it('retains missing ranges and separates report, status and name filters', () => {
    renderResults([
      report('source-1', 'CBC', [item('Hemoglobin', '14', 'within_range')]),
      report('source-2', 'Chemistry', [value('Platelets', '<150', '10^3/uL', 'Not shown', 'unable_to_evaluate')]),
    ])
    expect(screen.getByText('1 measurement remains unevaluated.')).toBeTruthy()
    showAll()
    fireEvent.change(screen.getByLabelText('Report'), { target: { value: 'source-2' } })
    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'unable_to_evaluate' } })
    expect(screen.getByText('<150')).toBeTruthy()
    expect(screen.getByText('Unavailable')).toBeTruthy()
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'missing' } })
    expect(screen.getByText('No measurements match these filters.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Reset filters' }))
    expect(screen.getByRole('heading', { name: 'Hemoglobin' })).toBeTruthy()
  })

  it('keeps identical test names separate and prefills the correct report without sending', () => {
    renderResults([
      report('source-1', 'CBC', [item('Hemoglobin', '17.00', 'above_range')]),
      report('source-2', 'CBC', [item('Hemoglobin', '11.20', 'below_range', { page: 2 })]),
    ])
    const second = screen.getByRole('list', { name: 'Measurements from source-2.jpg' })
    fireEvent.click(within(second).getByRole('button', { name: 'Explain this finding: Hemoglobin' }))
    const composer = screen.getByRole('textbox', { name: /ask a question about your report/i })
    expect(document.activeElement).toBe(composer)
    expect(composer.value).toBe('Can you explain this finding?')
    expect(screen.getByText(/Questions about/).parentElement.textContent).toContain('Extracted value 11.20 · Unit g/dL · Printed reference range 12 - 16')
    expect(fetch).not.toHaveBeenCalled()
    fetch.mockImplementation(() => new Promise(() => {}))
    fireEvent.click(screen.getByRole('button', { name: 'Send question' }))
    expect(JSON.parse(fetch.mock.calls[0][1].body).measurement_id).toBe('source-2:1')
  })

  it('uses a bounded result page with reachable long labels', () => {
    const longName = 'Synthetic unbroken analyte '.repeat(20)
    renderResults([report('source-1', 'CBC', Array.from({ length: 51 }, (_, index) =>
      item(index === 50 ? longName : 'Measurement ' + index, String(index), 'within_range'),
    ))])
    showAll()
    const list = screen.getByRole('list', { name: 'Measurements from source-1.jpg' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(24)
    fireEvent.click(screen.getByRole('button', { name: 'Next results' }))
    fireEvent.click(screen.getByRole('button', { name: 'Next results' }))
    expect(screen.getByText(longName.trim())).toBeTruthy()
  })

  it('uses only the associated original and releases its object URL on close', () => {
    const matchingFile = new File(['synthetic'], 'correct.jpg', { type: 'image/jpeg' })
    const otherFile = new File(['other'], 'other.jpg', { type: 'image/jpeg' })
    const create = vi.fn(() => 'blob:synthetic-proof')
    const revoke = vi.fn()
    vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL: create, revokeObjectURL: revoke }))
    renderResults([
      report('source-2', 'CBC', [item('Hemoglobin', '18.25', 'above_range', { evidence_text: 'Hemoglobin 18.25 g/dL', page: 1 })]),
      report('source-1', 'Chemistry', []),
    ], [], { originals: new Map([['source-1', otherFile], ['source-2', matchingFile]]) })
    const opener = screen.getByRole('button', { name: 'View source · Page 1 for Hemoglobin' })
    fireEvent.click(opener)
    const dialog = screen.getByRole('dialog', { name: 'Source report' })
    expect(within(dialog).getByText('Hemoglobin 18.25 g/dL')).toBeTruthy()
    expect(within(dialog).getByText('Page 1 reported by extraction.')).toBeTruthy()
    expect(create).toHaveBeenCalledWith(matchingFile)
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(revoke).toHaveBeenCalledWith('blob:synthetic-proof')
    expect(document.activeElement).toBe(opener)
  })
})
