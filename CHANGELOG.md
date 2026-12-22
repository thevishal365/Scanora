# Changelog

## Unreleased

- Replaced the S monogram with the Report Insight symbol, stacked it above SCANORA, and refreshed the browser icons and tab title.
- Added responsive homepage navigation, a three-step guide, project background, and frequently asked questions. Privacy opens Data & Privacy. The footer now uses the current year.

- Reorganized the README and documentation index around current setup, architecture, operations, and historical evidence.
- Removed byte-identical QA copies and isolated new browser captures from archived evidence.
- Removed unused stylesheet rules and an unused offline evaluation formatter.

## Scanora 2.0

These entries record implementation milestones under the established project version.

- **Foundation and security.** Introduced anonymous session ownership, temporary server-side results, upload validation, cancellation, and offline test isolation. [Phase 1](docs/phase-1-report.md)
- **Interface refinement.** Improved the responsive upload, progress, recovery, and privacy flows. [Phase 2](docs/phase-2-report.md)
- **Results and sources.** Added report-wise findings, searchable measurements, original report previews, and deterministic printed-range comparisons. [Phase 3](docs/phase-3-report.md)
- **Extraction reliability.** Added independent checks against supported native PDF text, field-level verification states, and per-report retry. [Phase 4](docs/phase-4-report.md)
- **Grounded conversation.** Added the version 2 chat contract, owned citations, bounded context, cancellation, and English, Hindi, and Hinglish replies. [Phase 5](docs/phase-5-report.md)
- **Production hardening.** Added production startup checks, CI quality gates, bounded provider work, and operational and release guidance. [Phase 6](docs/phase-6-report.md)
- **Gemini chat schema correction.** Removed an unsupported wire-schema property while retaining strict local reply validation. Added sanitized error diagnostics and SDK serialization tests. [Commit](https://github.com/thevishal365/Scanora/commit/07b6b0ad0f83c4f5818522f1f82f45be508ab68a)
- **Conversational relevance.** Separated general definitions from report facts, improved follow-up context, and expanded synthetic conversation evaluation. [Phase 5.1](docs/conversation-quality-refinement.md)
