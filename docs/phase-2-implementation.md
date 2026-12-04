# Scanora Phase 2 implementation plan

## Baseline

The current Phase 1 working tree is the baseline. Pytest passed 263 tests with one live test deselected. Vitest passed 103 tests. Lint and the production build passed.

| Observed issue | Evidence |
| --- | --- |
| The desktop page gives the introductory badge, reassurance row and upload action comparable weight. The drop zone and the primary button open the same file picker. | [Desktop landing](qa/phase-2/before/landing-1440.png), `App.jsx` landing and `UploadArea.jsx` |
| On mobile, the upload target starts 364 px down at 390 × 844. Format limits render in noticeably smaller text than the other guidance. | [Mobile landing](qa/phase-2/before/landing-390.png), `index.css` landing and mobile rules |
| Adding files and errors shifts the vertically centered upload target up. File chips show names with no visible type, size or thumbnail. | [Multiple files](qa/phase-2/before/selected-multiple.png), [Validation](qa/phase-2/before/validation-error.png), `ImagePreview.jsx` |
| Active analysis uses a disabled chat composer, with Stop shown as an unlabeled square to sighted users. | [Analysis in progress](qa/phase-2/before/analysis-in-progress.png), `AnalysisProgress.jsx` and the busy branch in `App.jsx` |
| The replacement dialog gives Cancel and Replace the same visual weight. | [Replacement](qa/phase-2/before/replacement-confirmation.png), `index.css` button rules |

Before screenshots cover all five requested viewport sizes and the upload, task, session and results states in [the baseline directory](qa/phase-2/before/).

## Design direction

Keep Scanora's lens, sage canvas, slate type, teal actions and quiet medical-result amber. Use a single reading frame with an editorial introduction on the left and an upload workspace on the right from 1024 px. On smaller screens use a single column with the upload action in the first screen. Keep the workspace top fixed as its contents grow. Use Georgia and system sans fallbacks as local fonts throughout, and remove the existing font CDN request. Give essential privacy copy a place in the workspace before submission, with retention and medical limitations available from a labeled disclosure.

Use one file action in the empty state. After selection, make Add reports secondary and the counted analysis action primary. Show aspect-correct image thumbnails or a PDF marker, full wrapping filenames, type, size and removal actions in stable rows. Use browser object URLs only for selected image previews and release them when the row unmounts.

## Implementation and review

1. Consolidate type, space, borders, control sizes and motion in `index.css`. Update the shell and upload workspace in `App.jsx`, `UploadArea.jsx` and file row components. Maintain the existing frontend limits and align declared type checks with the backend.
2. Use a dedicated analysis panel inside the same workspace. Show only session preparation, uploading and server-reported queued or processing states. Connect the existing Stop handler, preserve selected files on failures, and show pending, confirmed and uncertain cancellation separately.
3. Share native dialog open, Escape and focus restoration behavior between privacy and confirmation. Give Cancel initial focus, use a distinct confirmation action, and keep the original results and chat until the Phase 1 deletion request succeeds.
4. Use named landmarks, labeled controls, visible focus, polite file and status announcements, near-action alerts, and normal document scrolling on the upload page. Keep the results/chat layout to shared compatibility changes, including safe-area and long-content handling. Motion is limited to short interaction cues and a small indeterminate indicator with a static reduced-motion version.
5. Verify with Pytest, Vitest, lint and production build. Repeat the synthetic Chromium journeys at the five matched sizes, then stress-test 320 px, tablet, landscape, zoom, long filenames, long medical terms, slow operations and the maximum file count. Check contrast, automated accessibility findings, native picker keyboard behavior, modal focus and recovery.

The design review boundary is clear. Session, provider, API and result-classification architecture stay in place. No new medical workflow, preview viewer, external service or runtime dependency is needed. Browser automation uses the local Chromium and Playwright fallback. Screen-reader and physical mobile-keyboard claims require separate evidence.
