# Scanora 2.0 repository cleanup

## Baseline and scope

The December 4, 2026 checkout started clean on `main` at `1f7e43c3286eaee9898fe40366a4916410f87d35`. The baseline passed 358 backend tests, 124 frontend tests, and all 36 offline conversation scenarios. The frontend lint and production build passed. Backend Pytest deselected its live integration test. The extraction evaluator ran six synthetic cases and reported 24 intentional fixture discrepancies.

The inventory used Git's complete tracked list, untracked and ignored status, checkout file sizes, and SHA-256 hashes for candidate duplicates. Reachability review covered application entry points, JavaScript imports and lazy imports, Python definitions and call sites, source and test references, script and QA entry points, CI, and both deployment paths. The largest modules were inspected for boundaries and cleanup candidates. The current single-instance, temporary-session architecture guided the review.

## Original inventory

| Original location | Files | Classification |
| --- | ---: | --- |
| Repository root | 7 | Active project and design documentation, environment example, ignore rules, Docker build files, and Netlify configuration. |
| `.github/prompts/` | 29 | Optional development workflow with scripts, CSV data, and prompt documentation. |
| `.github/workflows/` | 1 | Required offline quality workflow. |
| `backend/` root | 11 | Production entry points, API, runtime settings, state, constraints, manifests, and Pytest configuration. |
| `backend/services/` | 9 | Production extraction, document evidence, measurement evaluation, provider limits, and chat. |
| `backend/evaluation/` | 14 | Development and release tooling, fixture generation, offline evaluation, gated live commands, and reference documentation. |
| `backend/evaluation/dataset/` | 4 | Synthetic reports, extraction predictions, source evidence, and conversation scenarios. |
| `backend/tests/` | 30 | Automated tests, isolation and helper code, and a synthetic PDF fixture. |
| `deploy/` | 3 | Optional Compose and reverse-proxy deployment configuration. |
| `docs/` outside QA | 23 | Active security and operations references, evaluation evidence, and historical implementation and audit records. |
| `docs/qa/` | 135 | Five QA indexes, two browser runners, and 128 screenshots. Four screenshots were exact duplicates. |
| `frontend/` root and `public/` | 8 | Package manifests, lockfile, dev and build configuration, HTML entry point, local setup pointer, and branding. |
| `frontend/src/` and components | 43 | Production React source and stylesheet, co-located automated tests, and test setup. |
| `tools/` | 1 | CI and local secret scanner. |
| **Total** | **318** | |

Ignored files included the root environment file, local editor settings, installed dependencies, the Python virtual environment, caches, bytecode, a local debug log, and `frontend/dist/`. The baseline had no untracked Git-visible work. These local files were inventoried by path and purpose. The environment and debug log contents were excluded from the review.

## Cleanup decisions

| Deleted file | Retained evidence | Reason |
| --- | --- | --- |
| `docs/qa/phase-2/before/upload-empty.png` | [Before landing](qa/phase-2/before/landing-1440.png) | Identical bytes, including the empty upload state. |
| `docs/qa/phase-2/after/upload-empty.png` | [After landing](qa/phase-2/after/landing-1440.png) | Identical bytes, including the empty upload state. |
| `docs/qa/phase-6/chromium/answer-320.png` | [320 px answer](qa/phase-5/after/answer-320.png) | Identical Chromium capture. |
| `docs/qa/phase-6/chromium/citation-original.png` | [Original PDF citation](qa/phase-5/after/citation-original.png) | Identical Chromium capture. |

SHA-256 comparisons verified all four pairs before removal. The Phase 2 and Phase 6 indexes now link to the retained copies. Distinct before and after states, Firefox and WebKit captures, and required synthetic fixtures remain available. The four removed paths represented 386,109 bytes in the checkout.

The code cleanup removed six unused stylesheet selectors and the private `_count` formatter from the offline extraction runner. The selectors had no application markup, dynamic class construction, fixture, or browser selector references. The formatter had no imports or calls. The evaluation summary still uses `_percent` and its existing formatting path. A machine-specific comment was removed from the environment loader.

The Phase 4 and Phase 5 browser runners default to the ignored `docs/qa/output/` directory. `SCANORA_QA_OUTPUT` supports an explicit location. The Phase 4 runner initially failed because its old assertion expected a generic reply for a selected finding. It now uses the fixture server's grounded chat mode and verifies the selected measurement's citation before and during retry and its removal after the new analysis takes over. Both runners use loopback URLs. The root ignore rules also cover common coverage output and designated local scratch and report directories. The tracked PDF and JSON fixtures still resolve.

## Organization and documentation

The [project README](../README.md) now introduces the actual product, links to the live application and tracked workflow badge, and shows four representative archived synthetic screenshots. It covers the workflow, stack, local startup, environment settings, tests, deployment, privacy, limits, roadmap, and license status. The detailed module map and HTTP endpoints now live in [Architecture and API](architecture.md).

The [documentation index](README.md) separates current operating references from the Phase 1–6 plans and reports, evaluations, stabilization audit, and Phase 5.1 record. Historical text and evidence keep their paths. The archive is organized through the index, with zero file moves. [Browser QA](qa/README.md) consolidates the setup duplicated in three historical browser pages. The [release checklist](github-release-checklist.md) applies to the currently reviewed branch and revision. The [data flow guide](security/data-flow-and-retention.md) documents the provider's current user-question-only history. The [evaluation guide](../backend/evaluation/README.md) records the current synthetic extraction fixture size and its scope. The [changelog](../CHANGELOG.md) records milestones under the established Scanora 2.0 version and leaves the cleanup under Unreleased.

```text
Scanora/
├── .github/              Offline CI and optional design prompt tooling
├── backend/
│   ├── services/         Provider, evidence, measurement, and chat modules
│   ├── evaluation/       Offline tools, synthetic datasets, and gated live review
│   └── tests/            API, provider, safety, and privacy checks
├── deploy/               Optional container and reverse proxy
├── docs/
│   ├── deployment/       Netlify and native Render deployment
│   ├── operations/       Release, rollback, and incidents
│   ├── security/         Data flow, retention, and threat model
│   ├── qa/               Test setup, runners, and archived evidence
│   └── phase-*.md        Indexed implementation and evaluation history
├── frontend/
│   ├── public/           Static branding
│   └── src/              React workspace, styles, and co-located tests
└── tools/                Repository checks
```

## Dependencies and deployment

The existing imports, lazy imports, build plugins, tooling, and tests account for the direct dependencies. The 41 Python constraints and the npm lockfile were retained. The installed `@types` packages support editor tooling. FastAPI supplies Pydantic and Starlette, whose APIs are used directly and whose versions are already constrained. The GitHub prompt toolkit remains a separate optional workflow, confirmed with a local search command. The Compose, NGINX, and Docker files remain the documented same-origin option.

The Netlify artifact uses `netlify.toml`, the same frontend build command and publish directory, and HTTPS for its API origin. The Render native startup command remains `python -m serve_production --render`. The local smoke uses the same one-worker topology, provider disablement, and CORS policy. No hosting dashboards were used in this review.

## Before and after

Counts use the original tracked file list and the final Git-visible working tree, including new documentation and excluding removed paths. Checkout bytes exclude `.git` history, installed dependencies, caches, ignored local data, and generated builds. Markdown documents include the design prompt references. Source file counts include backend runtime Python and frontend runtime JavaScript, JSX, and CSS.

| Metric | Before | After |
| --- | ---: | ---: |
| Git-visible project files | 318 | 319 |
| Production source files | 43 | 43 |
| Markdown documents | 34 | 39 |
| Archived QA screenshots | 128 | 124 |
| Git-visible checkout bytes | 9,766,845 | 9,391,687 |
| JavaScript direct runtime / dev dependencies | 4 / 10 | 4 / 10 |
| Python direct runtime / additional dev dependencies | 7 / 2 | 7 / 2 |
| Python locked packages | 41 | 41 |
| Duplicate files removed | | 4 |
| Other files removed | | 0 |
| Files moved | | 0 |

The byte savings apply to the current checkout. Git history retains the earlier artifacts.

## Verification

| Command or check | Baseline | Final |
| --- | --- | --- |
| `python -m pytest -q -p no:cacheprovider` from `backend/` | 358 passed, one live case deselected | 358 passed, one live case deselected |
| `npm test -- --pool=threads --maxWorkers=2` from `frontend/` | 124 passed | 124 passed |
| `python -m evaluation.runner` | Six cases, 51 aligned values, 24 authored discrepancies | Same fixture results |
| `python -m evaluation.source_runner` | 12 gold, 12 predicted, 11 aligned | 11 aligned, zero provider calls |
| `python -m evaluation.chat_runner` | 36 of 36, zero provider calls | 36 of 36, zero provider calls |
| `npm run lint` and `npm run build` | Passed, 43.08 kB CSS | Passed, 41.96 kB CSS |
| Local Vite and Uvicorn startup | | Passed. Vite index and proxied API health 200, provider-disabled readiness 503. |
| Synthetic Netlify artifact | | Passed. The generated CSP contained the configured HTTPS API origin, with no redirect file. |
| Native Render startup with provider disabled | | Passed. Health 200, readiness 503, API docs 404, configured CORS origin accepted, unapproved origin omitted. |
| `node docs/qa/phase-4/run.cjs` and `node docs/qa/phase-5/run.cjs` | | Both passed in mocked Chromium. Zero violations across 6 and 12 scoped axe scans, respectively. Output paths verified. |
| `python -m pip check`, `npm audit`, and `python -m pip_audit --strict -s osv --no-deps --disable-pip -r backend/requirements.lock.txt` | | No broken Python requirements or known advisories reported for the locked dependencies. |
| `python tools/check_secrets.py`, `git diff --check`, and internal documentation links | | Passed. The scan found no candidate credentials and the reviewed relative links resolved. |

The backend suite includes SDK wire compatibility, citation, medical safety, session ownership, upload validation, and cancellation regressions. The existing Starlette TestClient deprecation warning remains. Offline extraction numbers describe authored fixtures. They do not establish clinical performance.

## Deferred candidates and review limits

- `backend/main.py`, `App.jsx`, and `ReportChat.jsx` are the largest application orchestration files. Existing test seams and the recent conversation changes make a broad split higher risk than the current cleanup warrants.
- Version 1 chat compatibility, browser storage migration, and legacy extraction fields have test coverage. Removing them requires a separate compatibility decision.
- Evaluation alignment remains name-based. Its existing shortcut is a documented limit and would need a dedicated evidence-driven change.
- Distinct historical screenshots and development prompt assets remain useful evidence or optional tooling. Ignored logs, environment files, tool installations, and local caches remain under operator control.
- No live Gemini evaluation, hosted CI run, or hosted deployment was performed for this cleanup. Broader medical safety, real-report processing, and physical-device and assistive-technology checks remain release gates.

Recommended commit message: `chore: clean up repository and organize Scanora documentation`
