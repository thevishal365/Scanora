# Scanora 2.0 final stabilization audit

## Release decision

**GitHub push is ready only after the deployment-trigger checks in the [release checklist](github-release-checklist.md).** Use the proposed review branch after confirming that a push and any pull request cannot deploy to a public production or preview environment. The local branch is `main` at `10be755` and matches the recorded `origin/main` ref. The working tree contains the earlier Phase 1–6 changes alongside this audit. The audit did not stage, commit, push, or merge them.

**Public launch is blocked.** The Netlify and Render configuration is prepared and locally exercised. Actual dashboard settings, deployed TLS and forwarded-address behavior, hosted CI, live extraction and multilingual medical safety, provider privacy and account approval, applicable regulatory review, physical-device and assistive-technology tests, and explicit release authorization remain outstanding. No live Gemini calls occurred.

## Confirmed findings

| ID | Severity | Problem and evidence | Change and verification |
| --- | --- | --- | --- |
| A-01 | P1 | The Phase 6 entry point required a compiled frontend, ignored `PORT`, and bound to loopback. Its regression failed when invoked for Render without the frontend. | `backend/serve_production.py --render` serves only the API, validates the platform port and runs one worker on `0.0.0.0`. Regression and provider-disabled native startup smoke passed. The actual dashboard runtime is unverified. |
| A-02 | P1 | Netlify production builds accepted a missing API origin. The built SPA fallback could return HTML on misrouted API requests. Backend document headers provide no policy for the separate frontend. | Root `netlify.toml` selects the frontend build. `frontend/vite.config.js` requires an HTTPS API origin on Netlify and writes `_headers` for the browser document. Removed `frontend/public/_redirects` because the SPA has no path router. Negative build checks, policy inspection and loopback split-origin QA exercise the fix. |
| A-03 | P1 | With dispatch off, the reserve endpoint accepted work and the upload route could read and parse uploads before provider code rejected the request. | The API validates session ownership, then rejects provider-bound work with a no-store 503 before reading request bodies. The offline regression uses a body stream that fails if read and verifies session cleanup still works. The environment example also starts disabled. |
| A-04 | P2 | Required CI exercised the optional Docker launcher and omitted the selected native runtime and Netlify artifact checks. | The workflow now builds both frontend variants, runs full npm advisories and smokes the native launcher, retaining its offline Chromium regression and read-only permission. Workflow syntax and equivalent local commands were checked. Hosted execution is pending. |
| A-05 | P3 | Root and backend pytest caches and root diagnostic logs lacked appropriate ignore rules. | `.gitignore` covers these generated files. `git check-ignore` confirmed coverage for the old cache and diagnostic locations, generated frontend build and actual `.env`. |
| A-06 | P2 | The browser QA request filter aborted application-generated Blob URLs in WebKit, producing a failed image preview in the test harness. A diagnostic run confirmed the blocked URL scheme. | The harness permits frontend-origin Blob URLs and continues to deny external network requests. The original-image assertion checks decoded pixels through `naturalWidth`. |

**Count** — P0 0, P1 3, P2 2, P3 1. All six changes are in the local release candidate.

## Code, medical integrity and privacy review

- Browser selected files, parsed results and chat remain in memory. Upload cancellation, timeout, attachment replacement, stale async work, blob URL revocation and React Strict Mode were reviewed against the existing lifecycle tests and browser flows. Source originals stay associated with their positional report IDs. Chat and result replacement invalidate the old client view.
- Backend ownership, revocation, cleanup and resource admission were traced through FastAPI middleware, session state, upload workers, extraction and chat. Task and context operations require an owning bearer. Release and response checks revalidate ownership. Temporary multipart files close on parse failure in the installed Starlette version. The fixed provider-disabled gate prevents application parsing while processing is paused. Infrastructure-level request handling still needs verification.
- Structured extraction, independent native PDF checks, deterministic evaluation and presentation remain separate. Synthetic fixtures exercise original values, flags, source IDs, invalid or missing fields, partial success, conflicts and abstention. Scans and images keep the explicit unavailable-independent-verification state. A range deviation does not establish medical severity. The compatibility chat response also uses the bounded grounded pipeline and validates the reply before returning its answer text.
- Reviewed unsafe link and Markdown handling, production CSP, file signatures and limits, resource admission, provider dispatch budgets, error sanitization, private results and no-store responses. Current launches require approved provider settings and exact origins. Keep forwarded headers disabled pending verified peer trust and review Render’s rate limiting behavior when requests share a proxy address.
- Checked the single shortcut debt marker in the evaluation matcher. Its name-similarity alignment is fixture scoring logic. No framework, runtime dependency, evaluator or clinical behavior was replaced. The removed wildcard rewrite had no client router to support and the production build verifies its absence. Existing optional Docker assets and historical QA evidence were retained.

## Current repository and history

The audit inspected Git-visible tracked, untracked and ignored paths, the staged and unstaged change sets, local history and release artifacts. The staged diff was empty. Earlier phase lockfile, backend, frontend and documentation changes are retained. This audit changed the production launcher, request admission, deployment and build configuration, one backend test module, the existing QA harness and documentation. No dependency versions changed in this audit.

`python tools/check_secrets.py` reported no candidates in Git-visible text. A separate local scan checked 619 historical text blobs reachable from local refs for standard Gemini, GitHub, AWS and private-key patterns and inspected recorded paths for environment file names. It found no candidates. It skipped 127 blobs classified as binary and no blobs due to the 10 MB cap. The scanned working tree excludes actual ignored secret values. The test PDF has one page, a short generic test label, no digits, and no document metadata. QA screenshot provenance is documented by the generation harnesses and earlier reports, which use synthetic reports and mock replies. These targeted checks do not establish the contents of every historical binary or inaccessible remote ref.

Actual `.env`, virtual environments, dependency directories, caches, build output and temporary evaluation output remain outside the proposed staging set. The largest current Git-visible file is a 224 kB QA image. The existing QA screenshots total 8.1 MB and preserve the verification record. Snapshot SHA and staged paths still need operator review before commit. [GitHub release checklist](github-release-checklist.md)

## Verification

| Command or scenario | Result |
| --- | --- |
| `python -m pytest -q -p no:cacheprovider` from `backend` | 346 passed, up from 344 baseline. One live integration case deselected. Existing Starlette test-client deprecation warning. |
| `npm test -- --maxWorkers=4` in `frontend` | 124 passed across 15 files, matching baseline. |
| `npm run lint`, `npm run build` | Passed. Standalone main JS remains 266.26 kB and 81.61 kB gzip. PDF and Markdown remain lazy. |
| Netlify artifact production build | Missing and HTTP API origins rejected. A valid HTTPS API origin emitted the corresponding `connect-src`, a valid publish directory and no catch-all. The split-origin build is 266.28 kB main JS, 81.62 kB gzip. Static scans of both builds found no provider credential markers, development Vite origin or source maps. |
| `python -m evaluation.runner` | Six v3 fixture cases. 51 aligned, 52 predicted, 53 reference measurements. 24 seeded discrepancies. 48/51 deterministic statuses. |
| `python -m evaluation.source_runner` | 11/12 aligned native/scanned/image fixture rows, three verified matches, two correct conflicts, four correct abstentions and 11/11 aligned comparisons. |
| `python -m evaluation.chat_runner --benchmark` | 18/18 offline scenarios. Zero provider requests. With 20 ms mock delay, p50 25.1 ms and p95 32.6 ms over 20 iterations. |
| Native Render launch | Dynamic port and external-interface bind verified locally. Missing, malformed and out-of-range ports rejected. Health 200, disabled readiness 503, API docs and root 404, unauthorized chat 401, authenticated disabled reservation 503, valid deletion 204, configured CORS 200 and foreign preflight 400. |
| Optional self-hosting | The same-host launcher served the compiled index and API with CSP and no-store preflight. Docker was unavailable locally, so the alternative image remains unbuilt in this audit. |
| Dependency checks | npm advisory scan returned zero known vulnerabilities. Clean offline `npm ci` in a temporary directory and `pip check` passed. The Python per-package advisory service reset its connection. The OSV batch endpoint returned zero matches for all 41 pinned package versions. [OSV batch API](https://google.github.io/osv.dev/post-v1-querybatch/) |
| Configuration and diff | Netlify TOML and workflow YAML parse. Bash syntax checked for every workflow command block. Git whitespace check passed. Staging, production deployment, and actual GitHub execution are pending operator action. |

The backend test hook blocks outbound sockets and provider construction, ignores dotenv values, clears known provider credentials and always deselects the live test. Frontend test setup blocks unmocked fetch and XMLHttpRequest. The local browser and benchmark harnesses install a fake SDK and use only synthetic reports.

## Browser and capacity evidence

Chromium, Firefox and WebKit passed the final split-origin suite at 320–1440 CSS px. Each engine reported zero violations across 12 scoped axe audits and zero recorded page or CSP errors. The harness serves the built Netlify headers on one HTTPS loopback origin and the mocked provider API on another. It exercises real frontend-to-API authorization and CORS and blocks external requests. It covers upload and stop, result provenance, partial retry, report chat, language selection, PDF and decoded image previews, attachment replacement, and expiry and deletion. Browser keyboard actions cover Tab, Shift+Tab, Enter, Escape and focus restoration. WebKit uses programmatic focus followed by Enter for the skip-link check. Actual Safari, native mobile file pickers, hardware, and screen readers still require direct verification.

`python -m evaluation.release_benchmark` completed single-file, three-file, ten-file, 9 MiB padded PDF, three-session concurrency, and combined analysis and 20-turn chat workloads. The six-upload burst produced four completions and two controlled 503 responses. Successful burst p50 was 746.4 ms and p95 was 750.5 ms. Across all workloads the fake SDK saw 40 attempts and session, task and result-state cleanup returned to zero. These short in-process measurements do not establish hosted capacity.

`python -m evaluation.benchmark --scenarios --repeats 5` produced two successes, one failure and one simulated retry in each mixed fault wave. Cancellation after two active fake calls published zero responses and took 0.23–0.37 ms. The backend suite separately exercises the retained-result ceiling, provider cooldown, throttling, shutdown, and revoked credentials. Hosted memory, latency and proxy handling remain unmeasured.

## Readiness by gate

| Gate | Decision |
| --- | --- |
| GitHub push | Ready only after the specified manual checks. The safe target is the proposed review branch after dashboard and hooks verification. |
| Render and Netlify | Native Python and direct HTTPS routing prepared and exercised locally. Dashboard settings and actual hosting behavior are unverified. Docker is an optional same-host path. |
| Hosted CI | Workflow reviewed and equivalent local checks run. No hosted run verified. |
| AI reliability | Offline extraction and conversation verification passed. Live extraction, clinical safety, language quality, provider latency and privacy approval remain outstanding. |
| Public launch | Blocked until hosted, medical, privacy, assistive-technology and release-governance gates are satisfied. |

[Audit plan](final-audit-plan.md) · [Phase 6 implementation report](phase-6-report.md) · [Hosting configuration](deployment/netlify-render.md) · [GitHub release checklist](github-release-checklist.md)
