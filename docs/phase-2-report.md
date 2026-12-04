# Scanora 2.0 Phase 2 report

## Executive summary

Phase 2 refines the Scanora work area for uploading reports, reviewing selected files and following an analysis. It keeps the lens identity, sage canvas, teal controls and serif headings. The upload starts with one file picker action. Selected files show their full name, type, size and a thumbnail or PDF marker. A dedicated progress panel reports the observed task phase and gives Stop analysis a text label. File additions keep the current analysis and conversation in place until replacement is confirmed.

The frontend continues to use Phase 1 session, upload, polling, cancellation and deletion endpoints. The results column and report-grounded chat keep their existing product behavior. Phase 2 updates their styling, heading hierarchy and composer positioning for compatibility.

## What changed

| Baseline problem | Phase 2 change | Comparison |
| --- | --- | --- |
| The file picker was presented both inside the drop zone and as a second primary button. Decorative badges competed with the action. | A short editorial introduction aligns with a single upload workspace. The picker, supported formats, limits and processing disclosure are grouped. | [Desktop before](qa/phase-2/before/landing-1440.png), [desktop after](qa/phase-2/after/landing-1440.png), [mobile after](qa/phase-2/after/landing-390.png) |
| Selected file chips had little visible metadata. Content growth moved the centered workspace. | File cards show type, size and image previews or PDF markers. Full names wrap. The workspace stays anchored while selection and validation messages change. | [Selection before](qa/phase-2/before/selected-multiple.png), [selection after](qa/phase-2/after/selected-multiple.png), [validation](qa/phase-2/after/validation-error.png) |
| A disabled chat composer served as analysis progress, with an icon-only Stop. | The upload workspace shows starting, upload and observed server states with the actual report count. A labeled Stop calls the existing backend endpoint, and pending, confirmed and uncertain cancellation have separate messages. | [Progress before](qa/phase-2/before/analysis-in-progress.png), [progress after](qa/phase-2/after/analysis-in-progress.png), [pending cancellation](qa/phase-2/after/cancellation-pending.png) |
| Cancel and Replace had equal visual weight. Focus could be displaced when controls disappeared during state changes. | The shared native dialog distinguishes dismissal from confirmation. Cancel gets initial focus. The opener or current page heading takes focus when the dialog closes. | [Replacement before](qa/phase-2/before/replacement-confirmation.png), [replacement after](qa/phase-2/after/replacement-confirmation.png) |
| Reachable, labeled errors and recovery varied by state. | File validation stays beside the picker. A focused analysis alert and Retry action keep valid files available. The session status and file selection live regions update without replaying earlier success messages. | [Analysis failure](qa/phase-2/after/analysis-failure.png), [expired session](qa/phase-2/after/expired-session.png) |

The [screenshot index](qa/phase-2/README.md) pairs 18 baseline images with their Phase 2 counterparts and links three extra stress screenshots. All reports and medical values in the captures are synthetic fixtures.

## Major task status

| Task | Status | Verification |
| --- | --- | --- |
| 1. Design system | Completed and verified | Shared tokens, typography, geometry and focus styles were reviewed in Chromium. Representative contrast pairs were measured. |
| 2. Shell and landing | Completed and verified | Five matched viewport captures show the typography-led layout and visible processing disclosure. |
| 3. Upload | Completed and verified | Keyboard picker activation, drag-and-drop, multiple reports, matching MIME types, limits, errors and preservation of valid selections. |
| 4. File previews and attachments | Completed and verified | Image previews and PDF markers, broken-image fallback, object URL cleanup, full wrapping names and ten selected files at 320 CSS px. |
| 5. Loading and cancellation | Completed and verified with mocked Gemini | Real FastAPI task status and cancellation under simulated upload and cancellation delays. Unit coverage checks the completion race, request failures and stale responses. |
| 6. Application states | Completed and verified with mocked Gemini | Analysis, validation, recovery, expiry, staged attachments, replacement, deletion, and existing result/chat states. |
| 7. Responsive layout | Implemented but partially verified | Chromium at the five required widths, 320 CSS px, landscape, at 200% text size and at simulated 125%/200% layout zoom. A 390 × 418 viewport exercised keyboard-height constraints. A physical mobile keyboard and other browser engines remain unverified. |
| 8. Accessibility | Implemented but partially verified | Ten axe-core scans, contrast and target measurements, focus checks, semantics and keyboard operation passed. Physical assistive-technology use and a complete conformance audit remain unverified. |
| 9. Motion | Completed and verified in Chromium | Four animation cycles during processing, a static marker under reduced motion, and short press feedback. Drag feedback leaves geometry in place. |
| 10. Maintainability and performance | Completed and verified locally | Removed the busy chat presentation and reused native dialog logic. Browser capture compared local static bytes, and final build sizes are recorded below. |

## Components and architecture

- `App.jsx` keeps the reducer, run scope and Phase 1 session coordination. It composes the shared upload workspace and data-processing disclosure, waits for file checks before running analysis, and maps acknowledged requests to presentation states.
- `UploadArea.jsx`, `ImagePreview.jsx` and `ImagePreviewList.jsx` implement one accessible native picker trigger, drag feedback, file details, preview cleanup and managed removal focus. `reportFiles.js` aligns declared MIME checks with the existing backend.
- `AnalysisProgress.jsx` owns the labeled analysis workspace. `ScanoraDialog.jsx` shares native modal semantics and focus management across privacy, replacement and deletion.
- `AnalysisResultView.jsx` and `ReportChat.jsx` use one heading hierarchy, move the composer into the reading flow with sticky positioning, and fit long content without horizontal overflow. The chat request, grounded answer, and retry behavior remain the same.
- `index.css`, `index.html`, and `ScanoraBrand.jsx` define shared tokens, shell and focus styles, local fonts and responsive geometry. Documentation updates are in `DESIGN.md`, `README.md`, and the Phase 2 plan, report and screenshot index.
- Regression coverage changed in `App.test.jsx`, `reportFiles.test.js`, `AnalysisProgress.test.jsx` and `AnalysisResultView.test.jsx`, with new preview lifecycle coverage in `ImagePreview.test.jsx`. The security, task, backend and dependency changes in the working tree belong to Phase 1.

The independent source review found focus restoration gaps when a dialog opener or file row disappeared, a repeated upload announcement after invalid selection, and a skipped results heading level. The implementation addresses these with eligible focus fallbacks, updated live-region behavior and a corrected heading hierarchy.

## Verification

| Check | Baseline | Phase 2 |
| --- | --- | --- |
| Pytest | 263 passed, 1 deselected | 263 passed, 1 live Gemini test deselected |
| Vitest | 103 passed in 12 files | 112 passed in 13 files |
| Oxlint | Passed | Passed |
| Vite production build | Passed | Passed |
| Browser flows | Captured at 5 matched sizes | Matched flows and extra stress checks passed |
| Automated accessibility | Comparison screenshots and source inspection | 10 axe-core 4.14.1 scans with zero reported violations in the selected WCAG tags |
| Working tree whitespace | Phase 1 baseline | `git diff --check` passed |

Commands used were `backend/.venv/Scripts/python.exe -m pytest -q -c backend/pytest.ini -p no:cacheprovider backend/tests --basetemp <new temporary directory>` and, under `frontend/`, `npm test`, `npm run lint`, and `npm run build`. Pytest reported the existing Starlette TestClient deprecation warning.

Chromium verified the native picker by Enter and Space, drag-and-drop, file limits, preview fallback, removal focus, Escape and return focus, slow upload, reduced motion, report-grounded chat, foreign task rejection, cancelled and confirmed replacement, original session revocation, and Clear Session. Browser storage remained empty. No uncaught app errors were recorded. The browser, Python and axe checks used local fixtures and mocked Gemini responses. Playwright was used as the installed browser runner.

Computed contrast for primary white labels on teal was 6.05:1, supporting text on sage 5.68:1, the upload text on its quiet surface 5.84:1, the focus ring against sage 5.67:1, the control boundary against sage 3.58:1, and application error text on its alert surface 5.65:1. Chromium verified a 44 × 44 CSS px removal target with ten files selected. The audit targets the applicable criteria in [WCAG 2.2](https://www.w3.org/TR/WCAG22/).

## Performance and compatibility

The 1440 px workspace is anchored at 150 CSS px in the empty, selected and validation states. The upload target starts at 265 CSS px on desktop, compared with 403 px in the baseline. At 390 CSS px its top is 362 px compared with 364 px in the baseline. All five matched widths had zero horizontal overflow.

| Local measurement | Before | After |
| --- | ---: | ---: |
| Same-origin static resource bytes reported by Chromium | 262,525 B | 261,818 B |
| Vite JavaScript, gzip | 71.10 kB | 71.98 kB |
| Vite CSS, gzip | 7.31 kB | 6.83 kB |

The comparison uses the local production bundle with external browser requests blocked in both captures. The font CDN request was removed and the browser resolves both typefaces locally. Image rows lazily display a browser object URL and revoke it on failure or removal. No animation or component library was added.

Phase 1 remains in force. The browser demonstrated that a foreign task receives a `404`, the old bearer receives a `401` after replacement, Stop calls the authorized cancel endpoint, Clear Session removes its context, and re-analysis preserves valid staged selections until confirmation. The analysis schema, task contracts, deterministic result classification, session-only storage and medical safety copy remain compatible.

## Remaining limitations

- Keyboard-height testing uses a reduced Chromium viewport. Physical mobile keyboards, screen readers, browser chrome zoom controls and non-Chromium rendering remain unverified.
- Live Gemini and deployed provider, TLS, ingress and CORS remain outside the executed checks. Browser performance evidence concerns static local resources and layout. Provider latency and production Core Web Vitals were outside the measured scope.
- Phase 2 stayed within the scoped UI, accessibility and compatibility work. The new previews are thumbnails and PDF markers. Results tables, medical document viewers, chat streaming, accounts and production deployment remain future work.

## Completion checklist

- [x] Source, tokens, upload UI and shared components updated.
- [x] Existing analysis, chat, cancellation and session-reset flows verified with synthetic data.
- [x] Matched before-and-after screenshots captured and reviewed.
- [x] Desktop, tablet and mobile-sized Chromium checks completed.
- [x] Automated accessibility, keyboard, contrast, target-size and reduced-motion checks recorded.
- [x] Backend and frontend suites, lint, and production build passed.
- [ ] Physical mobile keyboard, screen reader and other browser-engine coverage verified.
