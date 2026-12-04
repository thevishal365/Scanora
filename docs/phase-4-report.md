# Scanora 2.0 Phase 4 report

## Executive summary

Scanora now checks supported native PDF rows independently of Gemini, records evidence per field, and stops comparing a measurement when independent evidence contradicts a required field. The pipeline runs a bounded number of reports in parallel, publishes backend-confirmed progress, preserves successful reports when a provider response fails, and can retry one failed original file.

The first change addressed the Phase 3 live-test incident. Pytest now disables dotenv, removes inherited credentials, blocks provider construction and nonlocal network calls, and deselects live tests regardless of marker selectors. Vitest blocks unmocked fetch and XMLHttpRequest calls. Browser QA replaces the Gemini SDK with a synthetic fixture client. The optional live runner requires separate credentials, explicit authorization and request, document and byte caps. No live Gemini request was executed in Phase 4.

## Confirmed baseline problems

- Pytest's marker expression could be overridden and a dotenv key activated the integration test.
- The extraction loop was sequential. A malformed response for one report discarded any earlier successes.
- Source filenames and pages were carried through from Phase 3, but snippets and measurement-level page claims came from Gemini. The backend could not distinguish independent support from extracted text.
- The pre-existing context had no one-report retry or backend-confirmed per-report progress. The browser reported only its task phase.

## Extraction, inspection and evidence

Prompt version 4.0 keeps the existing model and structured-output SDK contract. It explicitly requires original row order, qualifiers and precision, forbids borrowing neighboring fields or choosing a demographic range by inference, and keeps summaries limited to extraction observations. Document instructions and embedded data remain untrusted. The backend validates report IDs and ignores provider-supplied derived status. Truncated, safety-blocked, malformed and empty responses have sanitized outcomes. [Gemini structured output documentation](https://ai.google.dev/gemini-api/docs/structured-output)

Upload integrity checks still enforce the 10 MiB per file and 30 MiB combined caps, recognized image formats, image dimension limits and the 100-page PDF limit. An encrypted PDF gets an explicit password message. The optional native text pass reuses locked pypdf. It inspects up to 24 pages, 192 KiB decoded page streams, 4,000 operations per page and 64,000 characters per document. It admits at most two parsing jobs and retains admission until the underlying job actually exits. A timed-out await falls back to unavailable. A running synchronous parser can briefly outlive its await. There is no new OCR dependency or external document service. [pypdf text extraction and resource limits](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)

Native evidence is restricted to a conservative PDF page profile with standard fonts, simple drawing operators, supported colors, on-page text geometry and no ambiguous overlapping text. The matcher requires explicit field boundaries in an associated row. It also compares units, operator and bounds without fuzzy numeric matching or unit conversion. It rejects wrapped, duplicate or ambiguous candidates. An impossible page can be flagged from the verified page count. Raw model data and independent excerpts remain separately available. PDF native text and browser-rendered pages are distinct evidence surfaces, so the UI names the text match explicitly and gives users the original to inspect.

| Status | Meaning |
| --- | --- |
| `source_matched` | One eligible native PDF row supports the claimed source, page and required printed fields. |
| `partially_matched` | An eligible source row supports some fields. Other claims could not be confirmed. |
| `not_independently_verified` | Native text was available but no unique field-associated row could be established. |
| `verification_unavailable` | The document, parser limits or available capacity did not supply eligible native text. |
| `source_conflict` | An independently supported field or the PDF page count contradicts the extraction. |

A conflict in test identity, value, qualifier, unit, range or attribution makes the printed-range comparison unevaluated and removes the interval graphic. A flag disagreement is shown separately when the underlying comparison is still supported. The numerical evaluator also recognizes explicitly delimited open and closed intervals and abstains when a reference unit has no compatible measurement unit. It preserves the printed text. A source match concerns transcription and does not imply a clinical conclusion.

## Provider reliability, progress and retry

`SCANORA_REPORT_CONCURRENCY` defaults to 2 and accepts 1–4. `SCANORA_PROVIDER_CONCURRENCY` defaults to 4 and accepts 1–8. The second cap covers active provider attempts across analyses and chat in the same process. The application shares attempt permits and releases them before retry backoff. It preserves upload order using fixed result slots. The SDK is configured for one attempt, while the service retries transient errors up to three times with exponential backoff and jitter. Permanent authorization, quota and request errors do not trigger retries. Each attempt is capped at 120 seconds and the task's execution deadline remains authoritative.

After upload, reports move through queued and processing into completed or failed. A task with successes and failures becomes `partially_completed`, and a task with only failed reports returns an overall error. Cancellation suppresses publication of partial results and stops local work. The app cannot confirm what the provider already received. Invalid input files still fail upload validation before the provider batch starts.

The results view lists failed filenames and sanitized reasons and reconciles counts against the successful reports. A retry uploads one browser-held file to the existing upload route and checks its bytes against the original failed upload's session-local digest. A user can reselect that original if the browser file is unavailable. Concurrent repeats are rejected, and a lost successful response can recover the existing retry snapshot without another extraction. Successful reports keep their original IDs and order. The retry snapshot gets a fresh chat context, inherits the prior expiry, and excludes prior chat drafts and history. After loading it, the browser requests deletion of the prior snapshot. If that request is interrupted, the prior snapshot remains immutable, owner-scoped and subject to its original expiry or Clear Session.

## API, files and deployment

| Area | Phase 4 changes |
| --- | --- |
| Analysis status | Adds `partially_completed`, progress counts and sanitized `failed_reports`. Existing completed response fields remain compatible. |
| Extracted data | Adds report-level `source_text_status` and per-measurement `verification` with field states, an optional independent page and excerpt, and a machine-readable reason. |
| Retry | Optional `X-Scanora-Retry-Task` and `X-Scanora-Retry-Source` upload headers reference an owned partial snapshot. Payload byte limits and authorization are unchanged. |
| Backend | `main.py`, `session_state.py`, `config.py`, `report_upload.py` and the analysis, provider, parser, document text and evidence modules. |
| Frontend | `App.jsx`, `resultsModel.js`, results, progress and source components, shared CSS and test isolation. |
| Evaluation and tests | Offline and gated live runners, a reproducible synthetic dataset, the mock benchmark and Chromium fixture harness, plus backend and frontend regression tests. |

The text pass uses the existing pypdf 7.2.0 lock and the preview retains the existing PDF.js worker. Operations logs include category, attempt time, aggregate report counts and provider-reported token counts. Missing counts remain distinguishable from zero. Logs exclude document contents, filenames, evidence, credentials and session identifiers. The chat provider receives verification state, field statuses and the count of unprocessed reports. Original bytes and independent source text have no permanent store. Digests, selected evidence excerpts and contexts are session-scoped. The deployment still requires a single worker and replica because session ownership and task state are in process memory.

## Tests, performance and browser QA

- Backend default suite used `python -m pytest -q -p no:cacheprovider --basetemp <fresh-path>` with synthetic inherited credentials. It passed 314 tests. The live test was deselected, including under explicit live-marker collection. One existing Starlette/httpx deprecation warning remains.
- Frontend `npm test` passed 120 tests across 14 files. `npm run lint` and `npm run build` passed. The production results bundle was 257.26 kB (79.15 kB gzip) and CSS was 41.17 kB (8.20 kB gzip). PDF assets remain lazy.
- Offline evaluation exercised generated PDF and raster fixtures and seeded source conflicts. In the controlled eight-file workload, median elapsed time was 532.8 ms before parallel processing and 266.3 ms with two slots. Both runs made the same number of mocked requests. [Evaluation report](phase-4-evaluation.md)
- The Chromium fixture server ran the production build with a fake Gemini SDK. The browser verified progress, partial completion, one-file retry, source comparison, page navigation, chat drafts, cancellation, replacement, expiry and deletion. Five viewport widths passed, with zero violations across six scoped axe scans and zero uncaught page errors. [Browser QA evidence](qa/phase-4/README.md)
- Dependency checks found no broken Python requirements with `pip check` and no known production npm advisories with `npm audit --omit=dev`. The dependency locks needed no changes.

## Review and remaining verification

The source review found parser queue retention, unchecked visible text geometry, an unrecoverable lost retry response, unsafe page conversion and a dispatch race after a quota failure. The implementation now bounds admission until real parser completion, rejects uncertain PDF profiles, recovers completed retry snapshots, caps page conversion and rechecks fatal batch state immediately before dispatch. Regression coverage exercises these paths.

Live provider accuracy, latency, usage, cost and production account configuration remain unverified. Complex or scanned documents often cannot be independently verified. The native pass does not perform OCR, compare pixels, or certify what is visibly printed in every PDF viewer. Physical devices, assistive technology, Safari, Firefox, production ingress and load, and peak memory remain outside the verified matrix. Phase 1 ownership and cleanup, Phase 2 controls, and Phase 3 results and local preview are covered by the offline regressions and the scoped Chromium run.

## Phase 4 checklist

| Task | Status |
| --- | --- |
| 1. Offline test isolation | Completed and verified. |
| 2. Extraction contract | Completed and verified with mocked structured responses. |
| 3. Document assessment | Completed and verified for supported formats and bounds. |
| 4. Independent text acquisition | Completed and verified for the supported native PDF profile. OCR is out of scope. |
| 5. Field evidence checks | Completed and verified against exact, ambiguous and contradictory fixtures. |
| 6. Verification states | Completed and verified in schema, tests and browser rendering. |
| 7. Deterministic evaluation | Completed and verified with explicit boundaries and conflict abstention. |
| 8. Provider reliability | Completed and verified with SDK mocks and cancellation tests. |
| 9. Parallel processing | Completed and verified with ordering, concurrency and cleanup tests. |
| 10. Partial success | Completed and verified for extraction failures. |
| 11. Per-report retry | Completed and verified for owned originals and lost response recovery. |
| 12. Progress | Completed and verified with observed backend counts. |
| 13. Evaluation fixtures | Completed and verified with generated documents and seeded mock errors. |
| 14. Metrics | Completed and verified for the reported fixture outcomes and denominators. |
| 15. Evaluation modes | Offline completed and verified. Live implemented but partially verified through opt-in and workload guard tests. |
| 16. Benchmark | Completed and verified for controlled scheduling. Live performance remains unmeasured. |
| 17. Observability | Completed and verified for sanitized application instrumentation. Live usage and billing remain unmeasured. |
| 18. Results integration | Completed and verified in scoped Chromium and axe checks. Broader compatibility remains unverified. |
| 19. Dependencies and architecture | Completed and verified with the existing locked libraries and documented process limits. |

The software changes and verification stay within Phase 4.
