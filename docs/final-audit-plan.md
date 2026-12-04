# Scanora 2.0 final audit plan

The scope is stabilization, offline verification, and GitHub review preparation for the current React and FastAPI workspace. Preserve existing Phase 1–6 work and the Netlify–Render topology. Keep real reports, provider calls, commits, pushes, and deployment out of the execution path.

## Baseline

`main` starts at `10be755`, aligned with the local `origin/main` ref. Phases 1–6 are in the unstaged and untracked working tree. Backend baseline is 344 passing tests with one live check deselected. Frontend baseline is 124 passing tests with lint and build passing. Fixture extraction v3 aligns 51 of 52 predictions with 53 reference values.

## Confirmed findings and work

| Finding | Severity | Work and proof |
| --- | --- | --- |
| Native Render startup has no checked-in production path. The same-host launcher requires a static bundle, listens on loopback, and ignores the platform port. | P1 | Add explicit API-only Render mode to the existing launcher. Verify dynamic port, one worker, disabled provider behavior, missing/invalid configuration, and same-host compatibility. |
| A Netlify build can omit the API origin and request the static site's SPA fallback as an API. The API response CSP does not govern a separate Netlify document. | P1 | Select direct HTTPS Render API routing, require the origin for Netlify builds, emit a matching frontend CSP, and retire the unused catch-all fallback. Verify both build modes and browser routing. |
| Provider-disabled analysis reads and validates upload bodies before the provider rejects dispatch. | P1 | Check the switch after session authorization and before parsing provider-bound request bodies. Prove the rejected stream stays unread while health, session, and cancellation routes remain usable. |
| Required CI only exercises a Docker production launcher despite the intended native Render deployment. | P2 | Replace the required Docker smoke with native startup checks and verify the Netlify frontend configuration in the same offline workflow. Keep the Docker files as a self-hosted alternative. |
| Root pytest caches and debug logs could enter a broad staging operation. | P3 | Ignore the confirmed generated artifact types and verify the intended release paths. |
| The browser QA request filter blocked WebKit's local Blob image previews. | P2 | Allow Blob URLs created by the configured local frontend origin. Keep the loopback boundary and verify decoded originals across all three engines. |

Review backend ownership, cancellation, bounded extraction, deterministic comparison, evidence and grounded reply validation. Trace browser cleanup, DOM source navigation, and generated assets. Inspect Git-visible paths, historical blobs, legacy binary fixtures, advisory scans and dashboard-managed deployment risks. Finish with the full offline suites, local three-engine browser checks, capacity and fault benchmarks, native startup, built Netlify policy, and a staged-versus-unstaged review.

Dashboard settings, hosted CI, physical-device testing, live-model safety and provider governance need independent evidence. Recommend a review branch only after its deployment triggers are confirmed inactive.
