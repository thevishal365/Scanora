# Phase 2 visual QA

These images show the Phase 1 comparison build and the Phase 2 build at matched viewports. Chromium used the local production frontend and FastAPI with synthetic images, PDFs and stubbed Gemini workflows. External browser requests were blocked. The report values and chat text are fixtures.

| Screen or state | Before | After |
| --- | --- | --- |
| Landing, 360 × 800 | [Before](before/landing-360.png) | [After](after/landing-360.png) |
| Landing, 390 × 844 | [Before](before/landing-390.png) | [After](after/landing-390.png) |
| Landing, 768 × 1024 | [Before](before/landing-768.png) | [After](after/landing-768.png) |
| Landing, 1024 × 768 | [Before](before/landing-1024.png) | [After](after/landing-1024.png) |
| Landing, 1440 × 900 | [Before](before/landing-1440.png) | [After](after/landing-1440.png) |
| Empty upload | [Before](before/upload-empty.png) | [After](after/upload-empty.png) |
| One selected file | [Before](before/selected-one.png) | [After](after/selected-one.png) |
| Multiple selected files | [Before](before/selected-multiple.png) | [After](after/selected-multiple.png) |
| File validation | [Before](before/validation-error.png) | [After](after/validation-error.png) |
| Analysis in progress | [Before](before/analysis-in-progress.png) | [After](after/analysis-in-progress.png) |
| Cancellation pending | [Before](before/cancellation-pending.png) | [After](after/cancellation-pending.png) |
| Cancellation confirmed | [Before](before/cancellation-confirmed.png) | [After](after/cancellation-confirmed.png) |
| Analysis failure | [Before](before/analysis-failure.png) | [After](after/analysis-failure.png) |
| Results | [Before](before/results.png) | [After](after/results.png) |
| Chat | [Before](before/chat.png) | [After](after/chat.png) |
| Replacement confirmation | [Before](before/replacement-confirmation.png) | [After](after/replacement-confirmation.png) |
| Session deletion confirmation | [Before](before/session-deletion-confirmation.png) | [After](after/session-deletion-confirmation.png) |
| Expired session recovery | [Before](before/expired-session.png) | [After](after/expired-session.png) |

Additional checks show the [320 px, ten-file state](after/stress-320-maximum.png), [landscape privacy dialog](after/stress-landscape-privacy.png), and [200% layout-zoom simulation](after/stress-200-percent-layout.png).
