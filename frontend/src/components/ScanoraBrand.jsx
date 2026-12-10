function ScanoraBrand() {
  return (
    <a href="/" aria-label="Scanora home" className="scanora-brand scanora-focus-ring">
      <div className="inline-flex items-center gap-2 font-sans text-lg font-semibold tracking-wider text-scanora-primary uppercase sm:text-xl">
        <img
          className="scanora-brand-mark h-7 w-7 shrink-0 sm:h-8 sm:w-8"
          src="/favicon.svg?v=scanora-monogram"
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
