# Scanora Phase 4 browser QA

The Chromium run used the Vite production build and a local FastAPI instance with a fake Gemini SDK. The upload checks, concurrency, evidence verification, task state and retry routes were the application implementations. The fixtures are generated PDFs and PNGs with synthetic text. Browser routing blocked all requests outside the fixture server.

| Viewport | Overview | Additional evidence |
| --- | --- | --- |
| 320 × 800 | [Overview](screenshots/overview-320.png) | [Evidence rows](screenshots/evidence-320.png) · [Partial results](screenshots/partial-completion-320.png) |
| 390 × 844 | [Overview](screenshots/overview-390.png) | [Concurrent progress](screenshots/mobile-progress.png) |
| 768 × 1024 | [Overview](screenshots/overview-768.png) | |
| 1024 × 768 | [Overview](screenshots/overview-1024.png) | |
| 1440 × 900 | [Overview](screenshots/overview-1440.png) | [Evidence rows](screenshots/evidence-1440.png) · [Partial results](screenshots/partial-completion.png) |

[Concurrent progress](screenshots/concurrent-progress.png) · [Source conflict and original PDF](screenshots/conflict-source.png) · [Unsent chat draft](screenshots/finding-draft.png) · [Recovered report](screenshots/retry-completed.png)

The run exercised upload, matching and partial evidence, conflict handling, suppression of an unsupported comparison graphic, image fallback and original PDF pages. It checked Escape and focus restoration, a finding-specific draft without automatic send, one-file retry while the existing chat remained visible, fresh chat after retry, replacement, session clearing, and viewer removal on expiry. During concurrent cancellation two provider operations had started and the queued third never started. No full-page horizontal overflow or uncaught page errors were observed. Axe-core found zero violations across the six scanned states. Physical devices, assistive technology and other browsers remain outside this run.

## Reproducing the run

Build the frontend and start the mock fixture server in a separate terminal from `backend/`.

```powershell
npm.cmd --prefix ..\frontend run build
$env:SCANORA_QA_FIXTURES = Join-Path $env:TEMP 'scanora-phase4-browser'
python -m evaluation.qa_server --dist ../frontend/dist --fixtures $env:SCANORA_QA_FIXTURES
```

From the repository root in a second terminal, set `SCANORA_QA_FIXTURES` to that same directory. Set `SCANORA_QA_AXE` to an installed axe-core script and use an installed Playwright Chromium. The optional `SCANORA_QA_PLAYWRIGHT` and `SCANORA_QA_CHROMIUM` variables point to explicit module and executable paths. A fresh fixture server resets provider counts and the first-attempt failure.

```powershell
node docs/qa/phase-4/run.cjs
```

[Phase 4 implementation report](../../phase-4-report.md)
