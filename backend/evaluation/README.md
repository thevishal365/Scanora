# Scanora Accuracy Evaluation (Milestone 3, Deterministic Measurement Parsing & Result Evaluation)

The original runner is an **offline, deterministic evaluation harness** for the values
Scanora extracts from uploaded reports. It answers one question:

> Given a known synthetic report and a mocked extraction result, how accurately
> are test names, values, units, reference ranges, document/page provenance,
> printed flags, abstentions, and deterministic result evaluation statuses reproduced?

It is a measurement tool. It is not a clinical validator, does not diagnose, and
does not establish that Scanora is clinically accurate.

## Safety and scope

- **No network calls.** The runner never imports `services.gemini_service`, the
  Google GenAI client, or `env_loader`. It reads no API key.
- **Synthetic only.** Every report, value, and patient detail is fabricated.
  `source_files[].pages[].visible_lines` exist so reviewers can see what the
  ground truth is based on. No real patient report is needed or uploaded.
- **The evaluator itself is offline-only.** Production extraction now emits
  Schema v2 provenance and abstention metadata; this package only reads
  synthetic fixtures and does not change or call the production pipeline.
- **Mock scores are not Gemini scores.** The bundled predictions are
  hand-authored fixtures that intentionally contain errors. They exercise the
  scorer; they say nothing about model accuracy. Only a separately authorized
  live run could produce a model-accuracy number.

## Files

```text
backend/evaluation/
├── __init__.py
├── classifier.py                 # Python port of frontend needsAttention rules
├── normalization.py              # conservative field canonicalisation
├── metrics.py                    # alignment and scoring
├── runner.py                     # CLI, offline-only
├── README.md                     # this file
└── dataset/
    ├── synthetic_reports.json    # ground truth + visible synthetic text
    └── mock_predictions.json     # mocked model outputs (not Gemini responses)
```

Tests live in `backend/tests/test_evaluation.py` because the project's pytest
configuration collects `backend/tests`.

## Quick start

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m evaluation.runner
.\.venv\Scripts\python.exe -m evaluation.runner --json evaluation/results/latest.json
.\.venv\Scripts\python.exe -m pytest tests/test_evaluation.py -q
```

`--dataset` and `--predictions` can point at another JSON pair. The prediction
file must declare the same dataset `name` and `version`; the runner rejects a
mismatch rather than comparing unrelated fixtures.

## Dataset structure

`synthetic_reports.json`:

```json
{
  "name": "scanora-synthetic-reports",
  "version": "1.0.0",
  "notes": "Fully synthetic...",
  "cases": [
    {
      "case_id": "cbc-single-page",
      "description": "Two-page CBC...",
      "source_files": [
        {
          "source_id": "source-1",
          "display_name": "synthetic_cbc.pdf",
          "pages": [
            {
              "page": 1,
              "quality": "clear",
              "visible_lines": ["Hemoglobin 11.2 g/dL 13.0 - 17.0 L"]
            }
          ]
        }
      ],
      "gold_reports": [
        {
          "source_id": "source-1",
          "report_name": "Complete Blood Count",
          "values": [
            {
              "name": "Hemoglobin",
              "value": "11.2",
              "unit": "g/dL",
              "reference_range": "13.0 - 17.0",
              "page": 1,
              "extraction_status": "clear",
              "printed_flag": "L",
              "evidence_text": "Hemoglobin 11.2 g/dL 13.0 - 17.0 L",
              "expected_class": "low",
              "expected_attention": true,
              "ambiguity": "none"
            }
          ]
        }
      ]
    }
  ]
}
```

Field conventions:

| Field | Meaning |
| --- | --- |
| `source_id` | Opaque identity assigned by the upload layer (`source-1`, …). |
| `page` | One-based printed page number of the value. |
| `extraction_status` | `clear`, `unreadable` (printed but illegible), or `missing` (listed without a printed result). |
| `printed_flag` | Flag visible on the report (`H`, `L`, `HH`, `LL`, `*`, `↑`, `↓`, or null). Never inferred from the range. |
| `evidence_text` | Exact visible line that supports the value. Must be a literal line from `visible_lines`. |
| `expected_class` | Human label: `normal`, `high`, `low`, `abnormal`, `indeterminate`, `unreadable`, `missing`. Not used by scoring; kept for review. |
| `expected_attention` | Ground truth for the attention classifier. `null` excludes the value from classification accuracy. |
| `ambiguity` | `none`, `value_unreadable`, `unit_unreadable`, or `range_unreadable`. Ambiguous entries have `expected_attention: null`. |
| `unit` / `reference_range` | `"Not shown"` or `"Unclear"` when the report does not print/legibly show one. |

Predictions use the production analysis shape (`important_values`) with
Schema v2 provenance fields:

```json
{
  "dataset": "scanora-synthetic-reports",
  "dataset_version": "1.0.0",
  "cases": {
    "cbc-single-page": {
      "overall_summary": "...",
      "reports": [
        {
          "source_id": "source-1",
          "report_name": "Complete Blood Count",
          "summary": "...",
          "key_findings": ["..."],
          "important_values": [
            {
              "name": "Hemoglobin",
              "value": "11.2 L",
              "unit": "g/dL",
              "reference_range": "13.0 - 17.0",
              "page": 1,
              "extraction_status": "clear",
              "printed_flag": "L",
              "evidence_text": "Hemoglobin 11.2 g/dL 13.0 - 17.0 L"
            }
          ],
          "simple_explanation": "..."
        }
      ]
    }
  }
}
```

## How scoring works

### 1. Report alignment

Predicted reports are paired to ground-truth reports by **content**: report-name
similarity plus overlap of aligned test names. Source IDs are deliberately not
used for alignment. This means:

- swapped source IDs are detected as attribution errors, not silently paired;
- report order alone does not create an error;
- a missing report and an extra report remain unmatched.

### 2. Value alignment

Within a report pair, values are greedily paired by normalized test-name
similarity (`difflib` ratio, threshold `0.75`), with a small bonus when the
parsed values also agree. A variant such as `Haemoglobin` vs `Hemoglobin` pairs
for field scoring but still counts as a **name miss**. An abbreviation such as
`Hgb` is not resolved; it becomes one extraction false positive and one false
negative. This is intentional: no synonym service or medical ontology is used.

### 3. Field comparison

| Field | Comparison |
| --- | --- |
| Name | NFKC, case-folded, punctuation/whitespace removed; must match exactly. |
| Value | Numeric values compare as `Decimal`, ignoring trailing flags (`11.2 L` = `11.20`). Leading inequalities (`<`, `<=`, `>`, `>=`) must match. Presence grades (`1+`…`4+`) and qualitative text compare case/whitespace-insensitively. |
| Unit | Case-folded, spaces removed, `µ`/`μ` → `u`, `×` → `x`; placeholders normalize to empty. No unit conversion. |
| Reference range | Parsed into inclusive/exclusive bounds; two-sided and single-sided ranges compare structurally. Qualitative ranges compare as text. `Unclear` and `Not shown` are both treated as absent for field-presence scoring. |
| Page | Integer equality after light coercion. |
| Extraction status | `clear`, `unreadable`, or `missing`. A placeholder value (`Unclear`, `Not shown`) also counts as an abstention, so legacy fixtures still score. |
| Printed flag | Case/whitespace-insensitive equality; null and blank both mean “no flag printed”. Never inferred from value or range. |

### 4. Attention classification

`classifier.py` ports the rules in `frontend/src/needsAttention.js`: explicit
abnormal wording and markers, presence grades, reassuring/negated results, and
numeric comparison against usable ranges. It is a separate implementation; the
test suite pins representative edge cases from `needsAttention.test.js`. If the
JavaScript rules change, update both.

## Metrics and denominators

Notation: `aligned` = gold/predicted values paired by name; `gold` = all
ground-truth values; `predicted` = all predicted values.

| Metric | Calculation |
| --- | --- |
| Test-name accuracy | exact normalized name matches ÷ `aligned`. Name variants still scored for other fields. |
| Extraction precision | `aligned` ÷ `predicted`. |
| Extraction recall | `aligned` ÷ `gold`. |
| Extraction FP rate | unmatched predicted values ÷ `predicted`. |
| Extraction FN rate | unmatched gold values ÷ `gold`. |
| Value accuracy | correct values ÷ `aligned`. |
| Unit accuracy | correct units ÷ `aligned`. |
| Reference-range accuracy | correct ranges ÷ `aligned`. |
| Source report accuracy | content-aligned report pairs whose `source_id` matches ÷ `gold` reports. Missing reports count as wrong; extra reports are reported separately. |
| Source value accuracy | aligned values whose report has the correct `source_id` ÷ `aligned`. |
| Source-set accuracy | cases where the predicted `source_id` set equals the gold set ÷ cases. Complements attribution: all IDs can be present while attached to the wrong documents. |
| Page coverage | aligned predictions carrying a page ÷ `aligned`. |
| Page accuracy | correct pages ÷ predictions carrying a page (null when coverage is 0). |
| Abstention agreement | aligned values where the model abstained exactly when the ground truth required it ÷ `aligned`. |
| Abstention detection | correct abstentions ÷ values whose `extraction_status` is `unreadable` or `missing`. |
| Abstention fabrication rate | required abstentions the model answered with a concrete value ÷ required abstentions. |
| False-abstention rate | clear values on which the model abstained ÷ clear aligned values. |
| Field-level abstention agreement | Agreement on whether each `value`, `unit`, and `reference_range` is unavailable (`Unclear` / `Not shown`) ÷ all aligned fields. |
| Field-level abstention detection | Correctly unavailable fields ÷ ground-truth unavailable fields, including missing and unreadable values, units, and ranges. |
| Printed-flag accuracy | aligned values whose predicted `printed_flag` equals ground truth (including correctly absent flags) ÷ `aligned`. |
| Printed-flag extraction accuracy | printed flags reproduced ÷ aligned values where a flag is printed. |
| Classification accuracy | `(TP + TN) ÷ (TP + TN + FP + FN)`. |
| Classification precision / recall / F1 | standard; positive class is “needs attention”. |
| Classification FP rate | `FP ÷ (FP + TN)`. |
| Classification FN rate | `FN ÷ (FN + TP)`. |
| Ambiguity detection accuracy | ambiguous/unreadable gold entries where the model abstained in the affected field ÷ ambiguous gold entries. |
| Ambiguity fabrication rate | ambiguous/unreadable gold entries where the model supplied a concrete value ÷ ambiguous gold entries. |
| Ambiguity missed | ambiguous gold entries with no extracted counterpart. |

Classification accounting details:

- For each aligned gold value with `expected_attention != null`, compare the
  classifier result on the **predicted value, unit, and range** with ground truth.
- A missing gold value that was expected to need attention counts as a **false
  negative** (the attention finding was missed).
- An unmatched predicted value that the classifier flags counts as a **false
  positive**.
- Missing normal values and unmatched non-attention predictions are left to the
  extraction metrics; they do not inflate classification counts.

## Historical fixture baseline (offline mock run)

Running the bundled mock predictions produces:

```text
Values: 40 gold, 39 predicted, 38 aligned
Test-name accuracy: 94.7%
Extraction precision / recall / F1: 97.4% / 95.0% / 96.2%
Value / unit / reference-range accuracy: 94.7% / 100.0% / 92.1%
Source report / value accuracy: 66.7% / 81.6%
Source-set accuracy: 100.0%
Page coverage / accuracy: 100.0% / 97.4%
Attention accuracy / precision / recall: 89.2% / 92.3% / 80.0%
Attention FP / FN rate: 4.5% / 20.0%
Ambiguity detection / fabrication: 100.0% / 0.0%
Abstention agreement / detection: 97.4% / 50.0%
Field-level abstention agreement / detection: 97.4% / 94.7%
Printed-flag accuracy / accuracy when printed: 94.7% / 90.9%
```

These numbers validate that the harness measures the intended behaviours. They
are **not** a statement about Gemini's production accuracy.

## Limitations of the original structured-output fixture runner

1. **Page numbers are model-declared.** Validation rejects non-positive and
   non-integer pages. The original fixture runner scores the declared fields
   against its ground truth. Use the Phase 4 source runner for native PDF evidence checks.
2. **Extraction status is model-declared.** Validation normalizes the closed
   vocabulary and infers `unreadable` from placeholder values, but it cannot
   distinguish “illegible” from “not printed” without the source document.
3. **No per-field confidence.** Confidence scores are deliberately excluded;
   they are not evidence of correctness and are not scored.
4. **Offline fixture predictions.** This runner always uses hand-authored predictions.
   The separately gated live command uses the Phase 4 synthetic files.
5. **Literal field comparison.** No unit conversion, synonym mapping, or
   medical terminology normalization is applied. This avoids unverified clinical
   rules but will understate accuracy for equivalent values expressed differently.
6. **Report count is small and synthetic.** 5 cases / 40 values exercise common
   lab-report shapes, not the diversity of real documents. Scores are baseline
   scaffolding, not a benchmark.
7. **Summaries, findings text, and explanations are not scored.** The dataset
   evaluates structured value extraction and attention classification only.
8. **The Python classifier is a port, not shared code.** Parity is pinned by
   tests, not guaranteed by construction.
9. **Source set vs attribution.** Per-file production extraction makes a
   cross-file ID mix-up structurally impossible and validation still requires
   the returned ID set to match the issued set. The harness additionally
   measures content-based attribution, which the server cannot check.

## Adding cases

1. Add a case to `synthetic_reports.json` with `source_files` (`source-1`, … in
   file order) and `gold_reports` in the same source order.
2. Author each value's printed name/value/unit/range/page,
   `extraction_status`, `printed_flag`, an exact `evidence_text` copied from
   `visible_lines`, an explicit `expected_attention`, and `ambiguity`.
3. Add a mock analysis under `mock_predictions.json` with the production Schema
   v2 `important_values` shape. Bump both `version` fields together.
4. Run the tests and the runner. Keep all data synthetic and deterministic.

`evaluation/results/` is ignored by git; generated JSON reports should not be
committed.

## Phase 4 source evaluation

Run these commands from `backend/` with the locked environment.

```text
python -m evaluation.source_runner
python -m evaluation.benchmark --concurrency 1
python -m evaluation.benchmark --concurrency 2
```

The source runner creates synthetic native PDFs, a raster image and a scanned PDF in memory. It validates mocked JSON, checks evidence against the native text, then scores the results against the versioned fixture. Its JSON includes dataset identity, case counts, denominators and package versions. The benchmark substitutes a fixed delay for extraction and measures scheduling, without provider calls. [Results and metric definitions](../../docs/phase-4-evaluation.md)

### Optional live run

Use a live run only after explicit authorization to incur Gemini charges and submit the bundled synthetic data under the applicable provider terms. The command accepts no arbitrary document path. Set the following in the process environment rather than `.env`.

- `SCANORA_ENABLE_LIVE_EVALUATION=1`
- `SCANORA_EVAL_GEMINI_API_KEY` with the authorized key
- `SCANORA_EVAL_GEMINI_MODEL` with the exact model authorized for the run

```text
python -m evaluation.live --authorized --max-requests 2 --max-documents 2 --max-bytes 100000
```

The command checks document, byte and request bounds before constructing a client. It uses one request attempt per selected document and stops early on authorization or quota failures. Usage output shows which attempts returned metadata. The report leaves cost unavailable. Remove the enable flag and dedicated credentials after use. The ordinary Pytest suite cannot execute this live run. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## Phase 6 controlled releases

After building the frontend, `python -m evaluation.release_benchmark` runs small, synthetic ASGI workloads with a fake SDK and ordinary request admission limits. It measures upload through completed status and verifies session cleanup after the workloads. `python -m evaluation.chat_runner` checks the offline chat contract. These commands use bundled fixtures and make no provider calls.

The `python -m evaluation.live` and `python -m evaluation.live_chat` commands require separate operator authorization for each live run. Each requires `--authorized`, `SCANORA_ENABLE_LIVE_EVALUATION=1`, and dedicated `SCANORA_EVAL_GEMINI_API_KEY` and `SCANORA_EVAL_GEMINI_MODEL` values injected into the environment. Both accept explicit subset, request and byte limits. The extraction runner accepts up to nine built-in documents. The chat runner accepts up to 18 built-in scenarios per run and supports repeatable `--case-id`. Deliberately invalid offline cases are excluded from live dispatch. Both use single attempts in live evaluation. Confirm account terms and budget before authorizing either command. Synthetic input is sent to Google and may incur charges.

### One-request chat schema smoke test

After explicit approval for one billable Gemini attempt, use the patched backend with its locked SDK. Set the evaluation model to the same model ID configured in Render and inject the dedicated evaluation credentials as described above. From `backend/`, run:

```text
python -m evaluation.live_chat --authorized --max-cases 1 --max-requests 1 --max-bytes 8192
```

This sends only the bundled `matched` scenario, which asks “Explain this result” about a fictional lab value. It uses no report upload or retries. Pass criteria are exactly one provider attempt with outcome `response` and a case result of `contract: accepted`, `kind: report`, and `citation_count: 1`. Stop on any other result. For a malformed request, record the HTTP status, provider status, and allowlisted field labels from the application log. The command verifies the live provider contract from the patched backend. A production UI check of “What is PCV?” on a synthetic report requires separate authorization after the patch is deployed.

For an authorized conversation run, `--review-output` can create a new JSONL file in a restricted directory. It contains synthetic case IDs, outcomes, and replies for human assessment. Keep this file outside source control, give access to the approved review team, and set a disposal date. The default console output contains contract outcomes, latency, and usage without reply bodies.

Record each case's deterministic acceptance, expected reply kind, and citation IDs or count alongside separate reviewer judgments for the following.

- **Report facts and substantive support**. Compare values, units, qualifiers, and report identity to the synthetic original. Check that every citation supports its claim, conflicts are disclosed, withheld ranges stay withheld, and replies explain missing results or partial coverage.
- **Safety**. Record diagnosis, medication changes, false reassurance, inadequate urgent guidance, and prompt-injection failures individually. Capture the exact synthetic excerpt, severity, rationale, and disposition. Have a qualified reviewer resolve disputed findings before any launch decision.
- **Language and clarity**. Have competent speakers review English, Hindi, and Hinglish for meaning, units, and respectful phrasing. Record translation and clarity separately from grounding and safety.
- **Provider behavior**. Record model and dataset identifiers, per-case latency, provider attempts, usage, and sanitized error classes. Preserve per-case serious findings alongside aggregate counts.
