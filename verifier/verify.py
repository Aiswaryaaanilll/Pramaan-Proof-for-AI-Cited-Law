"""verify(): the model judges whether the text supports the claim, then code checks the model."""
import json
import re
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz

from . import llm
from .citation import split_citation
from .config import CONFIG, ROOT
from .retrieval import get_para, lookup, search
from .schemas import Paragraph, Speaker, Verdict

# A quote that differs in one of these words, or in a number, can mean the opposite.
_NEGATIONS = {"no", "not", "never", "nor", "neither", "cannot", "without", "unless", "except"}
_PAGE_HEADER = re.compile(r"s\.\s?c\.\s?r\.|supreme court reports|\ba b c d\b")
_ELLIPSIS = re.compile(r"\s*\[?(?:\.\.\.|…)\]?\s*")

REPLY_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "para_no": {"type": "INTEGER", "nullable": True},
        "quote": {"type": "STRING"},
        "speaker": {"type": "STRING", "enum": ["court", "counsel", "unknown"]},
        "word_check": {"type": "STRING"},
        "verdict": {"type": "STRING", "enum": ["VERIFIED", "MISATTRIBUTED", "CANNOT_VERIFY"]},
        "reason": {"type": "STRING"},
        "confidence": {"type": "NUMBER"},
    },
}
# The model fills these in order, so it compares the words before it picks a verdict.
REPLY_SCHEMA["required"] = REPLY_SCHEMA["propertyOrdering"] = list(REPLY_SCHEMA["properties"])

TRANSLATION_SCHEMA = {
    "type": "OBJECT",
    "properties": {"english": {"type": "STRING"}},
    "required": ["english"],
}

REASONS = {
    "not_found": {
        "en": "Not found in our index. This does not prove that the case doesn't exist.",
        "hi": "यह हमारे सूचकांक में नहीं मिला। इससे यह सिद्ध नहीं होता कि मामला मौजूद नहीं है।",
    },
    "many_cases": {
        "en": "This citation matches more than one case.",
        "hi": "यह उद्धरण एक से अधिक मामलों से मेल खाता है।",
    },
    "no_text": {
        "en": "The case is in our index, but no text was found to check.",
        "hi": "मामला हमारे सूचकांक में है, लेकिन जाँचने के लिए कोई पाठ नहीं मिला।",
    },
    "bad_reply": {
        "en": "The AI's answer could not be used.",
        "hi": "एआई का उत्तर उपयोग योग्य नहीं था।",
    },
    "bad_quote": {
        "en": "The AI's quote does not match the judgment text.",
        "hi": "एआई का उद्धृत अंश निर्णय के पाठ से मेल नहीं खाता।",
    },
    "counsel": {
        "en": "These are counsel's words, not the Court's holding.",
        "hi": "ये वकील के शब्द हैं, न्यायालय का निर्णय नहीं।",
    },
    "speaker_unknown": {
        "en": "It is unclear whether these are the Court's own words.",
        "hi": "यह स्पष्ट नहीं है कि ये न्यायालय के अपने शब्द हैं या नहीं।",
    },
    "wrong_para": {
        "en": "The support is in paragraph {found}, not paragraph {cited}.",
        "hi": "इसका समर्थन अनुच्छेद {found} में है, अनुच्छेद {cited} में नहीं।",
    },
}


class JudgeReply(BaseModel):
    verdict: Literal["VERIFIED", "MISATTRIBUTED", "CANNOT_VERIFY"]
    para_no: int | None
    quote: str
    speaker: Speaker
    reason: str
    confidence: float = Field(ge=0, le=1)


def verify(claim: str, citation: str, lang: str = "en") -> Verdict:
    return verify_with_raw(claim, citation, lang)[0]


def verify_with_raw(claim: str, citation: str, lang: str = "en") -> tuple[Verdict, str]:
    """Also return the model's own reply, before the code checks. Empty if no model was called."""
    case_ids = lookup(citation)
    if not case_ids:
        return Verdict(verdict="NOT_FOUND", reason=REASONS["not_found"][lang]), ""
    if len(case_ids) > 1:
        return Verdict(verdict="CANNOT_VERIFY", reason=REASONS["many_cases"][lang]), ""

    case_id = case_ids[0]
    cited_para = split_citation(citation)[1]
    # The judgments are in English, so Hindi claims are translated to search them.
    # The model still judges the original Hindi.
    query = _to_english(claim) if lang == "hi" else claim
    paragraphs = _candidates(query, case_id, cited_para)
    if not paragraphs:
        reason = REASONS["no_text"][lang]
        return Verdict(verdict="CANNOT_VERIFY", case_id=case_id, reason=reason), ""
    raw = llm.complete(_build_prompt(claim, lang, cited_para, paragraphs), REPLY_SCHEMA)
    try:
        reply = JudgeReply.model_validate_json(raw)
    except ValidationError:
        reason = REASONS["bad_reply"][lang]
        return Verdict(verdict="CANNOT_VERIFY", case_id=case_id, reason=reason), raw
    return _apply_checks(reply, case_id, cited_para, paragraphs, lang), raw


def _to_english(claim: str) -> str:
    template = (ROOT / "prompts" / f"{CONFIG['translate_prompt']}.txt").read_text(encoding="utf-8")
    raw = llm.complete(template.replace("{claim}", claim.strip()), TRANSLATION_SCHEMA)
    return json.loads(raw)["english"]


def _candidates(query: str, case_id: str, cited_para: int | None) -> list[Paragraph]:
    """The best matches in the case, plus the cited paragraph, fetched directly."""
    found = search(query, case_id, CONFIG["search_k"])
    if cited_para is not None and cited_para not in [p.para_no for p in found]:
        cited = get_para(case_id, cited_para)
        if cited:
            found.append(cited)
    return found


def _build_prompt(
    claim: str, lang: str, cited_para: int | None, paragraphs: list[Paragraph]
) -> str:
    template = (ROOT / "prompts" / f"{CONFIG['prompt_version']}.txt").read_text(encoding="utf-8")
    values = {
        "claim": claim.strip(),
        "lang": lang,
        "cited_para": "none given" if cited_para is None else str(cited_para),
        "paragraphs": "\n\n".join(f"[para {p.para_no}] {p.text}" for p in paragraphs),
    }
    # One pass, so braces inside the claim or judgment are never treated as slots.
    return re.sub(r"\{(claim|lang|cited_para|paragraphs)\}", lambda m: values[m[1]], template)


def quote_matches(quote: str, text: str) -> bool:
    """Allow small PDF errors and page headers, but not a changed 'not' or a changed number.

    A quote may skip text with "...", but only between complete sentences.
    """
    text = _drop_page_headers(_ELLIPSIS.sub(" ", _tidy(quote)), _tidy(text))
    start, before = 0, ""
    for piece in _ELLIPSIS.split(_tidy(quote)):
        found = _find(piece, text[start:])
        if found is None:
            return False
        skipped = text[start : start + found[0]].strip()
        if before and skipped and not before.endswith((".", "?", "!")):
            return False
        start, before = start + found[1], piece
    return True


def _find(quote: str, text: str) -> tuple[int, int] | None:
    if len(quote.split()) < 4 or len(quote) > len(text):
        return None
    match = fuzz.partial_ratio_alignment(quote, text, score_cutoff=CONFIG["quote_threshold"])
    if match is None or _key_words(quote) != _key_words(text[match.dest_start : match.dest_end]):
        return None
    return match.dest_start, match.dest_end


def _drop_page_headers(quote: str, text: str) -> str:
    """Remove a page header that interrupts the quoted words. Never removes a 'not'."""
    words, kept = text.split(), []
    for tag, i, j, _, _ in SequenceMatcher(None, words, quote.split(), autojunk=False).get_opcodes():
        gap = words[i:j]
        header = tag == "delete" and len(gap) <= 45 and _PAGE_HEADER.search(" ".join(gap))
        if not header or _NEGATIONS & set(gap):
            kept += gap
    return " ".join(kept)


def _tidy(text: str) -> str:
    text = text.translate(str.maketrans("“”‘’", "\"\"''")).strip().strip("\"'")
    return " ".join(text.casefold().split())


def _key_words(text: str) -> list[str]:
    words = re.findall(r"\w+", text)
    return [w for w in words if w in _NEGATIONS or any(c.isdigit() for c in w)]


def _apply_checks(
    reply: JudgeReply, case_id: str, cited_para: int | None, paragraphs: list[Paragraph], lang: str
) -> Verdict:
    source = next((p for p in paragraphs if p.para_no == reply.para_no), None)
    quote_ok = source is not None and quote_matches(reply.quote, source.text)
    verdict, reason = reply.verdict, reply.reason

    if verdict == "VERIFIED":
        if not quote_ok:
            verdict, reason = "CANNOT_VERIFY", REASONS["bad_quote"][lang]
        elif reply.speaker == "counsel":
            verdict, reason = "MISATTRIBUTED", REASONS["counsel"][lang]
        elif reply.speaker == "unknown":
            verdict, reason = "CANNOT_VERIFY", REASONS["speaker_unknown"][lang]
        elif cited_para is not None and cited_para != reply.para_no:
            verdict = "MISATTRIBUTED"
            reason = REASONS["wrong_para"][lang].format(found=reply.para_no, cited=cited_para)

    return Verdict(
        verdict=verdict,
        case_id=case_id,
        para_no=source.para_no if source else None,
        evidence=reply.quote if quote_ok else "",  # never show a quote we could not find
        reason=reason,
        quote_ok=quote_ok,
        speaker=reply.speaker if quote_ok else None,
        confidence=reply.confidence,
    )
