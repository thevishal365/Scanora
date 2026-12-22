# Architecture and API

Netlify serves a static React application built with Vite. The frontend calls the FastAPI service on Render over HTTPS. In development Vite proxies the same API paths to a loopback backend. A separate, optional container setup serves the compiled app and API behind a same-origin proxy. [Deployment guide](deployment/netlify-render.md)

## Frontend responsibilities

| Area | Files and responsibilities |
| --- | --- |
| Application and upload lifecycle | `App.jsx` coordinates file selection, analysis, retry, session cleanup, and the results workspace. `appState.js` owns reducer transitions, and `runScope.js` handles cancellation and stale responses. |
| Homepage | `ScanoraBrand` links home. `HomeInformation.jsx` exports the responsive navigation and informational sections. The Privacy button opens the shared `ScanoraDialog` through `App.jsx`. |
| Upload and progress | `reportFiles.js` checks browser-side upload limits. `UploadArea` and `AnalysisProgress` display selection, per-report progress, and actions. |
| Results and original sources | `resultsModel.js` prepares view data. `AnalysisResultView`, `ResultMeasurement`, and `ReportSourceViewer` display reports, fields, verification status, and the original files. `PdfReport` loads on demand. |
| Conversation | `ReportChat` owns composer and send state, `chatConversation.js` validates the version 2 response envelope, and `ChatAnswer` resolves citations. `ChatMarkdown` loads on demand and uses restricted markup. |
| Read and write requests | `api.js` builds API URLs and attaches the session bearer. `errors.js` handles user-facing errors. |
| Shared UI and tests | Shared brand, footer, dialog, and previews live in `frontend/src/components/`. Tests sit with the modules they exercise. `index.css` contains tokens and shared workspace styles. |

The browser retains the bearer, originals, results, and conversation in memory for the current view. Uploading additional files can prepare a new analysis while the current workspace stays open. Confirmation guards replacement and clearing. The browser still clears previously persisted Scanora state when the app starts.

## Backend responsibilities

| Area | Files and responsibilities |
| --- | --- |
| HTTP API | `main.py` defines routes, admission and rate limits, ownership checks, upload and analysis orchestration, and chat cancellation. |
| Configuration and session state | `config.py` validates environment settings. `env_loader.py` loads local settings in development. `session_state.py` owns temporary records, lifetimes, and cleanup. `security_headers.py` applies shared response policy. |
| Upload and provider integration | `report_upload.py` validates files before dispatch. `services/gemini_service.py` builds provider requests and validates response transport. `services/provider_limits.py` accounts for provider attempts. |
| Evidence and deterministic conclusions | `analysis_schema.py` validates the structured result and expected source ID. `document_text.py` reads supported native PDF text. `evidence_verification.py` checks source fields, and the measurement parser and result evaluator compare usable printed values and intervals. |
| Chat | `services/report_chat.py` selects a bounded view of the owned analysis and validates citations and reply kinds. Report facts come from stored analysis data. Mixed replies can add validated general education. |
| Entry points and evaluation | `serve_production.py` supports native Render and optional same-origin serving. `backend/tests/` covers runtime obligations. `backend/evaluation/` contains offline scores, synthetic QA, and separately gated live review. |

The provider receives individual files independently. The backend validates each result against the expected source identity, checks available native text, evaluates supported printed ranges, and assembles a partial or complete result in upload order. Independent verification can end in a match, a partial match, a conflict, or an unavailable state. Source conflicts can withhold a range comparison. [Data flow and retention](security/data-flow-and-retention.md)

## HTTP endpoints

| Method and path | Purpose |
| --- | --- |
| `POST /api/session` | Issue an opaque session bearer and expiry information. |
| `DELETE /api/session` | Revoke the session and release its server-owned tasks and analysis context. |
| `POST /api/analyze/reserve` | Reserve a queued task before the upload. |
| `POST /api/analyze` | Validate multipart files and queue extraction. An optional `X-Scanora-Task` header identifies a reserved task. The successful request returns `202`. |
| `POST /api/analyze/status` | Return progress, results, or a user-safe error for the owned `task_id`. |
| `POST /api/analyze/cancel` | Cancel a queued or active task by `task_id`. |
| `POST /api/analyze/delete` | Delete the owned task and revoke its analysis context. |
| `POST /api/chat` | Submit an `analysis_id`, a question, and recent user questions. Version 2 accepts a generation ID, optional selected measurement and language, and returns an answer, kind, source citations and coverage. |
| `POST /api/chat/cancel` | Stop an owned generation by `analysis_id` and `generation_id`. |
| `GET /api/privacy` | Report the configured application retention periods. |
| `GET /api/health` | Report process health. |
| `GET /api/ready` | Report provider dispatch readiness using local state and configuration. |

Private requests use `Authorization: Bearer <session_token>`. Unrecognized or expired sessions return `401`. Missing and foreign tasks or contexts return `404`. The version 2 browser verifies analysis and generation identities and resolves citations against the current analysis. Private responses use `Cache-Control: no-store`.

One Uvicorn worker and one replica keep task, session, and rate-limit state within the process that received the upload. Cancellation abandons the local work and revokes or retires the relevant task or generation. A request already submitted to the provider may continue. [Operations runbook](operations/runbook.md) · [Threat model](security/threat-model.md)
