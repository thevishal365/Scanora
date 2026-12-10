# Browser QA

The browser suites exercise the compiled frontend and a loopback FastAPI server. The server uses a fake Gemini SDK and generates synthetic PDFs and images. Use a fresh server for each suite or engine so scenario counters reset.

## Run the current regression suite

Install the [local project dependencies](../../README.md#local-development) first. From the repository root in PowerShell, build the frontend and install the browser tools in a temporary directory. GitHub Actions uses the same Playwright and axe-core versions.

```powershell
npm.cmd --prefix frontend run build
$qaTools = Join-Path $env:TEMP 'scanora-qa-tools'
npm.cmd install --prefix $qaTools --ignore-scripts playwright@1.63.0 axe-core@4.14.1
& (Join-Path $qaTools 'node_modules/.bin/playwright.cmd') install chromium
```

From `backend/`, start the fixture server with the same-origin production policy.

```powershell
$qaFixtures = Join-Path $env:TEMP 'scanora-qa-fixtures'
.\.venv\Scripts\python.exe -m evaluation.qa_server --port 8184 --chat-fixtures --production-policy `
  --dist ../frontend/dist --fixtures $qaFixtures
```

From the repository root in another terminal, run the browser suite.

```powershell
$qaTools = Join-Path $env:TEMP 'scanora-qa-tools'
$env:SCANORA_QA_FIXTURES = Join-Path $env:TEMP 'scanora-qa-fixtures'
$env:SCANORA_QA_PLAYWRIGHT = Join-Path $qaTools 'node_modules/playwright'
$env:SCANORA_QA_AXE = Join-Path $qaTools 'node_modules/axe-core/axe.min.js'
node docs/qa/phase-5/run.cjs
```

The runner defaults to Chromium and `http://127.0.0.1:8184`. To use Firefox or WebKit, install the corresponding Playwright engine and set `SCANORA_QA_ENGINE`. The current harness accepts loopback endpoints only. Captures go under the ignored `docs/qa/output/phase-5-<engine>/` directory. Set `SCANORA_QA_OUTPUT` to use a different directory, or `SCANORA_QA_CHROMIUM` to use an explicit Chromium executable.

For the Phase 4 extraction and evidence suite, start the fixture server with `--chat-fixtures` on port `8180` and omit `--production-policy`. Keep the same fixture and tool settings and run `node docs/qa/phase-4/run.cjs`. Its default capture directory is the ignored `docs/qa/output/phase-4/`.

Use the loopback fixture server to refresh the current product screenshots in [`docs/assets/screenshots/`](../assets/screenshots/). Use synthetic reports and mocked replies for those captures. The phase folders below record the application at the time of each QA pass.

## Archived QA evidence

- [Phase 2 · Responsive workflow](phase-2/README.md)
- [Phase 3 · Results and sources](phase-3/README.md)
- [Phase 4 · Evidence and retry](phase-4/README.md)
- [Phase 5 · Conversation and citations](phase-5/README.md)
- [Phase 6 · Cross-browser and accessibility checks](phase-6/README.md)
