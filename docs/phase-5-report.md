# Scanora 2.0 Phase 5 report

## Executive summary

Ask Scanora now ties each question to the current owned analysis, selects the relevant extracted measurements, and validates the buffered reply before showing it. Report answers display stored values, units, reference intervals and uncertainty in citation cards. A citation opens the existing source viewer. The composer supports editable finding drafts, stop, retry, latest-answer regeneration, copying and English, Hindi or Hinglish replies.

## Confirmed baseline

The Phase 4 chat forwarded a broad report snapshot for every question and mapped browser-provided assistant history onto provider model roles. Its provider fallback accepted malformed JSON as display text. Replies had no validated citation contract. Retry keyed failed questions by text, which made repeated wording ambiguous. The browser showed plain text and stopped the local fetch without an identity-specific server request. Baseline checks passed 314 backend and 120 frontend tests, with the live integration deselected. [Before-and-after evidence](qa/phase-5/README.md)

## Architecture and privacy

An opaque analysis ID is both the conversation binding and its version. Questions, answers and attempts have stable UI IDs. Browser state distinguishes a draft, generating question, answered question, failed response and stopped response. Sending creates a fresh generation ID. The server checks ownership, current snapshot and selected row before scheduling work. Replacement, expiry and session deletion revoke local/current actions. A successful individual report retry starts a new conversation on the updated analysis. Existing results and messages remain available during the retry.

The version 2 selection uses the selected measurement by default. An explicit same-test comparison can add related rows. General questions with no matching test or report-wide intent send no measurement rows. Named and report-wide questions can receive up to 18 rows and 12,000 UTF-8 JSON bytes. The context reports omitted and unprocessed counts. The provider receives up to eight history entries and 6,000 bytes of history, with the current question capped at 2,000 characters. Trusted instructions are a system instruction. Structured report data, untrusted history and the current question are labeled separately inside one user content message. Browser-supplied roles cannot create model or system turns. Uploaded filenames and source excerpts are excluded from the chat prompt.

The application keeps conversation messages in browser memory. Backend chat generation records are session-bound and bounded. No conversation record is stored permanently. Logs contain response category, latency and aggregate provider usage metadata from the existing provider layer. Logs omit the question, answer, medical evidence, filenames and session/context credentials.

## Reply contract and grounding

`POST /api/chat` version 2 accepts an owned `analysis_id`, request-specific `generation_id`, the message, bounded history, an optional `measurement_id` such as `source-2:1`, and an optional reply language. It returns the analysis version, generation ID, response kind, language, evidence coverage and validated citations. Version 1 preserves the plain `answer` response shape. Gemini still uses the existing model and Gemini SDK structured-output configuration. [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)

Citations must identify rows present in the authorized selected evidence. A finding-scoped report response must cite its selected measurement. The app obtains source identity, measurement ordinal and page from the snapshot. It rejects stale or unknown references and reports containing no citations. The browser verifies the returned generation and analysis identifiers and resolves every citation against the same results model. Duplicate names remain distinct. The source dialog works with retained originals and preserves structured evidence if the original is unavailable.

Application-owned report prose describes native-text matches, partial support, conflicting evidence and unavailable verification. Where available, it includes a separately labeled, curated explanation for a recognized lab test. The citation renders stored measurement values, comparison operators, units, printed ranges, independent verification status and original flags. A source conflict cannot restore a withheld comparison. Curated lab definitions are based on general educational references. [MedlinePlus on complete blood counts](https://medlineplus.gov/lab-tests/complete-blood-count-cbc/) · [MedlinePlus on lab results](https://medlineplus.gov/lab-tests/how-to-understand-your-lab-results/)

## Safety and delivery

The system instructions permit education and prohibit personalized diagnosis, prescribing, medication changes and false reassurance. A narrowly recognized personal diagnosis or medication request routes to a fixed boundary response. The urgent category uses fixed guidance to contact local emergency services without assigning a number. It relies on the candidate response category for possible urgency and does not infer urgency from reference-range deviations. English, Hindi and Hinglish safety copy is application-owned. Generated education and information-limit text passes schema, numeric and selected phrase checks, and explicit reply-language mismatches are rejected. These checks do not independently validate every educational statement or detect every unsafe request.

Provider output is buffered and checked as a complete response. No progressive provider tokens are shown. Invalid JSON, bad citations, blank answers and blocked output never become completed replies. The Markdown renderer uses a pinned React library, disables raw HTML and external resources, and makes provider link labels inert. Structured report source buttons are application controls. The Markdown code loads only when an answer is displayed.

One generation at a time is allowed per analysis, with existing process-wide provider and chat limits. Stop cancels the browser wait and sends an authorized generation-specific cancellation. A late result cannot publish after that generation has stopped. Retries wait for stop acknowledgement or timeout. The interface describes application cancellation without claiming that an already submitted Gemini request was terminated.

## Conversation interactions

- Suggested and finding-specific questions fill an editable composer. A finding remains selected until Clear finding or a new selection. Typed text is preserved when another finding is selected until the user accepts that draft.
- Retry reuses the question identity and sends a fresh attempt. Regeneration is offered for the latest answer, keeps its prior conversation prefix, and replaces the existing answer only after a validated success.
- Revise question copies an earlier question to the composer as a new turn. Existing messages are preserved. Copy answer uses the displayed answer and meaningful source fields without credentials or internal identifiers.
- The composer uses Enter to submit and Shift+Enter for a new line. Enter during IME composition does not submit. Reply language defaults to matching the question and can be set to English, Hindi or Hinglish.

## Implementation and verification

| Area | Modified |
| --- | --- |
| Backend conversation | `main.py`, `session_state.py`, `services/report_chat.py`, `services/gemini_service.py` |
| Frontend conversation | `ReportChat.jsx`, `ChatAnswer.jsx`, `ChatMarkdown.jsx`, `chatConversation.js`, `AnalysisResultView.jsx`, and shared CSS |
| Dependencies | Added pinned `react-markdown@10.1.0`, isolated in a lazy bundle. The package install audit found zero known vulnerabilities. Python dependencies are unchanged. |
| Evaluation and QA | Versioned offline cases, benchmark, API and frontend regression tests, and a Chromium harness using the fake Gemini SDK. |

The backend suite passed 335 tests with `python -m pytest -q -p no:cacheprovider --basetemp <fresh-path>`. The live SDK test was deselected. The existing Starlette/httpx deprecation warning remains. The offline runner, `python -m evaluation.chat_runner --benchmark`, passed 18 authored cases. Its synthetic 400-row context projected to 356 bytes for a selected finding and the mocked benchmark measured 32.16 ms median and 43.85 ms P95. [Evaluation outcomes](phase-5-evaluation.md)

The final frontend run, `npm test -- --maxWorkers=4`, passed 124 tests in 15 files. An earlier concurrent run timed out in an existing polling test. The suite passed with four workers without extending the test timeout. Lint and the production build passed. The build emitted 265.88 kB of main JavaScript (81.48 kB gzip), 43.08 kB of CSS (8.47 kB gzip) and a lazy 118.28 kB Markdown chunk (35.70 kB gzip).

The browser compared five matched widths from 320 to 1440 CSS px and exercised identity-scoped sends, validated source navigation, buffered responses, reflow, cancellation, retry, analysis replacement through a report retry, and expiry. It reported zero uncaught page errors and zero violations in four scoped axe scans. Browser and automated tests checked earlier Phase 1–4 session, analysis and document behavior. [QA screenshots and method](qa/phase-5/README.md) · [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Phase 5 checklist

| Task | Status |
| --- | --- |
| Conversation, ownership and analysis version | Completed and verified with API and lifecycle regressions. |
| Prompt boundary, context selection and history | Completed and verified with captured mock SDK requests and budget tests. |
| Structured reply, citations and source navigation | Completed and verified with validation tests and Chromium. |
| Verification-aware explanations | Completed and verified against the Phase 4 status fixtures. |
| Medical safety | Implemented but partially verified. Fixed safety paths and seeded failures passed offline. Real-model behavior remains unverified. |
| Markdown and conversation layout | Completed and verified with rendering tests and scoped Chromium QA. |
| Suggestions and finding-specific drafts | Completed and verified with explicit-send and source identity checks. |
| Delivery and cancellation | Completed and verified with buffered replies and generation cancellation. Direct streaming is not applicable to this design. |
| Retry, regenerate, revise and copy | Completed and verified with latest-answer replacement, preserved history and explicit copy. |
| Language, reflow and accessibility | Implemented but partially verified through scoped Chromium, axe and IME tests. Physical devices, other browsers, and assistive technology remain outstanding. |
| Offline evaluation, performance and logs | Completed and verified for synthetic fixtures and local performance. Live latency, usage and cost remain unmeasured. |

Live Gemini was not used during Phase 5. Production readiness, clinical validation, third-party medical retrieval, OCR and distributed deployment remain outside this implementation.
