import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import AnalysisProgress from './AnalysisProgress'

afterEach(cleanup)

describe('AnalysisProgress', () => {
  it('announces the observed phase and exposes the report count and Stop action', () => {
    const stop = vi.fn()
    const files = ['first.pdf', 'second.jpg']
    const { rerender } = render(<AnalysisProgress phase="uploading" files={files} onStop={stop} />)
    const status = screen.getByRole('status', { name: 'Analysis status' })
    expect(status.textContent).toContain('Uploading your reports')
    expect(screen.getByText('2 reports selected')).toBeTruthy()
    rerender(<AnalysisProgress phase="queued" files={files} onStop={stop} />)
    expect(status.textContent).toContain('queued for analysis')
    rerender(<AnalysisProgress phase="processing" files={files} onStop={stop} />)
    expect(status.textContent).toContain('Reading your reports')
    fireEvent.click(screen.getByRole('button', { name: 'Stop analysis' }))
    expect(stop).toHaveBeenCalledOnce()
    expect(screen.queryByRole('list', { name: /analysis stages/i })).toBeNull()
  })
})
