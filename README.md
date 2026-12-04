# Scanora

> A minimal AI-powered tool for understanding medical report images.

Scanora uses Google Gemini to extract measurements from medical report images and PDFs. The results workspace groups measurements by report, shows what the printed reference ranges indicate, and gives you access to the source document and educational chat.

## Features

- Multiple medical report file uploads (up to 10 files and 30 MB total, 10 MB per file)
- JPG, JPEG, PNG, and PDF support
- Direct Gemini analysis of uploaded images and PDFs
- Analysis workspace with upload and server status, report count, and a labeled Stop analysis action
- A report overview, source-grouped findings, and searchable and filterable access to all extracted measurements
- Deterministic printed-range comparison with separate original report flags, disagreements, and reasons for unevaluated measurements
- Source evidence and browser-local PDF and image previews while the current analysis is open
- Independent native PDF text checks for supported layouts, with explicit partial matches, conflicts, and unavailable states
- Bounded parallel extraction, per-report progress, partial results, and retry of an individual failed report
- Report chat for explaining findings and answering general educational medical questions
- Authorized report citations, verification-aware evidence, and English, Hindi and Hinglish replies
- Clear distinction between report-supported facts, general education, and possible explanations not confirmed for the user
- Concise medical safety reminder with every assistant answer
- Responsive desktop, tablet, and mobile layouts with fluid container widths, adaptive spacing, and clamped typography
- Calm Clinical Editorial styling with a sage canvas, clear labels, and responsive page gutters
- Session disclosure before upload and a Medical Disclaimer control on the landing and results views
- Selected report thumbnails, PDF markers, file sizes, and keyboard-accessible removal
- Clear, actionable error messages
- Session-only report and chat context
- Explicit Clear Session action and confirmation before replacing a completed analysis
- No login or signup required
- No database or patient history
- No permanent report storage
- Minimal and responsive interface
- Custom Scanora lens favicon and branding

## How It Works

```text
Medical report images
        ↓
FastAPI backend
        ↓
Google Gemini structured analysis
        ↓
Backend comparison to extracted printed reference ranges
        ↓
Report overview, findings, all results and original documents
        ↓
Finding-specific draft or general report chat
        ↓
Report explanations and general medical education
```

## Tech Stack

### Frontend

- React
- Vite
- Tailwind CSS

### Backend

- Python
- FastAPI
- Google GenAI SDK
- Google Gemini API

## Frontend Architecture

`frontend/src/appState.js` defines the UI state machine used by `App.jsx`. A single reducer state prevents contradictory combinations of separate busy, success, and error flags.

| State | UI |
| --- | --- |
| `IDLE` | Upload landing and file selection |
| `ANALYZING` | In-place progress workspace, report count, submitted names, and Stop analysis |
| `SUCCESS` | Report results, source documents and report chat |
| `ERROR` | Upload landing with an actionable error message |

The reducer accepts explicit `START_ANALYSIS`, `FINISH_ANALYSIS`, `STOP_ANALYSIS`, `ANALYSIS_FAILED`, `FILES_CHANGED`, and `RESET_SCAN` events and ignores invalid lifecycle transitions. `runScope.js` pairs analysis and chat requests with abort signals and generation checks so cancelled or stale responses cannot overwrite current UI state. File-selection changes are blocked while analysis is running.

React keeps the bearer, analysis and chat in memory. Reloading the page starts a fresh browser view. Adding files after an analysis stages them for the next run while keeping the current results and chat available. Replacing a result or clearing the session asks for confirmation. Stop sends an authorized cancellation request and abandons the local run.

## Responsive Design and Input

The workspace stacks beneath the introduction on mobile and tablet, then shares a two-column frame at 1024 CSS pixels. Page gutters grow from 16 to 24 to 32 px. The upload and results pages use normal document scrolling. The chat composer is sticky within the report conversation and accounts for device safe-area insets. See [DESIGN.md](DESIGN.md) for the complete layout and token reference.

File selection supports drag-and-drop on devices that provide it and a browse-from-device control for click or touch input, so drag-and-drop is never the only upload path. The file picker and composer controls also retain keyboard focus styling.

## Project Structure

```text
Scanora/
├── DESIGN.md
├── backend/
│   ├── services/
│   │   ├── gemini_service.py
│   │   ├── analysis_schema.py
│   │   └── session_state.py
│   ├── main.py
│   ├── report_upload.py
│   ├── requirements.txt
│   ├── tests/
│
├── frontend/
│   ├── public/
│   │   └── favicon.svg
│   ├── src/
│   │   ├── components/
│   │   │   ├── AnalysisResultView.jsx
│   │   │   └── ReportChat.jsx
│   │   ├── App.jsx
│   │   ├── appState.js
│   │   ├── askAboutFinding.js
│   │   ├── chatStorage.js
│   │   ├── needsAttention.js
│   │   ├── runScope.js
│   │   └── index.css
│   ├── package.json
│   └── vite.config.js
│
├── .env
├── .env.example
├── .gitignore
└── README.md
```

## Backend

The backend handles file uploads, Gemini analysis, report-specific chat, validation, and temporary request processing.

### Main Services

- `gemini_service.py`
  Handles Google Gemini image analysis, report and general educational chat, and transient-error retries.

- `analysis_schema.py`
  Defines and validates the structured analysis response and chat safety instructions.

- `report_upload.py`
  Handles report-image validation and upload-related errors.

- `main.py`
  Provides the FastAPI API endpoints.

### API endpoints

| Method and path | Purpose |
| --- | --- |
| `POST /api/session` | Create an anonymous session and return the opaque bearer and configured TTLs. |
| `DELETE /api/session` | Revoke the bearer and delete its tasks and report contexts. |
| `POST /api/analyze/reserve` | Reserve a queued task before starting the upload. |
| `POST /api/analyze` | Upload report files using multipart. An optional `X-Scanora-Task` header refers to the reserved task. Returns `202` with the task ID and initial queued status. |
| `POST /api/analyze/status` | Look up `{"task_id":"?"}` and return status, result or a user-safe error. |
| `POST /api/analyze/cancel` | Cancel the queued or processing task in `{"task_id":"?"}`. Completed tasks retain their result. |
| `POST /api/analyze/delete` | Delete the task in `{"task_id":"?"}` and revoke its chat context. |
| `POST /api/chat` | Submit an opaque `analysis_id`, question and recent history. Version 2 adds a generation identifier, optional measurement selection and language preference, and returns a validated reply with source references. |
| `POST /api/chat/cancel` | Stop a generation using its owned `analysis_id` and `generation_id`. |
| `GET /api/privacy` | Read the configured application retention periods. |
| `GET /api/health` | Check that the backend is running. |
| `GET /api/ready` | Check whether the running instance is configured for provider dispatch. |

Analysis, chat and deletion calls require `Authorization: Bearer <session_token>`. Unrecognized or expired sessions return `401`. Task and context lookups return `404` for missing or foreign identifiers. The old URL-based task status endpoint has been retired. Responses use `Cache-Control: no-store`.

Scanora accepts up to 10 JPG/JPEG, single-frame PNG and PDF files, with 10 MiB per file and 30 MiB combined. Images are limited to 20 megapixels and 12,000 pixels per side. PDFs must be structurally valid, unencrypted and no longer than 100 pages. The API validates format and MIME type before submitting a report to Gemini. Scans and images can still be analyzed when independent native PDF text verification is unavailable.

Gemini returns a structured analysis of information in the uploaded report. Each extracted value uses Schema v2: the original printed name, value, unit, and reference range are preserved, plus optional `page` (one-based), `extraction_status` (`clear`, `unreadable`, or `missing`), `printed_flag` (for example `H`, `L`, `HH`, `LL`, `*`, `↑`, `↓`), and `evidence_text` (a short exact quote supporting the value). Values are never normalized, converted, or inferred; the top-level `warnings` list calls out unreadable or missing values, dropped malformed entries, and missing page attribution.

Each uploaded file is sent to Gemini and validated on its own, with exactly one expected source ID, then the per-file reports are combined in upload order. This prevents values from one report being attached to another report.

The backend validates each report's source identity and compares extracted measurements with usable printed reference ranges. The results workspace shows flagged and out-of-range findings, and All results includes within-range, qualitative and unevaluated measurements. Report flags and comparison disagreements are displayed separately. Source documents opens originals from the current browser session. Page references and excerpts come from model extraction and can be checked against the original.

Tasks move from queued to processing, then completed, failed, cancelled or expired. Unused sessions and reservations expire after 60 seconds. Uploads have a 90-second deadline. The Gemini analysis worker has a separate execution deadline, 15 minutes by default. Results and report context are available for up to 30 minutes after completion, within the session's one-hour lifetime by default. Non-result terminal states remain available for up to 60 seconds to support status and cancellation retries. A background sweep releases expired records.

The backend bounds report data, uploads and provider work. By default it accepts up to four uploads and four active analysis workers, with up to 128 task records, 12 task records per session, 512 sessions and eight concurrent chat workers. Analysis, reservation, session creation and chat are rate-limited by client IP. Gemini transport retries are bounded and cooperate with local task cancellation. An already submitted provider request may continue after Stop.

### Report Chat

`POST /api/chat`

Ask Scanora uses the current analysis. Explain this finding opens an editable draft with a visible measurement selection. Sending resolves that selection against the owned analysis. Replies can cite stored measurements and open the original source. Suggestions and drafts require an explicit send.

Chat distinguishes facts supported by the uploaded report from general education and possible explanations that are not confirmed for the user. It must not diagnose, determine a cause with certainty, prescribe treatment, or present possibilities as confirmed facts. Every assistant answer is accompanied by a concise medical safety reminder.

Chat uses the server-owned analysis referenced by an opaque, session-scoped ID. It sends only the current question and recent conversation history back for each reply. Upload content and extracted text are treated as untrusted data in the model instructions, and the Gemini tools are disabled.

## Configuration and deployment

Copy `.env.example` to `.env` at the repository root for local backend configuration. For separately approved live processing, set `SCANORA_PROVIDER_ENABLED=1`, `GEMINI_API_KEY`, and `GEMINI_MODEL`. The model must support structured responses and native image/PDF inputs. Offline tests use fixtures and need no credentials. Keep `.env` out of source control and keep provider credentials out of the frontend build.

The Netlify frontend calls the Render API over HTTPS. Set `VITE_API_BASE_URL` in Netlify to the exact Render API origin. Set `SCANORA_ENV=production` and list exact HTTPS frontend origins in Render’s `SCANORA_ALLOWED_ORIGINS`. Use `python -m serve_production --render` from `backend` on the Native Python runtime. The local Vite proxy and optional same-host build use an unset `VITE_API_BASE_URL`. Session TTL, results TTL, execution deadline, and cleanup interval are configurable through the variables in `.env.example`.

See the [Netlify and Render deployment guide](docs/deployment/netlify-render.md), [final audit report](docs/final-audit-report.md), and [release checklist](docs/github-release-checklist.md). Production starts with provider dispatch disabled. Processing real reports requires an approved provider configuration and completion of the [release gates](docs/production-readiness.md).

Run one Uvicorn worker and one backend replica. A process restart invalidates all sessions and outstanding task/context IDs. In-process rate limits are shared only within that process. Where the API is behind a proxy, configure trusted forwarded addresses narrowly so IP limits use the intended client address. Set ingress request body, connection, rate and timeout limits. Disable raw access logs or configure your ingress to exclude query strings, request bodies and credentials. Use Scanora's correlation ID, status and duration logs for application diagnostics.

Deploy compatible frontend and backend clients together. Older frontend builds use the previous status URL and cannot authenticate to this backend. Old browser recovery data is cleared when the updated UI loads. Reverting the backend to the previous release would reintroduce the readable signed analysis format and shared result cache.

## Privacy

Your browser uploads the selected files to Scanora. The backend sends the report contents to Google's Gemini API. Follow-up requests can send extracted report data, your question and recent chat messages to Gemini.

Scanora keeps report results temporarily in backend memory for the configured result lifetime, capped by session expiry. Scanora releases original uploaded bytes after processing or cancellation settles. The multipart parser can use OS temporary files during upload and closes them after parsing and validation. Your current browser view keeps report results and chat in memory while open. Refreshing starts a fresh view without restoring the old report or conversation. Scanora has no saved-report history or database.

Clear Session revokes the Scanora session, clears report results and chat from the browser view, removes retained application-controlled context, and requests local cancellation of active work. Google handles previously transmitted data under its applicable terms and service configuration. Google's terms prohibit sending sensitive, confidential or personal information to the Unpaid Services and describe restrictions on clinical, medical-advice and regulated uses. Before enabling real reports, verify the deployment's billing, applicable terms and permitted use with the provider. [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms)

## Medical Safety

Scanora is designed to help users understand and summarize information shown in medical reports.

Scanora provides educational explanations. AI can misread values, units and ranges or give incorrect explanations. Consult a qualified healthcare professional for medical interpretation and decisions.

The AI should not:

- invent report values or reference ranges
- diagnose medical conditions
- determine the cause of an abnormal result from the report alone
- prescribe medication
- recommend changing medication
- present general possibilities as confirmed facts or overstate certainty
- confuse report-supported facts with general educational information or unconfirmed possibilities

## Development

### Requirements

- Node.js 22.22.2 or later in the 22.x line and npm (verified with Node.js 22.23.5)
- CPython 3.14 for the verified dependency lock
- Gemini configuration for live processing (see `.env.example`)

### Install Frontend Dependencies

```bash
cd frontend
npm ci
```

### Install Backend Dependencies

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
```

The development manifest includes the runtime manifest. Use `python -m pip install -r requirements.txt` for runtime-only installs. Both use `requirements.lock.txt` as version constraints.

### Start the backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Start the Frontend

```bash
cd frontend
npm run dev
```

The Vite development server runs on the local development address shown by Vite, normally:

```text
http://localhost:5173
```

The FastAPI backend runs on:

```text
http://127.0.0.1:8000
```

## Tests

### Backend

```powershell
python -m pytest backend/tests/ -v
```

Backend tests cover file formats and limits, analysis and chat contracts, session isolation and expiry, cancellation, rate limits, schema validation, reference evaluation, evidence and prompt boundaries. Pytest disables dotenv, removes inherited provider credentials, blocks external network I/O and excludes live integrations even if a marker selector is supplied. Vitest blocks unmocked HTTP. The separately gated live evaluation command can incur charges. [Evaluation instructions](backend/evaluation/README.md)

### Accuracy Evaluation

`backend/evaluation/` includes offline extraction, source and conversation suites. Run `python -m evaluation.runner`, `python -m evaluation.source_runner` or `python -m evaluation.chat_runner --benchmark` from `backend/`. These commands use synthetic data and make zero provider requests. [Phase 4 evaluation](docs/phase-4-evaluation.md) · [Phase 5 evaluation](docs/phase-5-evaluation.md)

### Frontend

```powershell
cd frontend
npm test
```

Frontend tests use Vitest and cover file validation, grouped results, the overview and filters, qualitative and unevaluated values, source attribution and cleanup, finding-specific chat drafts, file attachment and replacement, session expiry, cancellation, retry behavior, and error handling.

### Frontend Lint and Production Build

```powershell
cd frontend
npm run lint
npm run build
```

## Live Application

[scanora-ai.netlify.app](https://scanora-ai.netlify.app/)

## Project Status

Scanora is a student-built AI medical report understanding project focused on upload, analysis and report chat. See the [Phase 1 report](docs/phase-1-report.md), [Phase 2 report](docs/phase-2-report.md), [Phase 3 report](docs/phase-3-report.md), [Phase 4 report](docs/phase-4-report.md) and [Phase 5 report](docs/phase-5-report.md) for implementation and verification.

## License

License information will be added later.
