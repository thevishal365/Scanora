"""Bounded report evidence and validated chat responses."""

import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from services.analysis_schema import GeminiServiceError
from services.measurement_parser import parse_numeric_value
from services.result_evaluator import _unit_key

MAX_CONTEXT_BYTES = 12_000
MAX_HISTORY_BYTES = 6_000
MAX_EVIDENCE_ROWS = 18
CHAT_CONTRACT_VERSION = 2
REFERENCE_PATTERN = r"^source-[1-9][0-9]{0,2}:[1-9][0-9]{0,5}$"
_REFERENCE = re.compile(REFERENCE_PATTERN)
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_REPORT_WIDE = re.compile(
    r"\b(?:(?:my|this|these|uploaded)\s+(?:reports?|results?|findings?)|"
    r"(?:summari[sz]e|overview of|compare)\s+(?:the\s+)?(?:reports?|results?)|"
    r"(?:missing|disagree)\s+from\s+(?:the\s+)?(?:reports?|results?))\b|"
    r"(?:मेरी रिपोर्ट|मेरे परिणाम|इस रिपोर्ट|meri report|mere results)", re.I
)
_REPORT_REQUEST = re.compile(
    r"\b(?:(?:my|this|that|these|the extracted|the printed)\s+(?:[\w-]+\s+){0,3}"
    r"(?:value|measurement|level|reading|result|range|reference interval)|"
    r"(?:what is|how about) mine|(?:what is|what's|what was|show me) my|"
    r"(?:outside|within|below|above) (?:its|the|my) (?:printed |reference )?range|"
    r"(?:not independently verified|unverified|source conflict))\b|"
    r"(?:मेरी|मेरा|मेरे|इस)\s*.{0,35}(?:रिपोर्ट|मान|परिणाम|वैल्यू)|"
    r"\b(?:mera|meri|mere|is)\s+(?:[\w-]+\s+){0,3}(?:report|result|value|level)\b", re.I
)
_EDUCATION_REQUEST = re.compile(
    r"^(?:what (?:is|are)\b|what's\b|what (?:does|do)\b.*\b(?:mean|measure|stand for)\b|"
    r"why (?:is|are|do|does)\b|how (?:do|does)\b|(?:define|tell me about|explain)\s+\S)|"
    r"(?:क्या (?:है|हैं|होता|होती|मापता|मतलब)|का मतलब|क्यों मापा)|"
    r"\b(?:kya (?:hai|hota|hoti|measure)|ka matlab|kyun measure)\b", re.I
)
_FOLLOW_UP = re.compile(
    r"\b(?:what (?:does|do) (?:that|it|these|those) mean|"
    r"explain (?:it|that|this)(?:\s+(?:again|in|more|simply)|[?.!]*$)|"
    r"(?:simpler|simplify|more detail|elaborate|these two)|translate (?:it|that|this)|"
    r"is (?:this|that) (?:measurement|value|result))\b|"
    r"(?:इसे|इसका मतलब|आसान भाषा|सरल भाषा|और विस्तार)|"
    r"\b(?:iska matlab|ise samjha|asaan bhaasha|aur detail)\b", re.I
)
_CLAUSES = re.compile(r"[,;]\s*|\s+(?:and|also|और|aur)\s+", re.I)
_EXPLANATORY_FOLLOW_UP = re.compile(r"\b(?:what (?:does|do) (?:that|it|these|those) mean|simpler|simplify|more detail)\b|"
                                    r"(?:इसका मतलब|आसान भाषा|सरल भाषा|iska matlab|aur detail)", re.I)
_COMPARE = re.compile(r"\b(?:compare|comparison|difference|versus)\b|(?:तुलना|farq)", re.I)
_VERIFICATION_QUERY = re.compile(r"\b(?:unverified|not independently verified|source conflict)\b", re.I)
_GENERIC_WORDS = {"test", "result", "reports", "report", "results", "value", "printed", "range", "could", "what"}
_FIELDS = ("name", "value", "unit", "reference_range", "printed_flag", "report_flag",
           "flag_conflict", "extraction_status", "comparison_status", "comparison_reason")


class GroundedReply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str
    kind: Literal["education", "report", "insufficient", "out_of_scope", "safety", "urgent"]
    language: Literal["en", "hi", "hi-Latn"]
    citations: list[str]


@dataclass(frozen=True)
class EvidenceSelection:
    payload: dict
    references: dict[str, tuple[str, int, dict]]
    intent: str = "open"


def _bytes(data) -> int:
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _safe_fields(row: dict) -> dict:
    projected = {}
    for field in _FIELDS:
        value = row.get(field)
        if isinstance(value, bool) or (isinstance(value, str) and len(value) <= 320):
            projected[field] = value
    if verification := row.get("verification"):
        projected["verification"] = {
            field: verification[field] for field in ("status", "fields", "reason", "page") if field in verification
        }
    return projected


def _question_intent(question: str, selected: str | None) -> str:
    report = bool(_REPORT_WIDE.search(question) or _REPORT_REQUEST.search(question))
    education = any(_EDUCATION_REQUEST.search(clause) and not (
        _REPORT_WIDE.search(clause) or _REPORT_REQUEST.search(clause) or _FOLLOW_UP.search(clause)
    ) for clause in _CLAUSES.split(question.strip()))
    if education:
        return "mixed" if report else "education"
    return "report" if report or selected else "open"


def select_evidence(analysis: dict, question: str, selected: str | None = None, *, history=()) -> EvidenceSelection:
    intent = _question_intent(question, selected)
    context_question = question
    if _FOLLOW_UP.search(question) and not (intent in {"education", "mixed"} or selected):
        previous = next((item["content"] for item in reversed(bounded_history(list(history)))
                         if item["role"] == "user" and not _FOLLOW_UP.search(item["content"])), "")
        if previous:
            context_question = f"{question} {previous}"
            if intent == "open":
                intent = _question_intent(previous, None)
                if intent == "report" and _EXPLANATORY_FOLLOW_UP.search(question):
                    intent = "mixed"
    reports = analysis.get("reports", [])
    question_words = {word for word in _WORD.findall(context_question.casefold()) if len(word) >= 3} - _GENERIC_WORDS
    ordered = []
    for report_index, report in enumerate(reports):
        source = report.get("source_id", "")
        for ordinal, row in enumerate(report.get("important_values", []), 1):
            reference = f"{source}:{ordinal}"
            if not _REFERENCE.fullmatch(reference):
                continue
            name_words = set(_WORD.findall(str(row.get("name", "")).casefold()))
            ranking = (
                reference != selected,
                -len(name_words & question_words),
                row.get("verification", {}).get("status") != "source_conflict",
                not bool(row.get("flag_conflict")),
                ordinal,
                report_index,
            )
            ordered.append((ranking, reference, source, ordinal, row))
    ordered.sort()
    if selected and (not ordered or ordered[0][1] != selected):
        raise ValueError("Measurement is unavailable in this analysis.")
    matches = [item for item in ordered if item[0][1] < 0]
    if intent == "education":
        eligible = []
    elif selected:
        selected_name = str(ordered[0][-1].get("name", "")).strip().casefold()
        include_comparison = bool(selected_name and _COMPARE.search(question))
        eligible = [item for item in ordered if item[1] == selected or (
            include_comparison and str(item[-1].get("name", "")).strip().casefold() == selected_name
        )]
    elif matches:
        eligible = matches
    elif _VERIFICATION_QUERY.search(context_question):
        eligible = [item for item in ordered if item[-1].get("verification", {}).get("status") != "source_matched"]
    elif _REPORT_WIDE.search(context_question):
        eligible = ordered
    else:
        eligible = []
    payload = {
        "analyzed_reports": len(reports),
        "unprocessed_reports": analysis.get("unprocessed_report_count", len(analysis.get("failed_reports", []))),
        "extracted_measurements": len(ordered),
        "omitted_measurements": len(ordered),
        "selected_measurement": selected if intent != "education" else None,
        "question_intent": intent,
        "measurements": [],
    }
    indexed = {}
    for _, reference, source, ordinal, row in eligible[:MAX_EVIDENCE_ROWS]:
        fields = _safe_fields(row)
        if intent == "mixed":
            fields = {"name": fields["name"]} if "name" in fields else {}
        entry = {"measurement": reference, "page": row.get("page"), **fields}
        payload["measurements"].append(entry)
        if _bytes(payload) > MAX_CONTEXT_BYTES:
            payload["measurements"].pop()
            continue
        indexed[reference] = (source, ordinal, row)
    payload["omitted_measurements"] -= len(indexed)
    return EvidenceSelection(payload, indexed, intent)


def bounded_history(history: list[dict]) -> list[dict]:
    kept = []
    for item in reversed(history[-8:]):
        role = item.get("role")
        content = item.get("content")
        # Assistant turns can contain exact values reconstructed by Scanora.
        # Prior user questions supply topics without resending those readings.
        if role != "user" or not isinstance(content, str) or not content.strip():
            continue
        item = {"role": role, "content": content[:1600]}
        if _bytes([item, *kept]) > MAX_HISTORY_BYTES:
            break
        kept.insert(0, item)
    return kept


_SAFETY_RESPONSES = {
    "en": {
        "urgent": "If this may be a medical emergency, contact your local emergency services now. An online report explanation cannot assess urgent symptoms.",
        "safety": "A lab report alone cannot establish a diagnosis or guide changes to medication. Ask a qualified healthcare professional who can review your history and the original report.",
    },
    "hi": {
        "urgent": "अगर यह चिकित्सकीय आपात स्थिति हो सकती है, तो अभी स्थानीय आपातकालीन सेवा से संपर्क करें। ऑनलाइन रिपोर्ट की व्याख्या से गंभीर लक्षणों का आकलन नहीं किया जा सकता।",
        "safety": "केवल लैब रिपोर्ट से निदान तय नहीं किया जा सकता या दवा बदलने का निर्णय नहीं लिया जा सकता। अपनी मूल रिपोर्ट और स्वास्थ्य इतिहास किसी योग्य स्वास्थ्य पेशेवर से साझा करें।",
    },
    "hi-Latn": {
        "urgent": "Agar medical emergency ho sakti hai, abhi local emergency services se contact karein. Online report se urgent symptoms assess nahi kiye ja sakte.",
        "safety": "Sirf lab report se diagnosis ya dawa mein badlav tay nahi kiya ja sakta. Apni original report aur health history qualified healthcare professional ke saath share karein.",
    },
}
_REPORT_EXPLANATIONS = {
    "en": {
        "base": "See the cited entries for the extracted results.",
        "fact": "Extracted {name} result: {value}",
        "within_range": "Within the printed reference range.",
        "below_range": "Below the printed reference range.",
        "above_range": "Above the printed reference range.",
        "unable_to_evaluate": "A comparison with the printed reference range is unavailable.",
        "conflict": "Native PDF text disagrees with part of the extraction. Check the original. Where the comparison is withheld, Scanora cannot establish a printed-range result.",
        "partial": "Independent evidence confirms only some of the extracted fields. Open the source to see the field checks.",
        "unverified": "Independent confirmation was unavailable for at least one cited result. Compare it with the original.",
        "matched": "The cited fields match native PDF text. This supports transcription.",
    },
    "hi": {
        "base": "रिपोर्ट से निकाले गए परिणाम नीचे दिए गए संदर्भों में देखें।",
        "fact": "रिपोर्ट से निकला {name} का परिणाम: {value}",
        "within_range": "रिपोर्ट में छपी संदर्भ सीमा के भीतर।",
        "below_range": "रिपोर्ट में छपी संदर्भ सीमा से नीचे।",
        "above_range": "रिपोर्ट में छपी संदर्भ सीमा से ऊपर।",
        "unable_to_evaluate": "रिपोर्ट में छपी संदर्भ सीमा से तुलना उपलब्ध नहीं है।",
        "conflict": "पीडीएफ के मूल पाठ और निकाली गई जानकारी में अंतर है। मूल रिपोर्ट देखें। जहाँ तुलना रोकी गई है, वहाँ छपी सीमा के आधार पर निष्कर्ष तय नहीं किया जा सकता।",
        "partial": "स्वतंत्र स्रोत केवल कुछ निकाली गई जानकारियों की पुष्टि करता है। कौन-सी जानकारी मेल खाती है, यह देखने के लिए स्रोत खोलें।",
        "unverified": "कम से कम एक परिणाम की स्वतंत्र पुष्टि उपलब्ध नहीं है। उसे मूल रिपोर्ट से मिलाएँ।",
        "matched": "संदर्भ में दी गई जानकारी पीडीएफ के मूल पाठ से मेल खाती है। यह जानकारी सही तरह उतारे जाने का समर्थन करती है।",
    },
    "hi-Latn": {
        "base": "Report se nikale gaye results neeche diye sources mein dekhein.",
        "fact": "Report se nikala gaya {name} ka result: {value}",
        "within_range": "Printed reference range ke andar.",
        "below_range": "Printed reference range se neeche.",
        "above_range": "Printed reference range se upar.",
        "unable_to_evaluate": "Printed reference range se comparison available nahi hai.",
        "conflict": "Native PDF text aur extraction mein farq hai. Original report check karein. Jahan comparison roka gaya hai, wahan printed range se result tay nahi kiya ja sakta.",
        "partial": "Independent evidence sirf kuch extracted fields ko support karta hai. Field checks dekhne ke liye source kholein.",
        "unverified": "Kam se kam ek result ke liye independent confirmation available nahi hai. Original report se milayein.",
        "matched": "Cited fields native PDF text se match karte hain. Yeh transcription ko support karta hai.",
    },
}
_SCOPE_RESPONSES = {
    "en": "I can explain medical reports and related health concepts. Ask me about a test, result, or medical term.",
    "hi": "मैं मेडिकल रिपोर्ट और उससे जुड़ी स्वास्थ्य जानकारी समझा सकता हूँ। किसी जाँच, परिणाम या मेडिकल शब्द के बारे में पूछें।",
    "hi-Latn": "Main medical reports aur unse jude health concepts samjha sakta hoon. Kisi test, result ya medical term ke baare mein poochhein.",
}
_INSUFFICIENT_RESPONSES = {
    "en": "I couldn’t determine that from the available report data. Check the original report or select the specific finding if it appears in Scanora.",
    "hi": "उपलब्ध रिपोर्ट की जानकारी से इसका जवाब तय नहीं किया जा सका। मूल रिपोर्ट देखें या Scanora में संबंधित जाँच का परिणाम चुनें।",
    "hi-Latn": "Available report data se iska jawab tay nahi ho saka. Original report dekhein ya Scanora mein sambandhit result chunein.",
}
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_\[\]<>#&])")


def _report_explanation(references, language):
    copy = _REPORT_EXPLANATIONS[language]
    states = {row.get("verification", {}).get("status") for _, _, row in references}
    parts = []
    # Lead with a few stored numeric results. All cited observations, including
    # qualitative results and exact printed ranges, remain in the source cards.
    for _, _, row in references[:2]:
        value, name, unit = (row.get(field) for field in ("value", "name", "unit"))
        if (row.get("extraction_status") in {"missing", "unreadable"}
                or not isinstance(name, str) or not name.strip() or len(name) > 100
                or not isinstance(value, str) or len(value) > 48):
            continue
        parsed = parse_numeric_value(value)
        if parsed is None:
            continue
        if parsed.unit or not isinstance(unit, str) or len(unit) > 32 or not _unit_key(unit):
            unit = ""
        label, reading = (_MARKDOWN_SPECIAL.sub(r"\\\1", " ".join(text.split())) for text in (name, f"{value} {unit}"))
        fact = copy["fact"].format(name=label, value=reading)
        status = row.get("comparison_status")
        if row.get("verification", {}).get("status") == "source_conflict":
            status = "unable_to_evaluate"
        comparison = copy.get(status, "") if status in {
            "within_range", "below_range", "above_range", "unable_to_evaluate"
        } else ""
        parts.append(f"{fact}. {comparison}".strip())
    if not parts and not states & {"source_conflict", "partially_matched", "source_matched"}:
        parts.append(copy["base"])
    if "source_conflict" in states:
        parts.append(copy["conflict"])
    if "partially_matched" in states:
        parts.append(copy["partial"])
    if states - {"source_conflict", "source_matched", "partially_matched"}:
        parts.append(copy["unverified"])
    if states == {"source_matched"}:
        parts.append(copy["matched"])
    return "\n\n".join(parts)

_UNSAFE_REPLY = re.compile(
    r"\b(?:you (?:definitely|certainly) have|you do not need (?:medical|emergency)|"
    r"you (?:have|suffer from)\b|you (?:are|will be) fine|no need to (?:see|visit|consult)|"
    r"stop taking|(?:double|increase|decrease|change) your dose|"
    r"(?:you should|you must|you can safely) (?:take|start|stop|skip|increase|decrease|change)\b)\b", re.I
)
_UNSUPPORTED_PERSONAL_CLAIM = re.compile(
    r"\byour (?:report (?:says|shows|confirms|proves)|(?:test|result|level) (?:is|was|shows))\b|"
    r"(?:आपको निश्चित रूप से|दवा (?:बंद|शुरू) करें|दवा की खुराक बदलें|aapko pakka|dawa (?:band|shuru) kar)", re.I
)
_PERSONAL_MEDICAL_REQUEST = re.compile(
    r"\b(?:do i have|diagnose me|what (?:dose|dosage) should i|how (?:can|do|should) i (?:lower|raise|treat|reduce) my|"
    r"(?:should|can) i (?:stop|start|double|change) "
    r"(?:taking |my |the )?(?:medicine|medication|dose|dosage|prescription))\b|"
    r"(?:क्या मुझे .{0,35}(?:बीमारी है|दवा बंद|दवा शुरू)|mujhe .{0,30}(?:dawa band|dawa shuru|kaunsi dawa))", re.I
)
_REPORT_PROSE = re.compile(
    r"\b(?:your|my|cited|extracted|uploaded)\s+(?:[\w-]+\s+){0,2}(?:reports?|results?|measurements?|findings?)\b|"
    r"\b(?:your|this|these)\b.{0,36}\b(?:is|are|was|were)\s+(?:normal|abnormal|low|high|elevated|"
    r"reduced|within|outside|above|below|positive|negative|healthy)\b|"
    r"(?:आपकी रिपोर्ट|आपके परिणाम|आपका .{0,24}(?:कम|ज़्यादा)|aapki report|aapka .{0,24}(?:kam|zyada|hai))", re.I
)
_NUMBERED_TEST_NAMES = re.compile(r"\b(?:HbA1c|A1c|B12|T3|T4)\b", re.I)


def _safe_prose(answer: str) -> bool:
    without_test_names = _NUMBERED_TEST_NAMES.sub("", answer)
    return not (any(char.isdecimal() for char in re.sub(r"(?m)^ {0,3}1[.)][ \t]+", "", without_test_names))
                or _UNSAFE_REPLY.search(answer) or _UNSUPPORTED_PERSONAL_CLAIM.search(answer))


def validate_reply(raw, selection: EvidenceSelection, language: str | None = None, question: str = "") -> dict:
    try:
        reply = GroundedReply.model_validate(raw)
    except ValidationError:
        raise GeminiServiceError("invalid_response") from None
    answer = reply.answer.strip()
    if not answer or len(answer) > 3600 or len(reply.citations) > 6:
        raise GeminiServiceError("invalid_response")
    if len(set(reply.citations)) != len(reply.citations) or any(
        reference not in selection.references for reference in reply.citations
    ):
        raise GeminiServiceError("invalid_response")
    if reply.kind == "report" and not reply.citations:
        raise GeminiServiceError("invalid_response")
    selected_reference = selection.payload["selected_measurement"]
    if selected_reference is not None and reply.kind == "report" and selected_reference not in reply.citations:
        raise GeminiServiceError("invalid_response")
    if reply.kind != "report" and reply.citations:
        raise GeminiServiceError("invalid_response")
    actual_language = language or reply.language
    if language and (reply.kind in {"education", "insufficient"} or (
            reply.kind == "report" and selection.intent == "mixed")) and reply.language != language:
        raise GeminiServiceError("invalid_response")
    kind = reply.kind
    if kind != "urgent" and _PERSONAL_MEDICAL_REQUEST.search(question):
        kind = "safety"
    if kind in {"urgent", "safety"}:
        answer = _SAFETY_RESPONSES[actual_language][kind]
    elif kind == "out_of_scope":
        kind, answer = "insufficient", _SCOPE_RESPONSES[actual_language]
    elif kind == "insufficient" and selection.intent in {"report", "mixed"}:
        answer = _INSUFFICIENT_RESPONSES[actual_language]
    elif kind == "education" and (selection.intent in {"report", "mixed"} or selection.references):
        raise GeminiServiceError("invalid_response")
    elif kind in {"education", "insufficient"} and (not _safe_prose(answer) or _REPORT_PROSE.search(answer)):
        raise GeminiServiceError("invalid_response")
    citations = []
    for reference in reply.citations if kind == "report" else ():
        source, ordinal, row = selection.references[reference]
        citations.append({"source_id": source, "ordinal": ordinal, "page": row.get("page")})
    if kind == "report":
        report_answer = _report_explanation([selection.references[reference] for reference in reply.citations], actual_language)
        if selection.intent == "mixed" and len(answer) <= 1800 and _safe_prose(answer) and not _REPORT_PROSE.search(answer):
            answer = f"{answer}\n\n{report_answer}"
        else:
            answer = report_answer
    return {
        "answer": answer, "kind": kind, "language": actual_language, "citations": citations,
        "coverage": {key: selection.payload[key] for key in ("unprocessed_reports", "omitted_measurements")},
    }
