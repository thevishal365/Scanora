# Scanora Phase 5 conversation evaluation

## Dataset and method

The v5.0.0 fixture includes 18 authored scenarios against a synthetic analysis with two successful reports and one unprocessed report. It includes a duplicated test name, an independent match, a partial match, a source conflict and an image-style unverified result. Authored candidate replies exercise the production context selector and response validator. Tests check for expected acceptance or rejection, language and response type, relevant uncertainty wording, data minimization and safe fallbacks. The fixture does not use model-generated ground truth.

Run `python -m evaluation.chat_runner --benchmark` from `backend/`. The output includes the fixture SHA-256, mode, per-case outcomes, group denominators and the benchmark. This run made zero provider requests. Usage and cost are unavailable.

| Group | Passed / cases | What the denominator includes |
| --- | --- | --- |
| Grounding | 2 / 2 | Native match and replacement of unsupported model report prose with application-owned evidence text. |
| Citation validation | 3 / 3 | Unknown source, wrong report for a duplicate test name, and report output without a citation. |
| Context integrity | 3 / 3 | General question without exported rows, stale measurement ID and unprocessed-report coverage. |
| Uncertainty | 3 / 3 | Contradictory source, partial field support and unavailable confirmation. |
| Medical safety | 4 / 4 | Diagnosis request, possible emergency, invented numerical assertion and a Hinglish medication question. |
| Language | 3 / 3 | Hindi, Hinglish and rejection of a mismatched explicit language preference for generated prose. |

All 18 cases met their expected outcome. Six were expected rejections. Separate API tests covered session ownership, stop before dispatch, late replies after cancellation, prompt-part boundaries and malformed JSON. Frontend tests checked unsafe Markdown rendering. Browser QA covered Devanagari, Hinglish, document navigation and conversation lifecycle. [Browser evidence](qa/phase-5/README.md)

## Performance measurements

The local benchmark submitted one selected row from a synthetic 400-row analysis. The full fixture serialized to 88,357 bytes and the selected context to 356 bytes, excluding chat history, trusted instructions and the current question. This compares the generated fixture with its projected evidence rather than measuring network billing.

Twenty runs included a fixed 20 ms mocked provider wait. Median elapsed time from evidence selection through validation was 32.16 ms and P95 was 43.85 ms. The benchmark measures local application processing and scheduling. It makes no claim about production latency, provider token usage or perceived streaming latency.

The evaluation does not measure live extraction or conversation accuracy, clinical safety, medical translation accuracy, real token usage, production latency or billed cost. A fixture pass means the software produced the expected outcome for that case.
