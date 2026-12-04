# Scanora Phase 6 release decision

| Gate | Status | Evidence and next decision |
| --- | --- | --- |
| A. Local engineering readiness | Partially verified | Offline implementation, browser results, automated regressions, and synthetic benchmarks are recorded in the Phase 6 report. Physical-device and assistive-technology testing and complete stress coverage remain pending. |
| B. Infrastructure readiness | Implemented but unverified in deployment | The selected release uses [Netlify and Render Native Python](deployment/netlify-render.md), with a one-worker API and separate frontend policy. Verify actual routing, deployed TLS, confirmed runtime and one-instance settings, shared proxy rate buckets, logging, availability and rollback. Docker is optional. |
| C. AI reliability and medical safety | Blocked | Offline evaluations and opt-in synthetic live tools are available. An approved provider evaluation, qualified safety review, and decisions on source-verification limitations and acceptable medical use are required. |
| D. Privacy and release governance | Blocked | Data flow, retention, secret handling, and incident procedures are documented. Confirm the actual provider service terms and account configuration, legal obligations, privacy policy and user disclosures, and operational ownership in the target region. Obtain explicit release approval. |

The current artifact is suitable for controlled synthetic verification. Public release and processing of real reports require Gates B–D and completion of the relevant local verification work. The deployment configuration defaults to provider dispatch disabled.

- [Implementation evidence and outstanding work](phase-6-report.md)
- [Threat model](security/threat-model.md)
- [Data flow and provider assessment](security/data-flow-and-retention.md)
- [Release and rollback runbook](operations/runbook.md)
- [Browser, accessibility, and device QA](qa/phase-6/README.md)
