function ScanoraBrand() {
  return (
    <a href="/" aria-label="Scanora home" className="scanora-brand scanora-focus-ring">
      <div className="inline-flex flex-col items-center gap-1 font-sans text-lg font-semibold tracking-wider text-scanora-primary uppercase sm:text-xl">
        <img
          className="scanora-brand-mark shrink-0"
          src="/favicon.svg?v=report-insight"
          width="32"
          height="32"
          alt=""
        />
        <span className="leading-none">Scanora</span>
      </div>
    </a>
  )
}
export default ScanoraBrand
