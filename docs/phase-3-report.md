# Scanora 2.0 Phase 3 report

## Executive summary

The report workspace shows what Scanora extracted, how each result compares with its extracted printed reference range, and where it came from. Findings highlights out-of-range comparisons and original flags that merit review. All results makes every extracted measurement searchable. Source documents and the per-row View source action open originals from the current browser session when available. Explain this finding prepares an editable question in the existing educational chat.

## Original issues and existing data

The Phase 2 interface flattened attention-worthy rows into one list, omitted within-range and qualitative results, and gave unreadable or unevaluated rows little visibility. Its classification let a printed flag take precedence over a numerical comparison, so users could not see disagreement. Completed analyses discarded the browser's original files. These issues were observed in the baseline and traced to the existing result view, evaluation helper and completed-analysis transition. [Before-and-after gallery](qa/phase-3/README.md)

The validated backend model already provided ordered source IDs, filenames, a measurement name, printed value, unit, reference text, extraction status, printed flag, and optional extracted page and evidence. Report dates, verified report types, and independently verified coordinates were unavailable. Phase 3 preserves source and measurement order, gives each row an identity derived from its source and original ordinal, and avoids merging duplicate test names.

## Counts and medical semantics

The overview counts each extracted row once as within range, outside range, qualitative, or unable to evaluate. Above and below contribute to the outside total. Flagged rows and established conflicts are counted separately and may overlap any applicable bucket. Report counts and overview totals come from the same presentation model. Search, filters and pagination apply to the visible rows while totals continue to describe the full analysis.

| Status | Meaning |
| --- | --- |
| Within printed reference range | The extracted value or qualified interval falls within all usable printed bounds. |
| Above or below printed reference range | The extracted numeric information establishes that position relative to a printed bound. |
| Qualitative result | The result is recorded as text or a grade, such as Negative, Reactive, Indeterminate or 1+. |
| Unable to evaluate | A comparison is unavailable with an accompanying explanation for missing, unreadable, ambiguous or incompatible information. |

Report flags are displayed as recorded and recognizable directional flags can establish a disagreement with the comparison. Generic symbols retain their text without an assigned direction. The presentation preserves printed precision, operators, units and interval text. The numeric parser handles supported scientific notation and Unicode minus for comparison while preserving the display text. It distinguishes unit prefix case, recognizes common litre and micro symbols, and rejects recognized approximation and demographic qualifiers as numeric units. The comparison describes the extracted printed interval. The interface makes no diagnosis, medical urgency rating, or judgment about the user's health.

## Reference graphic

Only an exact numeric value with a known compatible unit and an inclusive, two-sided nonzero interval can receive a graphic. Positions inside the interval use `(value − lower) / (upper − lower)`. Positions outside use labeled side zones, whose distance carries no numeric meaning. The raw text and comparison label are available in every case. Censored results, open or one-sided thresholds, equal endpoints, unclear or incompatible units and ambiguous bounds use the textual presentation. The graphic has an accessible description that includes the status, value and reference text.

## Original sources and chat

The viewer links validated `source-N` identifiers to the exact corresponding submitted browser `File`. Each preview distinguishes model-extracted evidence and page attribution from the original. When the page exists in a PDF, it opens there. Otherwise the viewer starts at the first page and shows the attribution limitation. Missing evidence and unavailable originals have explicit text states. Images and local downloads use temporary object URLs. PDF rendering uses the lazy `pdfjs-dist` **6.5.438** dependency and its same-origin worker. The viewer renders a bounded page canvas with page navigation and zoom. [Mozilla PDF.js API](https://mozilla.github.io/pdf.js/api/draft/module-pdfjsLib.html)

Closing the viewer revokes its object URL and tears down PDF work. Canceling replacement preserves the analysis and its originals. Confirming replacement, clearing, expiry or leaving the page releases the prior browser references. Phase 3 uses the existing upload path and takes no server-side document copy for preview. Browser file objects and signed session credentials are excluded from persistent storage.

The chat action shows the selected value, unit, reference and relevant uncertainty beside the draft. The generated question contains only app-generated text and the validated report ID and measurement ordinal. Gemini already receives the corresponding extracted fields in the untrusted report context. Draft review and explicit send stay in the existing chat flow. Session authorization, history, refusal and safety handling use the existing controls.

## Implementation surface and API

| Area | Files and changes |
| --- | --- |
| Deterministic evaluation | `backend/services/measurement_parser.py`, `result_evaluator.py`, `analysis_schema.py`, `gemini_service.py`. Add comparison and flag metadata and guide chat to the selected report and ordinal. |
| Results and sources | `frontend/src/resultsModel.js`, `App.jsx`, `components/AnalysisResultView.jsx`, `ResultMeasurement.jsx`, `ReportSourceViewer.jsx`, `PdfReport.jsx`, `ScanoraDialog.jsx`, `index.css`. Add grouped presentation, bounded rendering and local source handling. |
| Chat | `frontend/src/askAboutFinding.js`, `components/ReportChat.jsx`. Add finding selection and safe draft preparation. |
| Tests and documentation | Backend evaluator tests, frontend adapter, finding-prompt, result workspace and app tests, plus the implementation plan and evidence gallery. |

Analysis status responses add `comparison_status`, `comparison_reason`, `report_flag`, `flag_conflict`, and nullable `range_position` to each validated measurement. Backend computes these after provider parsing. `evaluation_status`, analysis and chat routes, upload limits, authentication and task identity remain compatible with their previous contracts. The PDF dependency adds page-level original inspection and is fetched only when viewing a PDF. The locked package was installed with an npm audit result of zero known vulnerabilities at install time.

## Verification

| Check | Command or method | Result |
| --- | --- | --- |
| Backend | From `backend`, `python -m pytest -q -m "not integration" -p no:cacheprovider --basetemp <fresh-temp-path>` | 286 passed, one live integration deselected. One existing Starlette/httpx deprecation warning. |
| Frontend | From `frontend`, `npm test` | 118 passed across 14 files. |
| Lint and production build | From `frontend`, `npm run lint` and `npm run build` | Both passed. |
| Browser | Headless Chromium and Playwright against a local production build and mocked Gemini | Passed the results, source, chat, replacement and clear-session flows. No uncaught page errors. |
| Automated accessibility | axe-core 4.14.1 against rendered Chromium states, scoped to WCAG 2.x A and AA rule tags | Zero reported violations across the six scanned states. |

The first backend verification command used the wrong marker for the live Gemini test. That test attempted a request with the repository's synthetic PDF and returned an upstream error. The verified run excluded the test using its `integration` marker. No successful live provider response was observed. All browser runs used mock provider methods and blocked nonlocal requests.

Chromium checked 320, 390, 768, 1024 and 1440 CSS px viewport widths with reduced motion enabled, plus a 200% CSS zoom reflow scenario. The results views had no full-page horizontal overflow in these checks. The run verified duplicate-name filtering by source, the conflict filter, the no-matches state, access to the final result in a 380-row fixture, and image and PDF previews. The PDF fixture opened on attributed page 2, rendered content into the canvas and navigated back to page 1. The browser exercised Escape and restoration of focus to the source opener, chat composer focus, a user-initiated chat request, cancellation and confirmation of replacement, and clearing session storage and returning to upload. A shortened result lifetime confirmed that the open image viewer unmounted on expiry. Source-unavailable QA used a response without a source identifier and a measurement without page or evidence metadata.

Axe scanned the desktop and 320 px findings views, All results, uncertainty, the original image dialog and the PDF dialog. Its first pass caught a mismatch between visible page text and the source button's accessible name. The final run passed after the label included that text. Screenshot review also checked the desktop overview and grouped findings, 320 px layout, interval graphic, mobile source fallback and focused chat draft. [Screenshot gallery](qa/phase-3/README.md) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Performance

The Phase 2 main bundle was 230.48 kB (71.98 kB gzip) and CSS was 31.33 kB (6.83 kB gzip). In Phase 3 the main bundle is 250.83 kB (77.40 kB gzip) and CSS is 40.76 kB (8.15 kB gzip). The PDF renderer adds a separate 446.45 kB chunk (134.39 kB gzip) and a 1,271.91 kB worker. Chromium confirmed the main and results flows did not request either PDF asset before opening a preview.

On the local test server, encoded same-origin resource bodies excluding API calls totaled 261,818 bytes on the baseline results page and 291,598 bytes in Phase 3. These totals reflect local asset serving without production compression. The baseline large fixture rendered 190 attention bullets and 264 document nodes. Phase 3 renders 24 measurement rows and 872 document nodes on the first page of the 380-result fixture. The extra elements carry per-row values, flags, semantics and actions. All 380 rows were available to search. In the final Chromium run, Playwright observed the next page in 83 ms and a search for the last row in 35 ms. Both observations include automation overhead. Production load, low-end hardware and Core Web Vitals remain unmeasured.

## Compatibility and limits

- **Phase 1.** The same private session, source ownership, task authorization, report upload validation and replacement/deletion flows are used. Additive metadata and local previews require no new endpoint or persistent sensitive storage.
- **Phase 2.** The results workspace uses the existing design tokens, dialogs, file controls, accessible focus style and chat/error patterns. The matched captures show the change in information density and navigation.
- **Extraction and comparison.** Gemini can omit or misread measurements, ranges, evidence and page numbers. The deterministic parser supports a defined subset of numeric formats and units. Complex lab-specific ranges, applicability rules and unit conversions remain outside that subset. A missing comparison or unrecognized flag does not establish a normal result.
- **Source viewer.** Images and PDF canvas pages are visual previews. Scanned, encrypted or complex PDFs, PDFs with custom fonts, and browser memory limits can affect preview fidelity. Extracted text when available and local download give users additional ways to inspect the source. The preview provides unordered pixel content with a page label and does not supply a PDF reading order or verified highlight.
- **Verification debt.** Physical mobile devices, Safari, Firefox, native browser zoom, assistive-technology end-to-end testing, production and live model extraction or reply quality were outside the final verified matrix. The scoped axe and keyboard checks do not establish WCAG conformance.

## Phase 3 checklist

| Task | Status and evidence |
| --- | --- |
| 1. Results workspace | Completed and verified in Chromium across five widths. |
| 2. Analysis overview | Completed and verified with reconciliation and grouped result model tests. |
| 3. Presentation model | Completed and verified with backend comparison and frontend adapter tests. |
| 4. Report grouping | Completed and verified with duplicated test names across two sources. |
| 5. Findings | Completed and verified with flags, above/below and no-findings fixtures. |
| 6. Reference-range graphic | Completed and verified through interval eligibility tests and Chromium comparison captures. |
| 7. All results | Completed and verified with search, measurement status, report and flag filters and pagination. |
| 8. Uncertainty and conflicts | Completed and verified with unreadable, missing, qualitative and conflicting fixture results. |
| 9. Source provenance and originals | Completed and verified for local images, the synthetic two-page PDF and the unavailable case. Broader browser and document compatibility remains unmeasured. |
| 10. Finding-specific chat | Completed and verified through the draft and mocked request flow. Live reply quality remains unverified. |
| 11. Terminology | Completed and verified in rendered results and accompanying copy. |
| 12. Accessibility and responsive behavior | Implemented but partially verified. The stated Chromium, axe and keyboard checks passed. Device and assistive-technology checks remain outstanding. |
| 13. Architecture and performance | Completed and verified for chunking, bounded rendering and the synthetic results flow. Production performance remains unmeasured. |

The implementation remains within the Phase 3 scope.
