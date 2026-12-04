# Scanora Phase 3 implementation

## Baseline

The existing results view flattens all report rows into one attention list. It omits within-range and qualitative rows, full reference text, evidence and per-finding actions. A printed flag takes precedence over numerical comparison in the existing response, so the list cannot expose disagreement. Original files are cleared as soon as the analysis completes. The results and replacement flow were captured from the Phase 2 build in [the Chromium baseline](qa/phase-3/before/) at 320, 390, 768, 1024 and 1440 CSS px with synthetic reports.

## Domain and contracts

| Concept | Available data and treatment |
| --- | --- |
| Source report | The backend validates one `source_id` per uploaded file against the ordered upload slots. Use `source_label` for the filename and a generic report label when it is absent. Preserve source order. Date and verified report type are unavailable. |
| Extracted measurement | Preserve `name`, `value`, `unit`, `reference_range`, `printed_flag`, `extraction_status`, `page` and `evidence_text`. Use the validated report ID plus the row ordinal for stable identity within a completed result. Never merge same-name measurements. |
| Evaluated status | Add server-derived `comparison_status`, `comparison_reason`, `report_flag`, `flag_conflict` and optional `range_position` to validated response rows. Preserve the existing `evaluation_status` contract for earlier callers. Earlier replies lacking the new comparison use the old status if it conveys an actual comparison. |
| Source evidence | Page and text are Gemini extraction metadata. Present the page as reported by extraction and the snippet as extracted text. A document view checks page availability and shows the page without claiming independent verification or a precise highlight. |

The overview uses four exclusive measurement buckets: within range, outside range, qualitative, and unevaluated. Outside splits into above and below. The separate report-flag and conflict counts can overlap these buckets. Findings include above/below comparisons, abnormal or otherwise unresolved original flags, and established flag conflicts. Normal-direction flags remain raw source information. Only known direction markers can establish a conflict. Qualitative values get no numerical interpretation.

The backend derives comparison metadata from its existing parser and comparator even when an original flag takes precedence in the earlier status. Preserve exact display text. Support scientific notation conservatively so an exponent cannot be mistaken for a unit. The reference indicator uses a position fraction only for exact values with narrow, eligible two-sided semantics and known compatible units. Outside positions occupy categorical end zones. Avoid plotting censored numbers, one-sided thresholds, zero-width intervals, absent or incompatible units and ambiguous ranges. The printed text and status remain visible in all cases.

## Workspace

Use the Calm Clinical Editorial frame with an overview, three labeled view controls and a single report reading area. Findings are grouped by uploaded report. All results offers name search and report, status and flag filters with a reset action. Pagination bounds rendered rows to 24 without removing any rows from the search or totals. Compact detail rows show printed values, range and source details. Use native controls, wrapping values, status text, clear empty states and native modal focus restoration.

Retain only the original submitted `File` objects in the current in-memory result. Link `source-N` to the exact submitted slot, never by filename or report array position. Closing a viewer revokes image/download URLs and releases PDF work. Clearing, replacing or expiring the result drops originals and closes the viewer. Staging and cancelling replacement preserve the current originals. Refresh starts a fresh session view. No document upload endpoint or separate retention service is needed.

Render image files locally. Use a lazy PDF.js renderer and same-origin worker for browser-local page previews with bounded canvas size and page controls. Render pixels without annotation or scripting UI. Offer a local download if the viewer cannot render the report. Bind the Explain action to the currently displayed measurement using its backend source ID and one-based ordinal. Show the extracted fields beside the editable question and keep extracted strings in the report data supplied to chat. Preserve chat history and let the user review the question before sending.

## Implementation and verification

1. Add deterministic evaluator and parser regressions, then expose additive comparison data after schema validation.
2. Build the presentation adapter and overview, filters and grouped findings. Add test coverage for duplicate names, values, status, uncertainty and original flags.
3. Connect the in-memory source file mapping, local viewer and finding-specific chat. Exercise focus, lifetime cleanup and compatibility with session expiry and replacement.
4. Run Pytest, Vitest, lint, build, Chromium and scoped axe checks. Match baseline captures, stress 320 CSS px and large result sets, and record transfer and rendering measurements. Use the results-layer baseline as the comparison for file size and the count of DOM nodes. Stop at extracted information and source transparency.

Local verification uses synthetic data and a mocked Gemini service. Provider configuration, independent evidence verification, clinical urgency, longitudinal comparisons, streaming chat and production deployment are outside this work.
