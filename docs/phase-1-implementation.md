# Scanora Phase 1 implementation

## Baseline and scope

Working tree was clean. Offline Pytest passed 242 tests with one live Gemini test deselected. Vitest passed 99 tests and failed two in `App.test.jsx` (stale attribution expectation and attachment-time storage cleanup). Lint and production build completed.

| Confirmed finding | Impact and likelihood | Implementation risk |
| --- | --- | --- |
| `backend/main.py` exposes status via a task ID in a URL and has no session owner on tasks | High impact if an ID leaks through logs or sharing | High, coordinated API migration |
| `services/analysis_token.py` signs readable report JSON and can reuse the provider key; `chatStorage.js` uses this token in keys | High impact, automatic for completed scans | Medium, established chat contract changes |
| `gemini_service.py` shares extraction results across users; task cleanup only runs during API traffic | High impact, routine retention beyond intended use | Medium, process-local lifecycle and limits |
| `App.jsx` Stop aborts client polling only, and attaching files clears results | High likelihood during ordinary use | High, competing upload, Stop and completion responses |
| `main.py` parses multipart before applying limits, echoes filenames in errors, and logs exception data; the Gemini service logs upstream text | High impact when receiving malformed inputs or provider errors | Medium, parser limits and logging boundaries |
| Python dependencies are floating; frontend attribution and privacy copy have drifted | Medium operational and privacy impact | Low, lock and copy updates |

## Design and engineering review

Use an opaque, randomly generated bearer held in React memory. This works across the static frontend and separate API origins, without ambient cookies. Use an HTTPS API, explicit CORS origins, JSON or header identifiers and `Cache-Control: no-store`. Remove historical Scanora browser keys on startup. A refresh starts a clean browser view. A replacement explicitly deletes the old session before creating a new one, and deletion failure preserves the current view.

Keep session, task and report-context state in the FastAPI event loop. Check ownership and expiration before any state access. Keep a single report copy per completed task (index it by opaque context ID), clear it on expiration/deletion, and cancel active analysis/chat on deletion. Bound sessions, records, upload slots and provider concurrency. Use a monotonic clock and a periodic lifespan cleanup loop. Reject new work at capacity without evicting live results. Use task execution and terminal-retention deadlines independently. Production validates CORS origins and provider credentials; bearer generation needs no signing secret.

`POST /api/session` returns the bearer and session expiry. `DELETE /api/session` revokes it. `GET /api/privacy` returns configured retention values. Sensitive calls take `Authorization: Bearer …`. `POST /api/analyze/reserve` returns a queued task so Stop can cancel it while uploading. `POST /api/analyze` accepts multipart and the optional `X-Scanora-Task` reservation header. `POST /api/analyze/status`, `/api/analyze/cancel` and `/api/analyze/delete` accept `{"task_id":"…"}` in the body. The previous URL-based status route is retired. `/api/chat` retains its request and response shape with an opaque `analysis_id`. Foreign or unknown identifiers return identical errors. Cancellation wins only while queued or processing; an already complete result stays complete. Cancellation of the local worker cannot establish what the provider did with a submitted request.

Maintain `queued → processing → completed | failed | cancelled | expired`. Cancel queued work before execution and cancel the asyncio worker during requests or retry delays. Recheck state and deadline before publishing results. The API bounds upload size before and during multipart reads and structurally validates images and PDFs. Logs carry request correlation, timing and fixed provider error categories. The extraction schema and deterministic range evaluation stay in place.

## Implementation order and checks

1. Establish security regression tests for owner isolation, token handling and cancellation. Introduce state/configuration, ownership routes and cleanup, then remove the global cache and signed token.
2. Enforce streaming request limits, file inspection, rate/concurrency limits and fixed logging categories. Verify with synthetic files, byte and dimension/page boundaries, provider mock errors and timed worker tests.
3. Wire React sessions and reserved tasks into `App.jsx`, `runScope.js` and report chat. Verify Stop, late responses, attachment staging, confirmation, failed deletion and expired-session recovery using Vitest and a local browser if available.
4. Resolve and verify Python dependency locks, rerun npm clean install/audit, and update setup and privacy disclosures. Run the full offline suite, lint, build, diff review and browser checks. Record exact results in the implementation report.

Single worker, single replica. Restarts invalidate sessions and results. Local cancellation cannot guarantee provider cancellation, and Scanora deletion does not change Google retention. Local IP limits do not coordinate across processes. Production routing and provider terms/configuration need verification before real reports are enabled.
