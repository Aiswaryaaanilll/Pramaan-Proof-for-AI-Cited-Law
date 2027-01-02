"""Split pasted text into claims and their citations. Plain rules, no model."""
import re

from verifier.citation import split_citation

_REPORT = r"""(?:
    \b(?:19|20)\d\d\s+INSC\s+\d+                                   # 2024 INSC 151
  | \((?:19|20)\d\d\)\s*(?:Supp\.?\s*)?(?:\(?\d+\)?\s+)?
      (?:SCC(?:\s+OnLine\s+SC)?|S\.\s?C\.\s?C\.|SCR|MADE-UP)\s+\d+  # (2022) 5 SCC 100
  | \[(?:19|20)\d\d\]\s*(?:Supp\.?\s*)?(?:\(?\d+\)?\s+)?
      (?:S\.\s?C\.\s?R\.|SCR)\s+\d+                                # [2022] 10 S.C.R. 102
  | \bAIR\s+(?:19|20)\d\d\s+SC\s+\d+                               # AIR 1978 SC 597
)"""
_PARA = r"(?:[\s,]*(?:\bat\s+)?(?:\bpara(?:graph)?\b\.?|पैरा|अनुच्छेद)\s*(?P<para>\d+))?"
CITATION = re.compile(rf"(?P<report>{_REPORT}){_PARA}", re.VERBOSE | re.IGNORECASE)

_MARK = "\ue000{}\ue001"  # private-use characters stand in for each citation
_MARKED = re.compile(r"\ue000(\d+)\ue001")
_BREAK = re.compile(r"(?<=[.!?।])[\"”’)\]]*\s+|\n+")
_ABBREVIATION = re.compile(
    r"(?:\b(?:v|vs|no|nos|rs|mr|mrs|ms|dr|smt|shri|j|jj|cj|ors|anr|art|arts|sec|ss|cl|ltd|pvt|co|para|paras)"
    r"|\b[A-Z])\.$",
    re.IGNORECASE,
)


def extract(text: str) -> list[dict]:
    """[{claim, citation, lang}], one for each citation, in the order they appear."""
    citations: list[str] = []

    def hide(match: re.Match) -> str:
        report = " ".join(match["report"].split())
        citations.append(f"{report}, para {match['para']}" if match["para"] else report)
        return _MARK.format(len(citations) - 1)

    marked = CITATION.sub(hide, re.sub("[\ue000\ue001]", "", text))
    found, previous = [], ""
    for sentence in _sentences(marked):
        numbers = [int(n) for n in _MARKED.findall(sentence)]
        claim = _clean(sentence)
        # "The Court held X. (2022) 5 SCC 100." puts the citation in a sentence of its own.
        if numbers and not re.search(r"\w{2}", claim):
            claim = previous
        for number in numbers:
            found.append({"claim": claim, "citation": citations[number], "lang": language(claim)})
        if claim:
            previous = claim
    return found


def cited_para(citation: str) -> int | None:
    return split_citation(citation)[1]


def language(text: str) -> str:
    hindi = len(re.findall(r"[\u0900-\u097f]", text))
    return "hi" if hindi > len(re.findall(r"[A-Za-z]", text)) else "en"


def _sentences(text: str) -> list[str]:
    parts, start = [], 0
    for gap in _BREAK.finditer(text):
        before = text[start : gap.start()]
        if "\n" not in gap[0] and _ABBREVIATION.search(before):
            continue
        parts.append(text[start : gap.end()].strip())
        start = gap.end()
    parts.append(text[start:].strip())
    return [p for p in parts if p]


def _clean(sentence: str) -> str:
    claim = _MARKED.sub("", sentence)
    claim = re.sub(r"[(\[]\s*(?:see|in)?[\s,;:]*[)\]]", "", claim, flags=re.IGNORECASE)
    claim = re.sub(r"\s+([.,;:!?।])", r"\1", " ".join(claim.split()))
    claim = re.sub(r"[,;:]+(?=[.!?।,;:])", "", claim)
    return claim.strip(" ,;:")
