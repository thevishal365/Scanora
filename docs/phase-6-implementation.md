# Phase 6 implementation plan

The application uses anonymous, process-local state. Preserve one Uvicorn worker and one replica. Use the existing Vite frontend and FastAPI backend. Prepare a same-origin artifact with a loopback listener and a separate TLS ingress template. Use official provider and infrastructure documentation without contacting a deployed Scanora system.

| Work | Evidence |
| --- | --- |
| Baseline and threat model | Offline test isolation, previous phase reports, current tests and architecture review |
| Runtime and ingress hardening | Validated settings, security response headers, exact trusted proxy addresses, one-worker launcher, privacy-safe readiness, bounded shutdown |
| Provider and resource controls | Mocked request budgets, cooldown behavior, existing authentication and upload limits, concurrent release paths |
| Reproducible release verification | Locked build, CI, local browser release harness, mocked capacity measurements, scoped dependency and secret audits |
| Launch decision | Separate local, deployed infrastructure, medical safety and governance gates. Keep live tooling gated and unused. |
