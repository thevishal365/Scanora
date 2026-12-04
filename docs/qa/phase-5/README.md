# Scanora Phase 5 browser QA

Chromium exercised the production build with a local synthetic fixture server and fake Gemini SDK. Before and after used the same synthetic native PDF and image. The before run displayed a mocked plain reply. The after run used the real structured conversation pipeline and a mocked grounded reply. The browser blocked requests outside the loopback fixture server.

| Viewport | Empty before | Empty after | Answer before | Answer after |
| --- | --- | --- | --- | --- |
| 320 × 800 | [Before](before/empty-320.png) | [After](after/empty-320.png) | [Before](before/answer-320.png) | [After](after/answer-320.png) |
| 390 × 844 | [Before](before/empty-390.png) | [After](after/empty-390.png) | [Before](before/answer-390.png) | [After](after/answer-390.png) |
| 768 × 1024 | [Before](before/empty-768.png) | [After](after/empty-768.png) | [Before](before/answer-768.png) | [After](after/answer-768.png) |
| 1024 × 768 | [Before](before/empty-1024.png) | [After](after/empty-1024.png) | [Before](before/answer-1024.png) | [After](after/answer-1024.png) |
| 1440 × 900 | [Before](before/empty-1440.png) | [After](after/empty-1440.png) | [Before](before/answer-1440.png) | [After](after/answer-1440.png) |

| Scenario | Evidence |
| --- | --- |
| Editable finding draft | [390 px before](before/draft-390.png) · [390 px after](after/draft-390.png) · [Desktop before](before/draft-1440.png) · [Desktop after](after/draft-1440.png) |
| Citation conflict and original report | [Source dialog](after/citation-original.png) |
| Image verification unavailable | [Unverified reply](after/unverified.png) |
| Partial analysis and new context after report retry | [Partial chat](after/partial-report.png) · [Updated context](after/updated-context.png) |
| Generating, stopping and recovering from an invalid reply | [Preparing](after/generating.png) · [Stopped](after/stopped.png) · [Retry](after/failed-retry.png) |
| Hindi and Hinglish | [Hindi](after/hindi.png) · [Hinglish](after/hinglish.png) |
| Formatting and reflow | [Long Markdown](after/long-markdown.png) · [200% layout zoom](after/zoom-200-percent.png) |
| Expiry | [Expired context](after/expired-context.png) |

Chromium checked source focus restoration, late-answer protection, one question per retry, replacement by latest-answer regeneration, authorized citation copy with a controlled clipboard substitute, and a new empty conversation after report retry. The half-width reflow check used 200% CSS zoom. The axe scans covered the empty chat and grounded answer at 320 px, the citation dialog and mobile retry. These checks are scoped to Chromium and automated accessibility.

## Reproducing the after run

Follow the [browser QA guide](../README.md) for the current regression runner. These screenshots record the original Phase 5 comparison.

[Phase 5 implementation report](../../phase-5-report.md)
