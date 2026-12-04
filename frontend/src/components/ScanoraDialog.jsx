import { useLayoutEffect, useRef } from 'react'

function ScanoraDialog({ id, open, title, description, busy = false, wide = false, returnFocusRef, onDismiss, children }) {
  const dialogRef = useRef(null)

  useLayoutEffect(() => {
    const dialog = dialogRef.current
    if (open && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal()
      else dialog.setAttribute('open', '')
      dialog.querySelector('[data-dialog-focus]')?.focus()
    } else if (!open && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close()
      else dialog.removeAttribute('open')
      const opener = returnFocusRef.current
      const target = opener?.isConnected && !opener.matches(':disabled')
        ? opener
        : document.querySelector('main [data-active-heading]') ?? document.querySelector('main h1')
      target?.focus()
    }
  }, [open, returnFocusRef])

  function dismiss(event) {
    event.preventDefault()
    if (!busy) onDismiss()
  }

  function handleKeyDown(event) {
    if (event.key === 'Escape') {
      dismiss(event)
      return
    }
    if (event.key !== 'Tab') return
    const controls = Array.from(event.currentTarget.querySelectorAll(
      'button, a[href], input, select, textarea, summary, [tabindex]',
    )).filter((element) => element.tabIndex >= 0 && !element.matches(':disabled') && element.getClientRects().length)
    const first = controls.at(0)
    const last = controls.at(-1)
    if (!first) return
    if (event.shiftKey ? document.activeElement === first : document.activeElement === last) {
      event.preventDefault()
      const next = event.shiftKey ? last : first
      next.focus()
    }
  }

  return (
    <dialog
      ref={dialogRef}
      id={id}
      className={`scanora-disclaimer-dialog${wide ? ' scanora-source-dialog' : ''}`}
      aria-modal="true"
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-copy`}
      onCancel={dismiss}
      onKeyDown={handleKeyDown}
      onClick={(event) => { if (event.target === event.currentTarget) dismiss(event) }}
    >
      <section className="scanora-disclaimer-card">
        <h2 id={`${id}-title`} className="scanora-disclaimer-title">{title}</h2>
        <p id={`${id}-copy`} className="scanora-disclaimer-copy">{description}</p>
        {children}
      </section>
    </dialog>
  )
}

export default ScanoraDialog
