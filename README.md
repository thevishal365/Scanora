# Scanora

> A minimal AI-powered tool for understanding medical report images.

Scanora lets users upload one or multiple medical report images and uses Google Gemini to analyze them. The frontend surfaces attention-worthy findings using the existing report-value and reference-range logic, while chat explains the report and answers general educational questions.

## Features

- Multiple medical report file uploads (up to 10 files and 30 MB total, 10 MB per file)
- JPG, JPEG, PNG, and PDF support
- Direct Gemini analysis of uploaded images and PDFs
- Compact analysis status with a Stop action; progress is not presented as a fabricated percentage
- An "Analysis Complete" view with concise bullets for findings needing attention and a neutral no-findings message
- Explicit disclosure when some values cannot be evaluated; no-findings copy is scoped to evaluable values
- Normal results, patient-name metadata, report summaries, and reference-range tables are omitted from the primary results view
- Frontend attention classification based on available reference ranges and explicit report flags
- Report chat for explaining findings and answering general educational medical questions
- Clear distinction between report-supported facts, general education, and possible explanations not confirmed for the user
- Concise medical safety reminder with every assistant answer
- Responsive desktop, tablet, and mobile layouts with fluid container widths, adaptive spacing, and clamped typography
- Teal clinical styling with a 16px-padded, vertically centered header
- Landing-only "Session only" badge and attribution; completed results retain a Medical Disclaimer control, while active sessions show "New Scan" without the landing footer
- Busy composer keeps its attachment icon visible, retains readable placeholder styling, and provides an active Stop control
- Clear, actionable error messages
- Session-only report and chat context
- Start-over reset flow with session recovery through sessionStorage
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
Frontend attention classification (`needsAttention.js`)
        ↓
Attention-worthy findings
        ↓
Scanora result screen
        ↓
Attention findings and report chat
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
| `ANALYZING` | Compact progress status, submitted file list, and Stop control |
| `SUCCESS` | Completed attention findings and report chat |
| `ERROR` | Upload landing with an actionable error message |

The reducer accepts explicit `START_ANALYSIS`, `FINISH_ANALYSIS`, `STOP_ANALYSIS`, `ANALYSIS_FAILED`, `FILES_CHANGED`, and `RESET_SCAN` events and ignores invalid lifecycle transitions. `runScope.js` pairs analysis and chat requests with abort signals and generation checks so cancelled or stale responses cannot overwrite current UI state. File-selection changes are blocked while analysis is running.

The successful analysis and chat history are session-scoped in `sessionStorage`. The privacy badge and attribution are landing-only. A Medical Disclaimer control appears on the landing and completed results views; active sessions retain the Scanora brand and `New Scan` action without the landing footer. During analysis, the composer keeps its attachment affordance visible but disabled, preserves readable input styling, and leaves Stop available.

## Responsive Design and Input

The interface adapts across desktop, tablet, and mobile viewport sizes. Flexible max-width containers keep the header, upload card, results thread, and composer readable; hero and results headings use fluid `clamp()` sizing. Desktop layouts use 24px page gutters, while the mobile breakpoint (`767px` and below) reduces them to 16px and adjusts the brand, controls, upload card, and composer spacing.

On narrow screens, the composer stays within the viewport and accounts for the device safe area. The report thread scrolls independently above it. The landing view can scroll on mobile and on short-height screens rather than clipping its content. Header actions and composer controls remain in compact horizontal rows and adjust their spacing and sizing for smaller viewports.

File selection supports drag-and-drop on devices that provide it and a browse-from-device control for click or touch input, so drag-and-drop is never the only upload path. The file picker and composer controls also retain keyboard focus styling.

## Project Structure

```text
Scanora/
├── DESIGN.md
├── backend/
│   ├── services/
│   │   ├── gemini_service.py
│   │   ├── analysis_schema.py
│   │   └── analysis_token.py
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

### API Endpoints

```text
POST /api/analyze
GET  /api/analyze/status/{task_id}
POST /api/chat
GET  /api/health
```

### Analyze Reports

`POST /api/analyze` validates and reads the uploaded files, then returns HTTP `202` with a `task_id` and `status: "processing"`. Poll `GET /api/analyze/status/{task_id}` until the task reports `completed` or `failed`. A completed response contains the analysis and signed chat identity; a failed response includes a user-safe error message and `error_status`.

Accepts one or multiple JPG/JPEG/PNG/PDF files (up to 10 MB each, up to 10 files and 30 MB total per request). Gemini analysis runs after the upload request returns, avoiding a long-lived upload HTTP request.

Gemini returns a structured analysis of information in the uploaded report. Each extracted value uses Schema v2: the original printed name, value, unit, and reference range are preserved, plus optional `page` (one-based), `extraction_status` (`clear`, `unreadable`, or `missing`), `printed_flag` (for example `H`, `L`, `HH`, `LL`, `*`, `↑`, `↓`), and `evidence_text` (a short exact quote supporting the value). Values are never normalized, converted, or inferred; the top-level `warnings` list calls out unreadable or missing values, dropped malformed entries, and missing page attribution.

Each uploaded file is sent to Gemini and validated on its own, with exactly one expected source ID, then the per-file reports are combined in upload order. This prevents values from one report being attached to another report.

The backend returns the structured report analysis and preserves each report's source identity. The frontend's `needsAttention.js` logic classifies values using the available reference range or explicit report flags. The main results view shows only concise bullets for attention-worthy values, including their reported value and whether they are above/below a usable range or explicitly flagged. Normal values and unable-to-evaluate values are not listed in this view; report summaries, patient-name metadata, and reference-range tables are not rendered.

Analysis tasks are retained in process memory for 30 minutes, with up to four active tasks and 128 task records. Gemini analysis results are cached in process memory for one hour, up to 128 entries, keyed per file by the model, prompts, file content, MIME type, and source ID. Cache entries and task results are transient and contain report-derived data.

The task store, task workers, rate limits, and analysis cache are process-local. A restart loses active tasks and cache entries; multiple workers or replicas do not share status or cache state. This is suitable for a single-process deployment, not a durable or horizontally scalable job system. Use a shared queue/cache and gateway-level rate limiting before scaling out.

Expensive endpoints are rate-limited per client IP (10 analysis submissions and 30 chat messages per 60 seconds); excess requests receive HTTP 429.

Transient Gemini errors are retried at most three times, so a single analysis or chat action makes at most four Gemini requests. Provider HTTP 503 / `UNAVAILABLE` errors are reported as temporary service unavailability. Quota/rate-limit, authentication, malformed-request, and invalid-model-response errors have distinct handling.

### Report Chat

`POST /api/chat`

Provides a chat experience about the current uploaded report context and general educational medical information. "Ask about this" includes the finding's name, value, unit, and available reference range in the composer; contextual suggestions do the same. Neither the prefilled question nor a suggested question is sent automatically.

Chat distinguishes facts supported by the uploaded report from general education and possible explanations that are not confirmed for the user. It must not diagnose, determine a cause with certainty, prescribe treatment, or present possibilities as confirmed facts. Every assistant answer is accompanied by a concise medical safety reminder.

Chat requests carry a short-lived server-signed analysis identity instead of client-supplied report data.

The existing report provenance, signed analysis identity, chat request, and session-storage architecture remain in place. Chat is session-only and is not stored permanently.

## Configuration

The backend uses environment variables for Gemini configuration.

Required variables:

```text
GEMINI_API_KEY
GEMINI_MODEL
```

Example:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=your_model_name
```

Optional variables:

```text
SCANORA_SESSION_SECRET
VITE_API_BASE_URL
```

`SCANORA_SESSION_SECRET` signs short-lived chat identities. It falls back to a key derived from `GEMINI_API_KEY` when unset, but set it explicitly in production, especially with multiple backend workers. `VITE_API_BASE_URL` sets the FastAPI backend address for production frontend builds; leave it unset for local development so requests use the Vite `/api` proxy.

Do not store secret values directly in the source code.

Do not commit `.env`.

## Privacy

Scanora does not require login or signup.

To analyze your reports, the uploaded files and analysis requests are transmitted to the Scanora backend and processed by the Google Gemini API. No data is permanently stored by Scanora.

In short, your reports travel: browser → Scanora backend → Google Gemini for processing. Scanora itself keeps no database, patient history, or saved-report system.

After analysis:

- **Server-side**: Report files and chat context are used only for the current request and are not permanently stored by Scanora. There is no database, patient history, or saved-report system.
- **Browser-side**: Analysis results and chat history are temporarily stored in the browser's `sessionStorage` so a page refresh can recover the session. This data is scoped to the current tab session and is cleared when the browser session/tab ends.
- **Google-side processing**: Report content and derived analysis are processed by Google Gemini under Google's terms and policies. Scanora does not control how Google processes or retains data submitted to its API, so Scanora makes no claim that uploaded content is never retained anywhere — only that Scanora itself does not permanently store it.

## Medical Safety

Scanora is designed to help users understand and summarize information shown in medical reports.

It provides educational explanations, not a medical diagnosis or treatment recommendation. Assistant answers include a reminder to discuss results with a qualified healthcare professional.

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

- Node.js
- npm
- Python
- `GEMINI_API_KEY` and `GEMINI_MODEL` (see `.env.example`)

### Install Frontend Dependencies

```bash
cd frontend
npm install
```

### Install Backend Dependencies

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Start the Backend

```bash
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload --port 8000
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

## Data Handling

Scanora does not use a database.

It does not permanently save:

- patient information
- uploaded report files
- report history
- chat history

Temporary processing data is cleaned up after requests where applicable.

## Tests

### Backend

```powershell
python -m pytest backend/tests/ -v
```

Backend tests cover upload validation (extensions, MIME types, magic bytes, per-file/total/count limits), asynchronous analysis task creation and polling, per-file analysis caching, mixed JPG/PNG/PDF requests, rate limiting, chat provenance and error mapping, tolerant analysis-schema validation, Schema v2 page/status/flag/evidence handling, per-file source isolation, source provenance, retry limits, and prompt-boundary configuration. A Gemini PDF integration test is marked `integration` and skipped when `GEMINI_API_KEY` or `GEMINI_MODEL` is unset. When both are configured, the full backend test command runs it and makes a Gemini request; select it explicitly with `-m integration` when desired.

### Accuracy Evaluation

`backend/evaluation/` is an offline evaluation harness for structured extraction: synthetic ground truth, mocked model outputs, field-level metrics, page-attribution accuracy, field-level abstention accuracy, printed-flag extraction accuracy, attention-classification accuracy, and ambiguity/fabrication rates. It makes no Gemini calls. Run it from `backend/` with `python -m evaluation.runner`; see `backend/evaluation/README.md` for the dataset format and metric definitions.

### Frontend

```powershell
cd frontend
npm test
```

Frontend tests use Vitest and cover file-selection validation, including format acceptance, 10 MB exact-boundary checks, magic-byte mismatch rejection, and mixed-format multi-file selections; reference-range and qualitative result parsing; attention-only results, unevaluable values, and the no-findings state; post-success file attachment and analysis polling errors; chat composer behavior, retry handling, and per-answer safety reminders; reducer state transitions; analysis/chat concurrency and cancellation; session storage binding; and actionable error handling.

### Frontend Lint and Production Build

```powershell
cd frontend
npm run lint
npm run build
```

## Live Application

[scanora-ai.netlify.app](https://scanora-ai.netlify.app/)

## Project Status

Scanora is a student-built AI medical report understanding project focused on a simple upload, analysis, and report-chat experience. Its backend includes an environment-gated live Gemini integration test, so that test depends on provider availability. Unreferenced analysis-stage and report-grouping helpers, their obsolete grouping tests, and an unused hero image have been removed.

## License

License information will be added later.
