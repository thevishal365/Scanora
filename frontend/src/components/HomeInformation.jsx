import { useEffect, useRef, useState } from 'react'
import { ChevronDown, FileSearch, FileUp, Menu, MessagesSquare, X } from 'lucide-react'
import { MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES } from '../reportFiles'
import './HomeInformation.css'

const sections = [
  ['overview', 'Overview'],
  ['how-it-works', 'How it works'],
  ['about', 'About'],
]

const steps = [
  [FileUp, 'Upload your report', 'Choose a clear photo or PDF of your lab report. You can upload several reports together.'],
  [FileSearch, 'AI-powered analysis', 'Google Gemini reads the test names, values and units. Scanora compares results with the reference ranges printed on your report.'],
  [MessagesSquare, 'Understand your results', 'Review flagged values, check the original report and ask questions about unfamiliar terms in plain language.'],
]

const questions = [
  ['Which medical report formats are supported?', `Choose JPG, JPEG, PNG or PDF files. You can select up to ${MAX_FILES} files at a time, with a limit of ${MAX_FILE_BYTES / 1024 ** 2} MB per file and ${MAX_TOTAL_BYTES / 1024 ** 2} MB in total.`],
  ['How does Scanora analyze my reports?', 'Google Gemini extracts findings from each report. Scanora checks values against the printed ranges when it can and shows flags from the original report. You can ask Gemini to explain a finding in plain language.'],
  ['Can Scanora diagnose medical conditions?', 'No. Scanora is an educational tool. A qualified healthcare professional can interpret your results in context and advise you about diagnosis or treatment.'],
  ['How is my report data processed?', 'When you start analysis, Scanora sends your reports to Google Gemini. Follow-up questions can include selected findings and earlier questions. Scanora keeps results temporarily in server memory. Clear Session removes access to your results and chat and requests cancellation of active work. Google’s terms and service settings govern data already sent to Gemini.'],
  ['Can AI make mistakes while interpreting medical reports?', 'Yes. AI can misread a decimal point, miss a finding or give an incorrect explanation. Check important values, units and ranges against the original report and discuss health decisions with a qualified healthcare professional.'],
]

export function HomeNavigation({ onPrivacy }) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState('overview')
  const toggle = useRef(null)

  useEffect(() => {
    const targets = sections.map(([id]) => document.getElementById(id))
    function update() {
      const bottom = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 1
      const current = targets.findLast(target => target.getBoundingClientRect().top <= window.innerHeight / 4)
      setActive(bottom && window.scrollY > 0 ? 'about' : current?.id || 'overview')
    }
    update()
    window.addEventListener('scroll', update)
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [])

  useEffect(() => {
    if (!open) return
    function dismiss(event) {
      if (!toggle.current.closest('nav').contains(event.target) && !event.target.closest('dialog')) {
        setOpen(false)
      }
    }
    document.addEventListener('pointerdown', dismiss)
    document.addEventListener('focusin', dismiss)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      document.removeEventListener('focusin', dismiss)
    }
  }, [open])

  return (
    <nav className="home-nav" aria-label="Main" onKeyDown={event => {
      if (open && event.key === 'Escape') {
        setOpen(false)
        toggle.current.focus()
      }
    }}>
      <button ref={toggle} type="button" className="home-toggle scanora-focus-ring"
        aria-expanded={open} aria-controls="home-links" onClick={() => setOpen(!open)}>
        {open ? <X size={20} /> : <Menu size={20} />} Menu
      </button>
      <div id="home-links" className="home-links" data-open={open}>
        {sections.map(([id, label]) => (
          <a key={id} href={'#' + id} className="scanora-focus-ring"
            aria-current={active === id ? 'location' : undefined} onClick={() => setOpen(false)}>
            {label}
          </a>
        ))}
        <button type="button" className="scanora-focus-ring"
          aria-haspopup="dialog" aria-controls="medical-disclaimer-dialog" onClick={onPrivacy}>
          Privacy
        </button>
      </div>
    </nav>
  )
}

function Credit() {
  return (
    <span>Created by <a className="scanora-focus-ring" href="https://x.com/thevishal365"
      target="_blank" rel="noopener noreferrer">Vishal</a> with LLMs.</span>
  )
}

export function HomeInformation() {
  return (
    <>
      <div className="home-info">
        <section id="how-it-works" tabIndex={-1}>
          <h2>How Scanora works</h2>
          <ol className="home-steps">
            {steps.map(([Icon, title, text], index) => (
              <li key={title}>
                <div className="home-step-label"><Icon size={24} strokeWidth={1.7} aria-hidden="true" /> Step {index + 1}</div>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </section>
        <section id="about" tabIndex={-1} className="home-split">
          <div>
            <div className="home-step-label">About Scanora</div>
            <h2>Making medical reports easier to understand.</h2>
          </div>
          <div>
            <p>Scanora helps you make sense of the numbers and medical terms on a lab report. Ask about a test by name or select a finding to get an AI-assisted explanation in plain language.</p>
            <p>Scanora uses React for the interface, Python and FastAPI for the server, and Google Gemini for report extraction and answers.</p>
            <Credit />
          </div>
        </section>
        <section className="home-split">
          <h2>Frequently asked questions</h2>
          <div>
            {questions.map(([question, answer]) => (
              <details key={question}>
                <summary className="scanora-focus-ring">{question}<ChevronDown size={18} aria-hidden="true" /></summary>
                <p>{answer}</p>
              </details>
            ))}
          </div>
        </section>
      </div>
      <footer className="scanora-landing-footer">
        <span>© {new Date().getFullYear()} Scanora</span>
        <Credit />
      </footer>
    </>
  )
}
