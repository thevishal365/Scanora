# Scanora Phase 4 evaluation

## Data and method

The v3.0.0 structured-output simulation has 6 cases and 53 gold measurements. It includes valid and intentionally incorrect mocked extractions. The Phase 4 source fixture, `scanora-source-evidence` v4.0.0, contains 9 generated documents and 12 gold measurements. Seven native PDFs cover repeated names, multi-column and wrapped layouts, printed flags, qualifiers, missing and wrong page claims, and deliberately incorrect row associations. One PNG and one image-only PDF exercise the no-OCR path. Ground truth and intentional mock errors were hand-authored independently from the verifier. PDF text is generated from the fixture's page lines. Raster cases intentionally contain absent or unreadable results.

`python -m evaluation.source_runner` validates the mock JSON with the production schema, generates the source bytes, acquires native PDF text, runs field verification, and scores the results. The JSON records the mode, dataset SHA-256, timestamp, dependency versions, case-level observations and document-type breakdown. The only provider in the production application remains Gemini. The tests, benchmarks and recorded evaluation here used zero Gemini requests.

## Observed offline results

| Metric | Numerator / denominator | Result |
| --- | --- | --- |
| Measurement detection precision | 11 aligned / 12 predicted | 91.7% |
| Measurement detection recall | 11 aligned / 12 gold | 91.7% |
| Measurement detection F1 | Harmonic mean of precision and recall | 91.7% |
| Raw value / semantic value | 9 / 11 and 10 / 11 | 81.8% and 90.9% |
| Operator, unit, interval and original flag | 10 / 11 each | 90.9% each |
| Complete associated measurement | 8 / 11 aligned | 72.7% |
| Source file / reported page | 11 / 11 and 9 / 11 aligned | 100% and 81.8% |
| Reported-page availability | 11 / 12 predictions | 91.7% |
| Independent excerpt availability | 6 / 12 predictions | 50.0% |
| Unsupported extracted and omitted measurements | 1 / 12 predictions and 1 / 12 gold | 8.3% each |
| Fabricated fields | 0 / 17 independently labelled unavailable fields on aligned rows | 0% |
| Full verification coverage | 3 / 12 predictions | 25.0% |
| Verification precision | 3 eligible, correct complete matches / 3 claimed complete matches | 100% |
| Verification recall | 3 eligible, correct complete matches / 4 gold rows eligible for full matching | 75.0% |
| False complete verification | 0 / 3 claimed complete matches | 0% |
| Conflict precision / recall | 2 / 2 and 2 / 2 | 100% in the fixture |
| Comparison outcome agreement | 11 / 11 aligned | 100% in the fixture |
| Required comparison abstention | 4 / 4 aligned cases requiring abstention | 100% in the fixture |

Nine aligned native PDF predictions yielded three complete matches, one partial match, two conflicts and three unverified rows. The extra native prediction remained unverified. The image and scanned PDF each yielded one verification-unavailable result. The intentionally omitted row accounts for the difference between complete verification coverage and eligible recall. The v3 simulation separately aligned 51 of 52 predictions to 53 gold rows. It reproduced 48 of 51 expected deterministic statuses and reported 24 deliberately seeded discrepancies.

Detection aligns measurements one-to-one by the existing name-based scorer with a same-value tie preference for repeated names. A complete match requires agreement on identity, semantic value, operator, unit, interval, flag, page and extraction status on the aligned row. Raw text preservation has its own metric. Field association is assessed on the aligned row as a whole. Evidence precision additionally requires the full match to be justified by the fixture's source evidence. The no-match and conflict cases intentionally include the correct number elsewhere on the page. Zero-denominator rates appear as null. The small, deliberately seeded workload does not measure clinical or real-model accuracy.

## Controlled performance

The initial sequential baseline and Phase 4 benchmark used Python 3.14.10 on the same Windows workspace. Each file used a mocked 60 ms provider wait and five batches were measured per size. The benchmark times the task's extraction scheduling. It excludes upload, real provider latency and native PDF parsing.

| Files | Sequential baseline median | Two-slot median | Two-slot P95 | Attempts across five batches |
| --- | --- | --- | --- | --- |
| 1 | 65.3 ms | 65.9 ms | 67.9 ms | 5 |
| 4 | 266.0 ms | 133.2 ms | 136.8 ms | 20 |
| 8 | 532.8 ms | 266.3 ms | 266.8 ms | 40 |

At eight files the two-slot run measured 30.1 reports/s and a 66.55 ms median per synthetic fetch. Peak in-flight operations were one in the sequential baseline and two in the parallel run. The mock benchmark made zero retries. A separate concurrent test exercised the shared provider limit and confirmed permit cleanup after cancellation. Browser QA confirmed two provider starts and no queued third start during cancellation. Peak memory, live latency, real token usage, and actual or estimated cost remain unmeasured. Missing provider usage stays null.

`python -m evaluation.benchmark --scenarios` also measured 130.4 ms, 201.1 ms and 348.0 ms median for 3, 5 and 10 files at two slots. The mixed PDF and image workload recovered one transient failure and retained two successful reports when the third returned malformed JSON. Across five runs it took 86.6–126.3 ms and made four synthetic attempts per batch, including one retry with a 10 ms simulated backoff. Local coroutine cancellation took 0.20–0.62 ms and started two attempts, with no published result. On a small 24-page native PDF, median parsing and evidence-check overhead were 35.75 ms and 1.59 ms respectively. These timings describe synthetic work on the local machine.

The optional live command requires documented opt-in and workload limits. It was not run for Phase 4. [Evaluation setup](../backend/evaluation/README.md)
