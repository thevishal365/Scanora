# Scanora documentation

## Current references

| Topic | Reference |
| --- | --- |
| Project overview, local setup, and configuration | [Project README](../README.md) |
| Application responsibilities, data flow, and HTTP API | [Architecture and API](architecture.md) |
| Netlify and Render settings and staging checks | [Deployment guide](deployment/netlify-render.md) |
| Health, readiness, release, rollback, and incidents | [Operations runbook](operations/runbook.md) |
| GitHub and hosting integration checks | [GitHub release checklist](github-release-checklist.md) |
| Release gates and outstanding validation | [Production readiness](production-readiness.md) |
| Data handling and security boundaries | [Data flow and retention](security/data-flow-and-retention.md) · [Threat model](security/threat-model.md) |
| Synthetic evaluation and bounded live review | [Evaluation guide](../backend/evaluation/README.md) · [Conversation quality refinement](conversation-quality-refinement.md) |
| Browser fixtures, local commands, and evidence | [Browser QA](qa/README.md) |
| Report Insight branding, homepage navigation, and screenshots | [Design guide](../DESIGN.md) · [Product screenshots](../README.md#screenshots) · [Data & Privacy](assets/screenshots/privacy-1440.png) |
| Implementation milestones | [Changelog](../CHANGELOG.md) |

## Implementation archive

These records describe decisions, limitations, and verification at the time of each phase. Their original paths keep historical GitHub and QA links usable. Use the current references above for operating instructions.

| Phase | Plan | Report | Evaluation and evidence |
| --- | --- | --- | --- |
| 1 · Foundation and session security | [Plan](phase-1-implementation.md) | [Report](phase-1-report.md) | |
| 2 · Responsive interaction and design | [Plan](phase-2-implementation.md) | [Report](phase-2-report.md) | [Browser evidence](qa/phase-2/README.md) |
| 3 · Results and original sources | [Plan](phase-3-implementation.md) | [Report](phase-3-report.md) | [Browser evidence](qa/phase-3/README.md) |
| 4 · Extraction reliability and independent evidence | [Plan](phase-4-implementation.md) | [Report](phase-4-report.md) | [Extraction evaluation](phase-4-evaluation.md) · [Browser evidence](qa/phase-4/README.md) |
| 5 · Grounded conversation | [Plan](phase-5-implementation.md) | [Report](phase-5-report.md) | [Conversation evaluation](phase-5-evaluation.md) · [Browser evidence](qa/phase-5/README.md) |
| 6 · Production readiness | [Plan](phase-6-implementation.md) | [Report](phase-6-report.md) | [Cross-browser evidence](qa/phase-6/README.md) |
| Stabilization and release candidate | [Plan](final-audit-plan.md) | [Audit](final-audit-report.md) | |
| 5.1 · Conversational relevance | | [Refinement and evaluation](conversation-quality-refinement.md) | |
| Repository cleanup | | [Inventory and verification](repository-cleanup-report.md) | |
