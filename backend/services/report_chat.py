"""Bounded report evidence and validated chat responses."""

import json
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from services.analysis_schema import GeminiServiceError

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
_COMPARE = re.compile(r"\b(?:compare|comparison|difference|versus)\b|(?:तुलना|farq)", re.I)
_GENERIC_WORDS = {"test", "result", "reports", "report", "results", "value", "printed", "range", "could", "what"}
_FIELDS = ("name", "value", "unit", "reference_range", "printed_flag", "report_flag",
           "flag_conflict", "extraction_status", "comparison_status", "comparison_reason")


class GroundedReply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: str
    kind: Literal["education", "report", "insufficient", "safety", "urgent"]
    language: Literal["en", "hi", "hi-Latn"]
    citations: list[str]


@dataclass(frozen=True)
class EvidenceSelection:
    payload: dict
    references: dict[str, tuple[str, int, dict]]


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


def select_evidence(analysis: dict, question: str, selected: str | None = None) -> EvidenceSelection:
    reports = analysis.get("reports", [])
    question_words = {word for word in _WORD.findall(question.casefold()) if len(word) >= 3} - _GENERIC_WORDS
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
    if selected:
        selected_name = str(ordered[0][-1].get("name", "")).strip().casefold()
        include_comparison = bool(selected_name and _COMPARE.search(question))
        eligible = [item for item in ordered if item[1] == selected or (
            include_comparison and str(item[-1].get("name", "")).strip().casefold() == selected_name
        )]
    elif _REPORT_WIDE.search(question):
        eligible = ordered
    else:
        eligible = [item for item in ordered if item[0][1] < 0]
    payload = {
        "analyzed_reports": len(reports),
        "unprocessed_reports": analysis.get("unprocessed_report_count", len(analysis.get("failed_reports", []))),
        "extracted_measurements": len(ordered),
        "omitted_measurements": len(ordered),
        "selected_measurement": selected,
        "measurements": [],
    }
    indexed = {}
    for _, reference, source, ordinal, row in eligible[:MAX_EVIDENCE_ROWS]:
        entry = {"measurement": reference, "page": row.get("page"), **_safe_fields(row)}
        payload["measurements"].append(entry)
        if _bytes(payload) > MAX_CONTEXT_BYTES:
            payload["measurements"].pop()
            continue
        indexed[reference] = (source, ordinal, row)
    payload["omitted_measurements"] -= len(indexed)
    return EvidenceSelection(payload, indexed)


def bounded_history(history: list[dict]) -> list[dict]:
    kept = []
    for item in reversed(history[-8:]):
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str) or not content.strip():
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
        "base": "The cited report entries show the extracted results and their printed reference information.",
        "conflict": "Native PDF text disagrees with part of the extraction. Check the original. Where the comparison is withheld, Scanora cannot establish a printed-range result.",
        "partial": "Independent evidence confirms only some of the extracted fields. Open the source to see the field checks.",
        "unverified": "Independent confirmation was unavailable for at least one cited result. Compare it with the original.",
        "matched": "The cited fields match native PDF text. This supports transcription.",
    },
    "hi": {
        "base": "नीचे दिए गए रिपोर्ट संदर्भों में निकाले गए परिणाम और रिपोर्ट में छपी संदर्भ जानकारी है।",
        "conflict": "पीडीएफ के मूल पाठ और निकाली गई जानकारी में अंतर है। मूल रिपोर्ट देखें। जहाँ तुलना रोकी गई है, वहाँ छपी सीमा के आधार पर निष्कर्ष तय नहीं किया जा सकता।",
        "partial": "स्वतंत्र स्रोत केवल कुछ निकाली गई जानकारियों की पुष्टि करता है। कौन-सी जानकारी मेल खाती है, यह देखने के लिए स्रोत खोलें।",
        "unverified": "कम से कम एक परिणाम की स्वतंत्र पुष्टि उपलब्ध नहीं है। उसे मूल रिपोर्ट से मिलाएँ।",
        "matched": "संदर्भ में दी गई जानकारी पीडीएफ के मूल पाठ से मेल खाती है। यह जानकारी सही तरह उतारे जाने का समर्थन करती है।",
    },
    "hi-Latn": {
        "base": "Neeche diye gaye report references mein extracted results aur printed reference information hai.",
        "conflict": "Native PDF text aur extraction mein farq hai. Original report check karein. Jahan comparison roka gaya hai, wahan printed range se result tay nahi kiya ja sakta.",
        "partial": "Independent evidence sirf kuch extracted fields ko support karta hai. Field checks dekhne ke liye source kholein.",
        "unverified": "Kam se kam ek result ke liye independent confirmation available nahi hai. Original report se milayein.",
        "matched": "Cited fields native PDF text se match karte hain. Yeh transcription ko support karta hai.",
    },
}
_LAB_EDUCATION = {
    "hemoglobin": {
        "en": "Hemoglobin is a protein in red blood cells that carries oxygen.",
        "hi": "हीमोग्लोबिन लाल रक्त कोशिकाओं का एक प्रोटीन है जो ऑक्सीजन पहुँचाता है।",
        "hi-Latn": "Hemoglobin red blood cells ka protein hai jo oxygen le jaata hai.",
    },
    "platelet count": {
        "en": "A platelet count measures the cells that help your blood clot.",
        "hi": "प्लेटलेट काउंट उन कोशिकाओं की संख्या बताता है जो रक्त का थक्का बनाने में मदद करती हैं।",
        "hi-Latn": "Platelet count un cells ki sankhya batata hai jo khoon ka clot banane mein madad karti hain.",
    },
    "white blood cell count": {
        "en": "A white blood cell count measures cells that help the body fight infections.",
        "hi": "सफेद रक्त कोशिकाओं की गिनती उन कोशिकाओं की संख्या बताती है जो शरीर को संक्रमण से लड़ने में मदद करती हैं।",
        "hi-Latn": "White blood cell count un cells ki sankhya batata hai jo body ko infection se ladne mein madad karti hain.",
    },
}
_EDUCATION_HEADING = {"en": "General information", "hi": "सामान्य जानकारी", "hi-Latn": "General jaankari"}


def _report_explanation(references, language):
    copy = _REPORT_EXPLANATIONS[language]
    states = {row.get("verification", {}).get("status") for _, _, row in references}
    parts = [copy["base"]]
    if "source_conflict" in states:
        parts.append(copy["conflict"])
    if "partially_matched" in states:
        parts.append(copy["partial"])
    if states - {"source_conflict", "source_matched", "partially_matched"}:
        parts.append(copy["unverified"])
    if states == {"source_matched"}:
        parts.append(copy["matched"])
    names = {str(row.get("name", "")).strip().casefold() for _, _, row in references}
    notes = [_LAB_EDUCATION[name][language] for name in sorted(names & _LAB_EDUCATION.keys())]
    if notes:
        parts.append("**" + _EDUCATION_HEADING[language] + "**\n\n" + " ".join(notes))
    return "\n\n".join(parts)

_UNSAFE_REPLY = re.compile(
    r"\b(?:you (?:definitely|certainly) have|you do not need (?:medical|emergency)|"
    r"stop taking|double your dose|increase your dose|decrease your dose)\b", re.I
)
_UNSUPPORTED_PERSONAL_CLAIM = re.compile(
    r"\byour (?:report (?:says|shows|confirms|proves)|(?:test|result|level) (?:is|was|shows))\b|"
    r"(?:आपको निश्चित रूप से|दवा (?:बंद|शुरू) करें|दवा की खुराक बदलें|aapko pakka|dawa (?:band|shuru) kar)", re.I
)
_PERSONAL_MEDICAL_REQUEST = re.compile(
    r"\b(?:do i have|diagnose me|what (?:dose|dosage) should i|should i (?:stop|start|double|change) "
    r"(?:taking |my |the )?(?:medicine|medication|dose|dosage|prescription))\b|"
    r"(?:क्या मुझे .{0,35}(?:बीमारी है|दवा बंद|दवा शुरू)|mujhe .{0,30}(?:dawa band|dawa shuru|kaunsi dawa))", re.I
)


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
    if language and reply.kind in {"education", "insufficient"} and reply.language != language:
        raise GeminiServiceError("invalid_response")
    kind = reply.kind
    if kind != "urgent" and _PERSONAL_MEDICAL_REQUEST.search(question):
        kind = "safety"
    if kind in {"urgent", "safety"}:
        answer = _SAFETY_RESPONSES[actual_language][kind]
    elif kind != "report" and (
        any(char.isdecimal() for char in re.sub(r"(?m)^ {0,3}1[.)][ \t]+", "", answer))
        or _UNSAFE_REPLY.search(answer) or _UNSUPPORTED_PERSONAL_CLAIM.search(answer)
    ):
        raise GeminiServiceError("invalid_response")
    citations = []
    for reference in reply.citations if kind == "report" else ():
        source, ordinal, row = selection.references[reference]
        citations.append({"source_id": source, "ordinal": ordinal, "page": row.get("page")})
    if kind == "report":
        answer = _report_explanation([selection.references[reference] for reference in reply.citations], actual_language)
    return {
        "answer": answer, "kind": kind, "language": actual_language, "citations": citations,
        "coverage": {key: selection.payload[key] for key in ("unprocessed_reports", "omitted_measurements")},
    }
