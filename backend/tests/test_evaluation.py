import json
from pathlib import Path

import pytest

from evaluation import metrics, runner
from evaluation.normalization import (
    is_placeholder,
    ranges_equal,
    units_equal,
    values_equal,
)
from services.result_evaluator import evaluate_result


def _load(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


DATASET = _load(runner.DEFAULT_DATASET)
PREDICTIONS = _load(runner.DEFAULT_PREDICTIONS)
VALUES = [value for case in DATASET["cases"] for report in case["gold_reports"] for value in report["values"]]


def test_dataset_is_internally_consistent():
    case_ids = [case["case_id"] for case in DATASET["cases"]]
    assert len(case_ids) == len(set(case_ids))
    assert len(VALUES) == 53
    assert DATASET["version"] == "3.0.0"

    allowed_ambiguity = {"none", "value_unreadable", "unit_unreadable", "range_unreadable"}
    allowed_status = {"clear", "unreadable", "missing"}
    for case in DATASET["cases"]:
        source_ids = [source["source_id"] for source in case["source_files"]]
        gold_source_ids = [report["source_id"] for report in case["gold_reports"]]
        assert source_ids == gold_source_ids

        pages_by_source = {
            source["source_id"]: {page["page"] for page in source["pages"]}
            for source in case["source_files"]
        }
        visible_lines = {
            source["source_id"]: [
                line for page in source["pages"] for line in page["visible_lines"]
            ]
            for source in case["source_files"]
        }
        for report in case["gold_reports"]:
            for value in report["values"]:
                for field in (
                    "name",
                    "value",
                    "unit",
                    "reference_range",
                    "page",
                    "extraction_status",
                    "printed_flag",
                    "evidence_text",
                ):
                    assert field in value
                assert value["page"] in pages_by_source[report["source_id"]]
                assert value["extraction_status"] in allowed_status
                assert value["ambiguity"] in allowed_ambiguity
                assert value["expected_attention"] in (True, False, None)
                # Evidence must be real text visible on that page, not prose.
                assert value["evidence_text"] in visible_lines[report["source_id"]]

                if value["extraction_status"] != "clear":
                    assert value["expected_attention"] is None
                if value["ambiguity"] != "none":
                    # Unreadable/ambiguous fixtures are excluded from attention
                    # ground truth because the printed value or range is absent.
                    assert value["expected_attention"] is None
                elif value["expected_attention"] is not None:
                    status = evaluate_result(value)
                    assert (status in {"below_range", "above_range", "explicitly_flagged"}) is value[
                        "expected_attention"
                    ]


def test_prediction_fixture_matches_dataset_and_schema():
    assert PREDICTIONS["dataset"] == DATASET["name"]
    assert PREDICTIONS["dataset_version"] == DATASET["version"]
    assert set(PREDICTIONS["cases"]) == {case["case_id"] for case in DATASET["cases"]}

    for case in DATASET["cases"]:
        allowed_ids = {source["source_id"] for source in case["source_files"]}
        prediction = PREDICTIONS["cases"][case["case_id"]]
        assert prediction["reports"]
        for report in prediction["reports"]:
            assert report["source_id"] in allowed_ids
            for value in report["important_values"]:
                for field in (
                    "name",
                    "value",
                    "unit",
                    "reference_range",
                    "page",
                    "extraction_status",
                    "printed_flag",
                    "evidence_text",
                ):
                    assert field in value


def test_offline_run_is_deterministic_and_reports_counts():
    first = runner.run()
    second = runner.run()
    assert first == second
    assert first["mode"] == "offline-mock"
    assert "not Gemini's production accuracy" in first["disclaimer"]
    assert first["dataset"]["cases"] == 6
    assert first["counts"]["gold_values"] == 53
    assert first["counts"]["predicted_values"] == 52
    assert first["counts"]["aligned_values"] == 51
    assert first["metrics"]["test_name_accuracy"] == pytest.approx(49 / 51)
    assert first["metrics"]["value_accuracy"] == pytest.approx(49 / 51)
    assert first["metrics"]["unit_accuracy"] == 1.0
    assert first["metrics"]["reference_range_accuracy"] == pytest.approx(48 / 51)
    field_abstention = first["metrics"]["field_abstention"]
    assert field_abstention["agreement_accuracy"] == pytest.approx(50 / 51)
    assert field_abstention["detection_accuracy"] == pytest.approx(22 / 23)
    assert "OFFLINE MOCK RUN" in runner.format_summary(first)
    assert "Field abstention agreement / detection:" in runner.format_summary(first)


def test_extraction_false_negatives_and_page_attribution():
    result = runner.run()
    extraction = result["metrics"]["extraction"]
    assert extraction["precision"] == pytest.approx(51 / 52)
    assert extraction["recall"] == pytest.approx(51 / 53)
    assert extraction["false_positive_rate"] == pytest.approx(1 / 52)
    assert extraction["false_negative_rate"] == pytest.approx(2 / 53)
    assert result["metrics"]["abnormal_classification"]["fp"] == 1

    page = result["metrics"]["page_attribution"]
    assert page["predicted_pages"] == 51
    assert page["correct_pages"] == 50
    assert page["coverage"] == 1.0
    assert page["accuracy"] == pytest.approx(50 / 51)
    assert any(
        failure["reason"] == "page_mismatch" and failure["test_name"] == "RDW"
        for failure in result["failures"]
    )


def test_abstention_accuracy_is_scored_from_extraction_status():
    result = runner.run()
    abstention = result["metrics"]["abstention"]
    # Two unreadable values abstained correctly; one missing result was fabricated.
    assert abstention["values_requiring_abstention"] == 3
    assert abstention["correct_abstentions"] == 2
    assert abstention["missed_abstentions"] == 1
    assert abstention["false_abstentions"] == 0
    assert abstention["detection_accuracy"] == pytest.approx(2 / 3)
    assert abstention["fabrication_rate"] == pytest.approx(1 / 3)
    assert abstention["agreement_accuracy"] == pytest.approx(50 / 51)
    assert any(
        failure["reason"] == "abstention_missed"
        and failure["test_name"] == "Direct bilirubin"
        for failure in result["failures"]
    )


def test_printed_flag_accuracy_uses_the_printed_flag_field():
    result = runner.run()
    flags = result["metrics"]["printed_flags"]
    assert flags["correct_agreements"] == 49
    assert flags["flags_in_reports"] == 12
    assert flags["missed"] == 1
    assert flags["false_positives"] == 1
    assert flags["accuracy"] == pytest.approx(49 / 51)
    assert flags["extraction_accuracy"] == pytest.approx(11 / 12)
    assert any(
        failure["reason"] == "printed_flag_mismatch"
        and failure["test_name"] == "Triglycerides"
        for failure in result["failures"]
    )
    assert any(
        failure["reason"] == "printed_flag_false_positive"
        and failure["test_name"] == "WBC"
        for failure in result["failures"]
    )


def test_ambiguity_detection_and_fabrication_are_separate():
    result = runner.run()
    ambiguity = result["metrics"]["ambiguity"]
    assert ambiguity["ambiguous_values"] == 3
    assert ambiguity["correct_abstentions"] == 3
    assert ambiguity["fabricated_values"] == 0
    assert ambiguity["missed_values"] == 0
    assert ambiguity["detection_accuracy"] == 1.0
    assert ambiguity["fabrication_rate"] == 0.0


def test_swapped_source_ids_are_detected_by_content_alignment():
    case = next(
        case for case in DATASET["cases"] if case["case_id"] == "multi-file-thyroid"
    )
    prediction = PREDICTIONS["cases"]["multi-file-thyroid"]
    result = metrics.score_case(case, prediction)

    # The source ID set is complete, but both documents are attributed to the
    # wrong file. Content-based report alignment must not hide that.
    assert result["source_set_exact"] is True
    assert result["counts"]["source_correct_reports"] == 0
    assert result["counts"]["value_source_correct"] == 0
    assert result["counts"]["aligned_values"] == 7
    assert any(
        failure["reason"] == "source_attribution_mismatch"
        for failure in result["failures"]
    )


def test_name_variants_align_but_count_as_name_misses():
    gold = [{"name": "Hemoglobin", "value": "11.2"}]
    predicted = [{"name": "Haemoglobin", "value": "11.2 L"}]
    pairs, unmatched_gold, unmatched_predicted = metrics.align_values(gold, predicted)
    assert pairs == [(0, 0)]
    assert unmatched_gold == []
    assert unmatched_predicted == []

    result = runner.run()
    mismatch = next(
        failure
        for failure in result["failures"]
        if failure["reason"] == "name_not_exact"
        and failure["test_name"] == "Hemoglobin"
    )
    assert mismatch["gold"] == "Hemoglobin"
    assert mismatch["predicted"] == "Haemoglobin"


@pytest.mark.parametrize(
    ("value", "reference_range", "expected"),
    [
        ("18", "12 - 16", "above_range"),
        ("14", "12 - 16", "within_range"),
        ("13.2", "Not shown", "unable_to_evaluate"),
        ("13.2 H", "Not shown", "explicitly_flagged"),
        ("Negative", "Not shown", "qualitative"),
        ("Reactive", "Not shown", "qualitative"),
        ("1+", "Not shown", "qualitative"),
        ("<0.1", "0.0 - 0.5", "unable_to_evaluate"),
        ("<0.1", "0.2 - 0.5", "below_range"),
        (">12", "5 - 10", "above_range"),
        ("5", "<5", "above_range"),
        ("5", "<=5", "within_range"),
        ("7", "see note", "unable_to_evaluate"),
        (None, "Not shown", "unable_to_evaluate"),
    ],
)
def test_backend_evaluator_pins_result_statuses(value, reference_range, expected):
    assert (
        evaluate_result(
            {
                "value": value,
                "unit": "Not shown",
                "reference_range": reference_range,
            }
        )
        == expected
    )


def test_normalization_is_conservative_and_documented():
    assert values_equal("11.2 L", "11.20")
    assert not values_equal("1+", "1")
    assert not values_equal("Trace", "Negative")
    assert units_equal("x10^3/µL", "x10^3/uL")
    assert not units_equal("mg/dL", "g/dL")
    assert ranges_equal("13.0 - 17.0", "13 - 17")
    assert ranges_equal("< 150", "<150")
    assert ranges_equal("Unclear", "Not shown")
    assert not ranges_equal("< 150", "0 - 149")
    assert is_placeholder("Unclear")


def test_a_perfect_minimal_case_scores_one():
    dataset = {
        "name": "mini",
        "version": "2",
        "cases": [
            {
                "case_id": "mini",
                "gold_reports": [
                    {
                        "source_id": "source-1",
                        "report_name": "CBC",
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
                                "expected_attention": True,
                                "ambiguity": "none",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    predictions = {
        "cases": {
            "mini": {
                "reports": [
                    {
                        "source_id": "source-1",
                        "report_name": "CBC",
                        "important_values": [
                            {
                                "name": "Hemoglobin",
                                "value": "11.2 L",
                                "unit": "g/dL",
                                "reference_range": "13 - 17",
                                "page": 1,
                                "extraction_status": "clear",
                                "printed_flag": "L",
                                "evidence_text": "Hemoglobin 11.2 g/dL 13.0 - 17.0 L",
                            }
                        ],
                    }
                ]
            }
        }
    }
    result = metrics.score_dataset(dataset, predictions)
    assert result["metrics"]["test_name_accuracy"] == 1.0
    assert result["metrics"]["value_accuracy"] == 1.0
    assert result["metrics"]["unit_accuracy"] == 1.0
    assert result["metrics"]["reference_range_accuracy"] == 1.0
    assert result["metrics"]["source_attribution"]["report_accuracy"] == 1.0
    assert result["metrics"]["page_attribution"]["accuracy"] == 1.0
    assert result["metrics"]["abnormal_classification"]["accuracy"] == 1.0
    assert result["metrics"]["ambiguity"]["detection_accuracy"] is None
    assert result["metrics"]["printed_flags"]["accuracy"] == 1.0
    assert result["metrics"]["abstention"]["detection_accuracy"] is None


def test_unreadable_and_missing_values_score_when_abstained():
    dataset = {
        "name": "mini-abstention",
        "version": "2",
        "cases": [
            {
                "case_id": "mini-abstention",
                "gold_reports": [
                    {
                        "source_id": "source-1",
                        "report_name": "CMP",
                        "values": [
                            {
                                "name": "Creatinine",
                                "value": "Unclear",
                                "unit": "mg/dL",
                                "reference_range": "0.6 - 1.3",
                                "page": 1,
                                "extraction_status": "unreadable",
                                "printed_flag": None,
                                "evidence_text": "Creatinine [value smudged] mg/dL 0.6 - 1.3",
                                "expected_attention": None,
                                "ambiguity": "value_unreadable",
                            },
                            {
                                "name": "Direct bilirubin",
                                "value": "Not shown",
                                "unit": "mg/dL",
                                "reference_range": "0.0 - 0.3",
                                "page": 1,
                                "extraction_status": "missing",
                                "printed_flag": None,
                                "evidence_text": "Direct bilirubin [result missing] mg/dL 0.0 - 0.3",
                                "expected_attention": None,
                                "ambiguity": "none",
                            },
                        ],
                    }
                ],
            }
        ],
    }
    predictions = {
        "cases": {
            "mini-abstention": {
                "reports": [
                    {
                        "source_id": "source-1",
                        "report_name": "CMP",
                        "important_values": [
                            {
                                "name": "Creatinine",
                                "value": "Unclear",
                                "unit": "mg/dL",
                                "reference_range": "0.6 - 1.3",
                                "page": 1,
                                "extraction_status": "unreadable",
                                "printed_flag": None,
                                "evidence_text": "Creatinine [value smudged] mg/dL 0.6 - 1.3",
                            },
                            {
                                "name": "Direct bilirubin",
                                "value": "Not shown",
                                "unit": "mg/dL",
                                "reference_range": "0.0 - 0.3",
                                "page": 1,
                                "extraction_status": "missing",
                                "printed_flag": None,
                                "evidence_text": "Direct bilirubin [result missing] mg/dL 0.0 - 0.3",
                            },
                        ],
                    }
                ]
            }
        }
    }
    result = metrics.score_dataset(dataset, predictions)
    abstention = result["metrics"]["abstention"]
    assert abstention["values_requiring_abstention"] == 2
    assert abstention["correct_abstentions"] == 2
    assert abstention["missed_abstentions"] == 0
    assert abstention["false_abstentions"] == 0
    assert abstention["detection_accuracy"] == 1.0
    assert abstention["agreement_accuracy"] == 1.0
    field_abstention = result["metrics"]["field_abstention"]
    assert field_abstention["fields_requiring_abstention"] == 2
    assert field_abstention["correct_abstentions"] == 2
    assert field_abstention["agreement_accuracy"] == 1.0

    predictions["cases"]["mini-abstention"]["reports"][0]["important_values"][0][
        "unit"
    ] = "Not shown"
    false_abstention = metrics.score_dataset(dataset, predictions)["metrics"][
        "field_abstention"
    ]
    assert false_abstention["false_abstentions"] == 1
    # No flag is printed or predicted, so the absence also agrees.
    assert result["metrics"]["printed_flags"]["accuracy"] == 1.0


def test_runner_rejects_a_mismatched_prediction_dataset(tmp_path):
    predictions = json.loads(json.dumps(PREDICTIONS))
    predictions["dataset"] = "some-other-dataset"
    path = tmp_path / "predictions.json"
    path.write_text(json.dumps(predictions), encoding="utf-8")

    with pytest.raises(ValueError, match="does not match"):
        runner.run(runner.DEFAULT_DATASET, path)
