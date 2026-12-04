# Scanora Phase 6 implementation report

The later [final audit](final-audit-report.md) records the selected Netlify and Render Native Python deployment and the status of its local verification.

Phase 6 adds a provider-disabled production startup path, bounded provider attempts and retained results, a same-origin release artifact, and a controlled release workflow. It preserves the private, short-lived sessions and the Phase 1–5 upload, findings, source, and chat flows. Public release is blocked by deployment, live-model safety, and privacy requirements. See the [readiness decision](production-readiness.md).

## Confirmed issues and implementation

- Provider concurrency limited simultaneous work but did not bound the total attempts dispatched across sessions. `backend/services/provider_limits.py` and `gemini_service.py` now charge every admitted SDK attempt to a rolling process-wide and per-session allowance. Both default to 60 attempts. Quota or authentication failure, or six consecutive transient failures, can pause dispatch for 30 seconds. Additional paid probes are unnecessary. Paid costs and provider quotas still need account-level controls.
- A process restart destroys report state. `backend/serve_production.py`, `Dockerfile` and `deploy/` enforce or declare one worker and one replica with a loopback listener. Production validates exact HTTPS origins and explicitly trusted proxy IPs, suppresses API docs, and defaults to provider disabled. The NGINX template includes TLS, HSTS, forwarding replacement, byte caps, and disabled proxy buffering, caching, and access logging. Test actual ingress before accepting real traffic.
- The health endpoint only described process health. `/api/ready` adds a small local readiness check, returning 503 with provider disabled or configured dependencies absent. Shutdown revokes sessions and waits for bounded cleanup. Production app responses add CSP, frame protection, referrer and permissions policy, and no-store on API data. PDF rendering disables its JavaScript evaluation option.
- The result count and individual result size already had bounds. Session state now also enforces a 32 MiB aggregate serialized result limit and releases capacity at deletion. JSON wire limits are 192 KiB for ordinary API requests and 30 MiB plus 256 KiB for uploads. Individual uploads remain capped at 10 files, 10 MiB each, and 30 MiB combined. The process admits up to 64 API requests, four simultaneous uploads, four active analyses, and eight active chat workers. These are implementation bounds. Interpreter memory, SDK buffers, and temp files need separate host checks.
- Production logs emit bounded status, duration, task outcome and provider usage fields. Secrets, reports and conversations are excluded from ordinary instrumentation. `tools/check_secrets.py` checks Git-visible text and reports locations without exposing candidate secrets. The working-tree check does not establish historical or infrastructure credential hygiene.
- `.github/workflows/quality.yml` defines locked installs, offline unit tests and evaluations, advisory scans, Chromium synthetic regression, and the container build and smoke check. Ordinary CI uses neither production secrets nor live Gemini. The [operations runbook](operations/runbook.md) explains release revision tracking, rollout, known session loss, rollback, and incident ownership.
- Updated `.env.example`, project setup documentation, and the evaluation guide document startup settings and approved live-evaluation prerequisites. The [threat model](security/threat-model.md) and [retention review](security/data-flow-and-retention.md) capture remaining exposures and external requirements.

## Verification

Windows 11 workspace with Python 3.14.10 and Node 22.23.5. Ordinary backend tests strip external credentials and disable live evaluation. Browser and benchmark harnesses replace the SDK with a synthetic-only implementation.

| Command or check | Observed result |
| --- | --- |
| Backend `python -m pytest -q` | Baseline 335 passed. Phase 6 reached 344 passed, one live test deselected. Existing Starlette deprecation warning on the HTTPX test client. |
| Frontend `npm test -- --maxWorkers=4` | 124 passed across 15 files. |
| `npm run lint`, `npm run build` | Passed. Initial JS 266.26 kB, 81.61 kB gzip. Markdown and PDF viewer use lazy chunks. The PDF worker remains the largest artifact at 1,271.91 kB. These are build sizes. Network and device performance still require separate measurement. |
| Offline extraction `python -m evaluation.runner` | 51 aligned of 52 predictions and 53 reference values. Deterministic status 48/51. The 24 discrepancies are intentionally seeded in the synthetic predictions. |
| Offline verification `python -m evaluation.source_runner` | 11 aligned of 12 predictions and 12 reference values. 3/3 verified matches correct, 2/2 conflicts identified, 4/4 expected abstentions, and 11/11 aligned comparisons correct in these fixtures. |
| Offline conversation `python -m evaluation.chat_runner --benchmark` | 18/18 mock contract scenarios, zero provider requests. The 20-iteration run measured 33.1 ms p50 and 33.8 ms p95 with a fixed 20 ms fake provider delay. |
| Dependency and secret checks | `pip check` passed. `pip-audit 2.10.1` with OSV reported zero known advisories in the Python lock set. `npm audit` reported zero known advisories in the frontend tree, including build dependencies. The working-tree scan found no credential candidates in Git-visible text. Docker Hub returned both pinned base-image manifests. |
| Local production launcher | Index and health 200, readiness 503 with dispatch disabled, API docs 404, unauthorized chat 401, CSP on index, and allowed CORS preflight with no-store. The production Vite build rejected an HTTP API origin. |
| Browser and accessibility | Chromium, Firefox, and WebKit passed. Each engine reported zero violations across 12 scoped axe checks. See the [browser matrix](qa/phase-6/README.md) for keyboard coverage, evidence, and limitations. |

OSV and npm advisory results reflect the dependencies and data available at scan time. The PyPI advisory service timed out, so the pinned Python scan uses OSV. Python constraints pin versions without per-file hashes. The OCI base images are pinned by digest, but the container build, OS image advisory scan, and hosted CI execution were unavailable in this workspace.

### Synthetic performance and overload

`python -m evaluation.release_benchmark` exercised the ASGI upload, analysis, polling and deletion path with native synthetic PDFs and a synthetic PNG. The fake SDK delays were about 200 ms for PDFs and 700 ms for images. Measured latency is end-to-end through completed status. Percentiles are nearest rank for successful samples.

| Workload | Completed | Capacity rejections | p50 | p95 | Process CPU time for the workload |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single image | 1 | 0 | 767 ms | 767 ms | 94 ms |
| One mixed three-file analysis | 1 | 0 | 980 ms | 980 ms | 141 ms |
| One ten-file analysis | 1 | 0 | 1,631 ms | 1,631 ms | 141 ms |
| Three simultaneous mixed sessions | 3 | 0 | 969 ms | 1,167 ms | 203 ms |
| Six simultaneous one-file requests | 4 | 2 with 503 | 775 ms | 777 ms | 156 ms |
| Padded 9 MiB PDF | 1 | 0 | 325 ms | 325 ms | 78 ms |
| Ten-file analysis overlapping a second session's analysis and 20-turn chat request | 2 | 0 | 734 ms | 1,616 ms | 156 ms |

The benchmark recorded 40 mocked attempts. Sessions, tasks and retained result bytes returned to zero. The admitted burst processed four uploads in about 0.78 seconds. The 9 MiB fixture exercises transfer and parsing of a padded native PDF. It provides no measurement of dense page contents. These short samples leave sustained saturation, host memory, and real-provider tail latency unmeasured.

The separate `python -m evaluation.benchmark --scenarios --repeats 5` run exercised mock transient failure, bounded retry, partial results, and cancellation. In all five waves two files completed, one failed, and the SDK made four simulated attempts including one retry. Cancellation after two active fake calls took 0.11–0.25 ms and published zero results. A 24-page native PDF took a median 19.04 ms to acquire text and 0.93 ms to verify. These measurements apply to the local fixture pipeline.

## Medical reliability and launch restrictions

Images and scanned PDFs can display model extraction and its explicit unverified state. Native PDF evidence covers supported text layouts and may still be partial or conflicting. Neither path validates clinical interpretation. Local OCR would require isolated CPU and memory bounds, image and layout fixtures, separate field association and exact numeric evaluation, and a policy governing when to withhold verification. Phase 6 continues to label scans and images unverified and adds no OCR service.

The synthetic extraction and conversation live runners have separate explicit opt-ins, dedicated credentials, capped requests and bytes, and no automatic provider retry. The [evaluation guide](../backend/evaluation/README.md) provides a human-review rubric and private synthetic output option. Neither live workflow was run. Review unsupported medical claims and unsafe answers per case, including language-specific failures. Synthetic data cannot establish generalization to real reports.

The provider tier, commercial terms, region, retention, governance requirements, and final disclosures remain unverified. Other residual risks include bearer theft and replay before expiry, resets of local usage ceilings on restart, denial of service at the shared edge or parser, loss of active sessions during release, and incomplete verification for image-only inputs. See the [release decision](production-readiness.md) for Gates A–D and the [runbook](operations/runbook.md) for rollback.

## Classification by requested task

| Task | Classification | Evidence or remaining work |
| --- | --- | --- |
| 1. Fresh baseline | Completed and verified | Offline suite, lint, build and synthetic dataset reruns. |
| 2. Threat model | Completed and verified | Assets, boundaries and residual risks traced to current implementation. |
| 3. Application security | Implemented but partially verified | Isolation, sanitization and limits tested locally. No independent deployed security assessment. |
| 4. Production configuration | Completed and verified | Fail-closed startup, origins, limits, trust and topology validation. |
| 5. Secrets | Implemented but partially verified | File and CI controls, synthetic credential isolation. External secret custody and repository history require operator review. |
| 6. TLS, CORS, proxy and headers | Implemented but partially verified | Local CSP and CORS verified. TLS and the trusted forwarding path await staging. |
| 7. Resource protection | Implemented but partially verified | Limit and cleanup regressions and burst evidence. Host and sustained capacity checks remain. |
| 8. Provider cost protection | Completed and verified | Mock attempt ceilings, shared budgets, cooldown and explicit disable tested. Dollar limits require account configuration. |
| 9. Deployment topology | Implemented but partially verified | Exact single-worker launcher and Compose configuration. Deployment topology still requires verification. |
| 10. Packaging | Implemented but partially verified | Locked versions, OCI digests and local frontend build. Linux image build and start await CI or Docker. |
| 11. Health and lifecycle | Completed and verified | Local liveness, readiness, private docs and shutdown regressions. |
| 12. Provider resilience | Completed and verified | Mocked retries, outage controls, sanitized failures and partial recovery. |
| 13. Observability | Implemented but partially verified | Sanitized local instrumentation with no public metrics route. Production aggregation and log retention need verification. |
| 14. Privacy and retention | Completed and verified | Source trace and local expiry, revocation and cleanup tests. |
| 15. Provider privacy and regulation | Blocked | Public documentation reviewed. Account and jurisdiction decisions require provider and professional review. |
| 16. CI and quality gates | Implemented but partially verified | Workflow prepared. Core commands verified locally. Hosted workflow still needs execution. |
| 17. Supply chain | Implemented but partially verified | Local audits and digests verified. Full image scan and supply-chain attestations pending. |
| 18. Cross-browser QA | Implemented but partially verified | Browser-engine runs use synthetic localhost. Actual Safari and physical-device workflows pending. |
| 19. Accessibility | Implemented but partially verified | Targeted axe and browser keyboard checks. Assistive technology, forced-colors and full WCAG coverage pending. |
| 20. Physical mobile | Blocked | Narrow viewport simulation and device checklist available. No physical device evidence. |
| 21. Load and stress | Implemented but partially verified | Synthetic count and overload benchmarks. Sustained and mixed resource profiles pending. |
| 22. Frontend performance | Implemented but partially verified | Production chunk sizes and lazy boundaries verified. Network and real-device measures pending. |
| 23. Live extraction preparation | Completed and verified | Opt-in and caps tested without contacting Gemini. |
| 24. Live conversation preparation | Completed and verified | Dedicated gate, fixture bounds and human rubric prepared. Live-model findings remain blocked. |
| 25. OCR limitation review | Completed and verified | Existing explicit states retained and planning requirements documented. |
| 26. Release and rollback | Implemented but partially verified | Procedures and local smoke tests available. Actual rollback and ingress exercise pending. |
| 27. Incident response | Implemented but partially verified | Incident procedures prepared. Operator drills and real alerting pending. |
| 28. User disclosures | Implemented but partially verified | Upload and privacy messaging checked in the application. Approved release policy text pending. |
| 29. End-to-end regression | Implemented but partially verified | Local test suites, browser fixture flows and release smoke. Deployed regression and physical browser debt remains. |
| 30. Maintainability | Completed and verified | Updated setup, settings, release and evaluation documentation with reusable scripts. |
