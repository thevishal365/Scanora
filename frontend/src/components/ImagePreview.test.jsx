import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ImagePreview from './ImagePreview'

describe('selected report preview', () => {
  let create
  let revoke

  beforeEach(() => {
    create = vi.fn(() => 'blob:synthetic-preview')
    revoke = vi.fn()
    vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL: create, revokeObjectURL: revoke }))
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  function renderFile(name, type) {
    const file = new File(['synthetic'], name, { type })
    const component = render(<ul><ImagePreview item={{ id: 'fixture', file, sizeLabel: '9 B' }} onRemove={vi.fn()} /></ul>)
    return { file, ...component }
  }

  it('creates an image preview only while the row exists', () => {
    const { file, container, unmount } = renderFile('Synthetic example.png', 'image/png')
    expect(create).toHaveBeenCalledWith(file)
    expect(container.querySelector('img').getAttribute('src')).toBe('blob:synthetic-preview')
    expect(screen.getByText('PNG · 9 B')).toBeTruthy()
    unmount()
    expect(revoke).toHaveBeenCalledWith('blob:synthetic-preview')
  })

  it('drops a failed thumbnail and keeps the file name and removal action available', () => {
    const { container } = renderFile('Synthetic example.jpg', 'image/jpeg')
    fireEvent.error(container.querySelector('img'))
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByText(/Preview unavailable/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Remove Synthetic example.jpg' })).toBeTruthy()
    expect(revoke).toHaveBeenCalledWith('blob:synthetic-preview')
  })

  it('uses a lightweight PDF marker without creating an object URL', () => {
    renderFile('Synthetic example.pdf', 'application/pdf')
    expect(screen.getByText('PDF')).toBeTruthy()
    expect(screen.getByText('PDF · 9 B')).toBeTruthy()
    expect(create).not.toHaveBeenCalled()
  })
})
