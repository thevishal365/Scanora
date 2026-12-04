# Scanora Phase 3 browser evidence

Chromium ran the production frontend against a local FastAPI instance with mocked Gemini responses. The synthetic report fixtures contain generated measurements and preview documents. The browser made no provider calls.

## Matched comparison

| Viewport | Phase 2 baseline | Phase 3 |
| --- | --- | --- |
| 320 × 800 | [Before](before/results-320.png) | [After](after/results-320.png) |
| 390 × 844 | [Before](before/results-390.png) | [After](after/results-390.png) |
| 768 × 1024 | [Before](before/results-768.png) | [After](after/results-768.png) |
| 1024 × 768 | [Before](before/results-1024.png) | [After](after/results-1024.png) |
| 1440 × 900 | [Before](before/results-1440.png) | [After](after/results-1440.png) |

## Results and sources

| Scenario | Baseline | Phase 3 |
| --- | --- | --- |
| Single report | [Findings](before/single.png) | [Findings](after/single.png) |
| No flagged or out-of-range findings | [Before](before/no-findings.png) | [After](after/no-findings.png) |
| All results and mobile layout |  | [Desktop](after/all-results.png) · [320 CSS px](after/all-results-320.png) |
| Search, report filter and within-range graphic |  | [Filtered result](after/filtered-within-range.png) · [No matches](after/empty-filter.png) |
| Above and below, including a one-sided or qualified comparison |  | [Grouped findings](after/grouped-findings.png) |
| Unreadable value, missing range and qualitative result | [Before](before/uncertainty.png) | [After](after/uncertainty.png) |
| Original flag disagrees with the comparison |  | [Conflict](after/conflict.png) |
| Original image, PDF page and unavailable source context |  | [Image](after/image-source.png) · [PDF page 2](after/pdf-source-page-2.png) · [Unavailable source details](after/source-unavailable.png) |
| Finding-specific chat | [General chat](before/chat.png) | [Draft](after/finding-chat-prefill.png) · [Answer](after/chat.png) |
| Replace analysis | [Before](before/replacement.png) | [After](after/replacement.png) |
| 380 extracted rows and long filename | [Before](before/large.png) | [After](after/large.png) |
| 200% layout zoom at 640 CSS px |  | [After](after/stress-200-percent.png) |

See the [implementation report](../../phase-3-report.md) for test results, performance measurements and the limits of browser and accessibility verification.
