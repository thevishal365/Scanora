import { render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import ChatMarkdown from './ChatMarkdown'

it('renders readable text without turning provider URLs or tags into active content', () => {
  const { container } = render(
    <ChatMarkdown>{'## Finding\n\n**Bold** and _italic_. [Danger](javascript:alert) and [External](https://example.test).\n\n![Remote](https://example.test/track.png)\n\n<script>alert</script>\n\n- सामान्य जानकारी'}</ChatMarkdown>,
  )
  expect(screen.getByRole('heading', { name: 'Finding' })).toBeTruthy()
  expect(container.querySelector('strong').textContent).toBe('Bold')
  expect(container.querySelector('em').textContent).toBe('italic')
  expect(screen.getByText('सामान्य जानकारी')).toBeTruthy()
  expect(container.querySelector('a, img, script, iframe')).toBeNull()
})
