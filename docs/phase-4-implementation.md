# Scanora Phase 4 implementation

## Baseline and priorities

The Phase 3 test marker could be overridden and the test activated itself when credentials were available. The offline harness now strips inherited credentials, disables dotenv, blocks unexpected network use and always deselects provider tests. A fresh run with synthetic inherited credentials passed 289 backend tests and deselected the live test. The frontend passed 118 tests. The existing offline mock dataset contains 6 cases and 53 gold measurements. It aligned 51 of 52 predictions and detected 24 deliberate discrepancies.

The backend already bounds file sizes, PDF page counts and image dimensions. It validates provider outputs and assigns source IDs before extraction. It does not independently examine source text, and its per-file loop drops all results when any one report fails. Results need three independent concepts: extraction status, source evidence status and printed-range comparison.

## Implementation order

1. Measure the sequential path with a deterministic mocked workload. Add regression fixtures for native text, matched fields, mismatches and ambiguous association before extending production code.
2. Reuse pypdf with narrower resource limits to obtain page-local source text. Match only safely associated rows. Preserve provider fields, derive evidence status independently, and abstain from comparison on conflicts involving requisite fields.
3. Bound per-analysis and process-wide provider work. Publish actual progress counts and retain successful results when a file fails. Keep terminal snapshots and deadlines ownership-scoped.
4. Integrate verification and partial outcomes into the Phase 3 components. Retry from the selected browser-held file with a fresh context. Preserve existing data and give the user a clear context policy.
5. Extend offline verification evaluation with versioned synthetic fixtures. Provide a separately gated, capped optional live command. Compare the controlled benchmark with its sequential baseline and verify the integration in Chromium.

The work stays inside the single process and browser session. It uses no OCR service, no secondary provider and no persistent source-text store.
