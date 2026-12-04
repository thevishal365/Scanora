# Scanora 2.0 Phase 1 report

## Executive summary

Scanora now issues an opaque bearer for each anonymous session, enforces ownership on every analysis and chat operation, and keeps report context in bounded temporary process memory. Stop cancels the Scanora worker, and Clear Session revokes the session and removes its analysis and chat context. The browser holds report data and chat in memory. New attachments are staged without dropping a completed result or conversation.

The local implementation passed 263 backend tests, 103 frontend tests, lint, the production build, and desktop and mobile Chromium checks with synthetic reports. The live Gemini test was deselected. The production provider account, terms applicability and deployed TLS, CORS and ingress settings remain unverified.

## Task status

| Task | Status | Evidence |
| --- | --- | --- |
| 1. Secure sessions and task ownership | Completed and verified | Two anonymous sessions exercised missing, tampered, expired and revoked credentials and foreign task lookup, cancellation, deletion and upload. Chromium confirmed owner isolation and revocation. |
| 2. Opaque analysis context and browser storage | Completed and verified | Random credentials, owner-scoped lookup, forged and expired context rejection, chat grounding and legacy-storage removal passed automated checks. |
| 3. Retention and cache removal | Completed and verified | Repeated identical uploads call the mocked provider separately. The idle sweep, session expiry, task deletion and session deletion removed application-controlled results and context. |
| 4. Task cancellation | Completed and verified | Tests covered cancelled reservations, idempotence, provider requests and retry delays, both cancellation/completion orderings, upload parser accounting and a failed Stop request. Chromium exercised the actual cancellation API from the composer. |
| 5. Upload and observability hardening | Completed and verified locally | Tests covered production configuration, CORS, pre-body authorization, declared and streamed body limits, truncated multipart data, format/MIME checks, image and PDF limits, rate limiting and sensitive data in errors or logs. Production ingress configuration still needs verification. |
| 6. Dependency locking | Completed and verified | A clean `npm ci` and a fresh CPython 3.14 virtual environment installed successfully. Both advisory scans reported zero known findings at verification time. |
| 7. Attachments and session reset | Completed and verified | Vitest and Chromium covered staging, keyboard cancellation, conversation preservation, explicit replacement, upload failure or expiry and Clear Session. The frontend retains the current view when it cannot confirm deletion. |
| 8. Privacy disclosure | Implemented but partially verified | The UI and docs describe data transfers, configured retention, deletion and educational limits. Official Gemini terms were checked. Their applicability to Scanora's production project and audience remains unverified. |

## Confirmed original problems and changes

- Analysis tasks could be read by task ID alone via a URL. Status now takes a task ID in a POST body and checks the session bearer. Cancel and delete use the same ownership checks.
- The old signed analysis credential contained Base64-readable medical data and could derive its signing key from the provider key. Chat now resolves an opaque ID through a session-owned record. The old signing module and secret setting have been retired.
- A shared extraction cache retained derived reports across sessions. It was removed. Lifespan cleanup enforces expiry without waiting for subsequent requests. Report context and the completed task share one in-memory result.
- Stop formerly aborted browser activity while Gemini work continued locally. The browser now reserves a task before upload, aborts its local run and sends an authorized cancel call. State transitions are synchronous on the event loop. A cancelled task cannot publish a late result.
- Multipart parsing preceded the previous limits. The API now authenticates private requests before consuming the body, limits declared and streamed bytes, and applies admission and deadline limits. It verifies multipart completion, exact file formats, image dimensions and PDF structure. PDF page-tree traversal and decoded streams have explicit budgets. Parser work stays counted until the underlying thread exits.
- Provider exceptions and upload errors could expose details supplied by users or the provider. Errors now use fixed user-facing messages, and logs record generated request correlation IDs, HTTP status, duration, task states and fixed provider error categories. Existing document-as-data instructions and disabled Gemini tools are applied to extraction and chat.
- The frontend persisted analysis and chat in browser storage and used an analysis credential in chat keys. The updated app purges its legacy keys, uses memory for the active view and explicitly confirms replacement and deletion. The selected replacement files are the only files submitted on replacement.
- Python dependencies previously floated. The new constraints file pins the resolved runtime and test dependency graph. The npm lock updates Vite, Vitest, source-map-js and undici for advisory fixes.

## Architecture and API

The anonymous session uses a 256-bit random bearer sent in the Authorization header. The static frontend and API can run on separate origins using an exact HTTPS CORS allowlist. Browser requests omit credentials automatically supplied by the browser. The frontend sends task IDs in JSON or the upload reservation header and uses non-cacheable API responses.

| Contract | Behavior |
| --- | --- |
| `POST /api/session` and `DELETE /api/session` | Issue or revoke the bearer. Session creation returns configured expiry values. Deletion removes owned state and requests cancellation of active work. |
| `POST /api/analyze/reserve` and `POST /api/analyze` | Reserve a queued task, then upload multipart report files. The upload accepts an optional `X-Scanora-Task` header and returns `202` with the queued status. |
| `POST /api/analyze/status`, `/api/analyze/cancel`, `/api/analyze/delete` | Accept `{"task_id":"…"}`. The old GET status URL is retired. Retrying cancellation returns the terminal state, and a completed result wins once published. |
| `POST /api/chat` | Same request and answer shape with an opaque `analysis_id`. An unavailable or foreign context returns `404`. Filename display labels are excluded from model chat context. |
| `GET /api/privacy` | Returns the configured result and session lifetimes in seconds. |

An unused session or reservation expires after 60 seconds. Uploads have a 90-second deadline. The analysis execution deadline defaults to 900 seconds. Completed results and chat context default to 1,800 seconds within a 3,600-second session. Failed, cancelled and expired task markers live for up to 60 seconds. The sweep interval defaults to 15 seconds, and the API checks expiry at access. In-memory limits include 512 sessions, 128 task records, 12 tasks per session, four uploads, four analysis workers, eight chat workers, 64 in-flight API requests and 1 MiB per published result.

## Modified files

- Backend lifecycle and hardening in `backend/main.py`, `backend/config.py`, `backend/session_state.py` and `backend/report_upload.py`.
- Gemini extraction and chat in `backend/services/gemini_service.py` and a comment update in `backend/services/analysis_schema.py`. The signed-token implementation in `backend/services/analysis_token.py` was retired.
- Backend coverage in `backend/tests/conftest.py`, `helpers.py`, `test_private_sessions.py`, `test_request_protection.py`, and the existing analysis, chat, error, retry, caching, source provenance, rate-limit and upload-limit test modules.
- Browser API and state in `frontend/src/App.jsx`, `api.js`, `appState.js`, `chatStorage.js`, `components/AnalysisResultView.jsx`, `components/ReportChat.jsx` and `index.css`. Updated Vitest coverage in `App.test.jsx`, `appState.test.js` and `chatStorage.test.js`.
- Reproducible installs in `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/requirements.lock.txt`, `frontend/package.json` and `frontend/package-lock.json`.
- Setup, deployment, privacy and project documentation in `.env.example`, `README.md`, `frontend/README.md`, `DESIGN.md` and the two Phase 1 documents.

## Verification

| Command or check | Observed result |
| --- | --- |
| Baseline Pytest | 242 passed, one live Gemini test deselected. |
| Baseline Vitest, lint and production build | 99 passed and two failed. The stale attribution expectation and attachment-storage failure were recorded. Lint and build succeeded. |
| `python -m pip install -r backend/requirements-dev.txt` and `python -m pip check` | Fresh CPython 3.14.10 environment installed successfully. Pip reported no broken requirements. |
| `python -m pytest -c backend/pytest.ini -p no:cacheprovider backend/tests --tb=short --basetemp <new temp directory>` | 263 passed, one live test deselected. Starlette emitted a TestClient warning for its existing httpx compatibility path. A fresh temp directory avoided stale Windows Pytest-directory permissions. |
| `npm ci` and `npm audit --audit-level=low` | Clean install succeeded. Zero vulnerabilities reported after updates. npm 10.9.9 installed the final lock. npm 11 resolved the security updates after npm 10's resolver failed. |
| `pip-audit --disable-pip --no-deps -r backend/requirements.lock.txt` | No known vulnerabilities found in the pinned versions checked. |
| `npm test` | 103 tests across 12 files passed with Vitest 5.0.3. |
| `npm run lint` and `npm run build` | Both passed. Vite 8.2.4 generated the production bundle. |
| `git diff --check` | Passed. |

Playwright drove headless Chromium against the production React bundle and a local Uvicorn server using synthetic PDFs and mocked Gemini responses. Both 1280 × 800 and 390 × 844 passed checks for the disclosure and configured retention, upload, analysis and findings, foreign task rejection, report-grounded chat, staged attachments, confirmation focus and Escape, confirmed replacement, active Stop, Clear Session, empty browser storage and horizontal fit. No uncaught browser errors were recorded. The local browser check used a same-origin setup. Cross-origin authorization was covered by automated CORS tests.

The defensive source review identified multipart completion, parser slot accounting, pre-body authentication and chat disconnect timing as risks. Each was addressed. Test coverage pairs these regressions with endpoint and browser behavior. The review used project-native checks and a Codex review agent. Claude Code outside review was unavailable.

## Deployment, migration and remaining risks

- Configure `SCANORA_ENV=production`, exact HTTPS frontend origins, a valid provider key/model and the frontend's HTTPS backend URL. Run one worker and one replica. A restart or replacement of that process invalidates existing credentials, reports and active work.
- Release the frontend and backend together. Old clients call the retired task URL and have no session bearer. The updated frontend clears legacy storage on load. Reverting to the previous backend would reintroduce signed readable analysis credentials and shared caching.
- Scope proxy trust to the actual ingress. Enforce body and connection limits at ingress and keep Authorization, request bodies, filenames and query strings out of infrastructure logs. Verify these settings on the deployed platform.
- Starlette can spool larger uploads to OS temporary files during parsing. Scanora closes those files after upload processing. Parser bounds reduce resource use, and synchronous parser threads may continue until validation exits after a cancellation. The API keeps their upload slots occupied until then.
- Scanora cancels local tasks and removes application-controlled context. Google may continue processing requests it already received. The service terms distinguish unpaid and paid data handling and restrict consumer, medical-advice and clinical use. Real-report deployment requires checking the applicable terms, billing and permitted use for the configured project. [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms)
- Provider request compatibility, deployed TLS/CORS/ingress, other browser engines, and non-Windows installation were outside the executed verification. The lock pins versions and relies on package index artifacts for installation.

## Completion checklist

- [x] Anonymous session isolation and opaque chat context verified.
- [x] Configured retention, automatic cleanup, deletion and bounded stores verified locally.
- [x] Backend Stop connected and cancellation races exercised.
- [x] Upload, parser, production configuration and log-redaction safeguards tested.
- [x] Dependency installation, advisory scans, offline suites, lint and build passed.
- [x] Attachment staging, replacement and Clear Session verified in desktop and mobile Chromium.
- [x] Privacy disclosure, environment example and migration instructions updated.
- [ ] Live Gemini and deployed provider/hosting configuration verified.
