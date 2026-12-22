# Scanora

Scanora extracts measurements from medical report images and PDFs, compares them with the laboratory’s printed reference ranges, and explains findings in plain language. Scanora is a medical education aid. A qualified healthcare professional can assess what a result means for your care.

**[Open Scanora](https://scanora-ai.netlify.app/)** · [Project documentation](docs/README.md) · [Deployment guide](docs/deployment/netlify-render.md)

![React 19](https://img.shields.io/badge/React-19-086d78)
![Python 3.14](https://img.shields.io/badge/Python-3.14-086d78)
![FastAPI](https://img.shields.io/badge/API-FastAPI-086d78)
[![Offline quality gates on main](https://github.com/thevishal365/Scanora/actions/workflows/quality.yml/badge.svg?branch=main)](https://github.com/thevishal365/Scanora/actions/workflows/quality.yml?query=branch%3Amain)

The Report Insight symbol sits above the SCANORA wordmark. On the homepage, **Overview** returns to the upload area, **How it works** explains the three steps, and **About** introduces the project. Open **Privacy** to read **Data & Privacy** before choosing a report. Frequently asked questions follow the About section.

## Screenshots

![Scanora report results with a measurement overview and findings grouped by report](docs/assets/screenshots/overview-1440.png)

_Screenshots use synthetic reports and mocked replies._

<details>
<summary>Desktop and mobile homepage, privacy, source viewer, and mobile chat</summary>

![Scanora landing and report upload workspace](docs/assets/screenshots/landing-1440.png)

[Full desktop homepage](docs/assets/screenshots/homepage-1440.png) · [Mobile homepage](docs/assets/screenshots/homepage-390.png) · [Data & Privacy dialog](docs/assets/screenshots/privacy-1440.png)

![Original synthetic PDF and field-level source comparison in Scanora](docs/assets/screenshots/citation-original.png)

<img src="docs/assets/screenshots/answer-390.png" alt="Ask Scanora citation and composer at a mobile viewport" width="320">

</details>

## Key features

- Upload up to ten JPG, JPEG, PNG, or PDF reports at once. The limits are 10 MiB per file and 30 MiB combined.
- Browse results by report, search and filter extracted measurements, and see original flags alongside deterministic printed-range comparisons.
- Open the original report in the browser. For supported native PDFs, inspect which fields match the source text, which disagree, and which could not be independently verified.
- Use Ask Scanora for report-specific answers with citations or for general questions such as what a measurement means. Replies support English, Hindi, and Hinglish.
- Use the responsive workspace without an account. Stop analysis or chat, retry a failed report while keeping completed results, and clear the temporary session.

## Technology stack

| Area | Tools |
| --- | --- |
| Frontend | React, Vite, Tailwind CSS, Lucide React, PDF.js for original PDFs, and React Markdown with a restricted set of elements for chat |
| Backend | Python, FastAPI, and Uvicorn |
| Report processing | Google GenAI SDK for Gemini, pypdf for native PDF text inspection, and Pillow for image validation |
| Hosting | Netlify for the frontend and Render for the API |
| Testing | Vitest, pytest, Playwright, and axe-core |

## Architecture

```text
Upload → file validation → Gemini extraction per file → structured schema validation
      → independent native PDF text checks when available → printed-range evaluation
      → results, original source viewer, and Ask Scanora
```

Netlify serves the frontend. It calls the native Python backend on Render directly over HTTPS. Production CORS accepts the configured frontend origins. Anonymous session bearers scope access to results, tasks, and chat context. The backend keeps this state in process, so production runs one Uvicorn worker and one replica. A restart ends existing sessions. [Architecture and API](docs/architecture.md)

### Project structure

```text
backend/
  services/       Extraction, evidence, range evaluation, and chat
  evaluation/     Synthetic fixtures, offline evaluators, and QA server
  tests/          API, security, and provider regression tests
frontend/
  public/         Branding and static assets
  src/            React application, styles, and tests
docs/             Development references, operations, and release evidence
deploy/           Optional container and reverse-proxy setup
tools/            Repository checks
```

## Local development

Use CPython 3.14 and Node.js 22 with npm. CI uses Python 3.14.10 and Node.js 22.23.5. The commands below use PowerShell. On POSIX, use `.venv/bin/python` and `npm`.

From the repository root, start the backend in one terminal.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:PYTHON_DOTENV_DISABLED = "1"
$env:SCANORA_ENV = "development"
$env:SCANORA_PROVIDER_ENABLED = "0"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
```

From the repository root in a second terminal, start Vite.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open the localhost URL printed by Vite. Its development proxy forwards `/api` to `127.0.0.1:8000`. With provider dispatch disabled, use the [synthetic browser QA setup](docs/qa/README.md) to exercise upload, analysis, and chat without a Gemini key.

## Configuration

| Setting | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | Public frontend build setting. Leave it unset for the local Vite proxy. On Netlify, use the exact HTTPS Render API origin. |
| `SCANORA_ENV`, `SCANORA_ALLOWED_ORIGINS` | Backend mode and comma-separated frontend origins. Production requires explicit HTTPS origins. |
| `SCANORA_PROVIDER_ENABLED` | Set to `0` for local offline and controlled staging runs. Production defaults to disabled. Development defaults to enabled if the switch is absent. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Server-side settings for separately authorized Gemini dispatch. |
| `PORT`, `WEB_CONCURRENCY`, `SCANORA_REPLICAS` | Render supplies the port. Keep one worker and one replica. |

For local configuration, [.env.example](.env.example) lists defaults for retention, concurrency, provider budgets, and shutdown. The backend can load a root `.env` in development. Keep credentials in protected backend configuration. The local startup example explicitly skips dotenv.

## Testing and quality checks

From `backend/`, use the installed development environment.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.runner
.\.venv\Scripts\python.exe -m evaluation.source_runner
.\.venv\Scripts\python.exe -m evaluation.chat_runner
```

Run the frontend checks from `frontend/`.

```powershell
npm.cmd test
npm.cmd run lint
npm.cmd run build
```

Backend tests block external network I/O and exclude live Gemini tests. Frontend tests reject unmocked requests. The offline evaluations use synthetic fixtures. GitHub Actions also checks dependencies, the Netlify production artifact, the native Render startup path, and mocked Chromium flows. [Browser QA](docs/qa/README.md) · [Evaluation guide](backend/evaluation/README.md)

## Deployment

The GitHub-linked Netlify build publishes `frontend/dist` using [netlify.toml](netlify.toml). Render installs `backend/requirements.txt` and starts the API from `backend/` with `python -m serve_production --render`. Render probes `/api/health`. Use the approved frontend origin for CORS and the Render HTTPS origin for the Netlify build. For dashboard settings, startup checks, and rollback, see the [deployment guide](docs/deployment/netlify-render.md) and [operations runbook](docs/operations/runbook.md).

## Privacy and medical limits

The browser uploads selected reports to Scanora. With provider dispatch enabled, the backend sends the documents to Gemini for extraction. Chat can send bounded report context and recent user questions. Scanora retains results temporarily in application memory. Clearing a session revokes application access and requests local cancellation of active work. Provider handling of data already sent is subject to Google's applicable terms and service configuration. [Data flow and retention](docs/security/data-flow-and-retention.md)

AI can misread names, values, units, and ranges or give incorrect explanations. Matching native PDF text supports transcription only. Scanned PDFs and images may lack independent verification. Printed ranges alone cannot establish a diagnosis. Comprehensive medical safety and privacy validation remain open release gates. [Production readiness](docs/production-readiness.md)

## Roadmap

Expand authorized evaluation across report layouts and supported languages. Complete physical-device and assistive-technology QA and resolve the remaining production readiness gates before broader use.

## Documentation

[Documentation index](docs/README.md) · [Design guide](DESIGN.md) · [GitHub release checklist](docs/github-release-checklist.md)

The changelog records Scanora 2.0 milestones and unreleased changes. [Changelog](CHANGELOG.md)

## License and attribution

© 2026 Scanora. Created by [Vishal](https://x.com/thevishal365) with LLMs.

The repository currently has no license file.

Scanora uses [Google Gemini](https://ai.google.dev/) for AI-powered medical report analysis.

Third-party libraries, services, and AI models are subject to their respective licenses and terms of use.
