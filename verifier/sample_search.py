"""STAND-IN for Member 1: lookup(), search() and get_para() over the made-up paragraphs in samples/."""
import re
from functools import lru_cache

from .citation import split_citation
from .config import ROOT
from .schemas import Paragraph

SAMPLE = ROOT / "verifier" / "samples" / "paragraphs.jsonl"


@lru_cache
def _paragraphs() -> list[Paragraph]:
    lines = SAMPLE.read_text(encoding="utf-8").splitlines()
    return [Paragraph.model_validate_json(line) for line in lines]


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold().replace(".", ""))


def lookup(citation: str) -> list[str]:
    wanted = _words(split_citation(citation)[0])
    return sorted({p.case_id for p in _paragraphs() if _words(p.citation) == wanted})


def search(text: str, case_id: str | None, k: int = 5) -> list[Paragraph]:
    wanted = set(_words(text))
    pool = [p for p in _paragraphs() if case_id is None or p.case_id == case_id]
    return sorted(pool, key=lambda p: -len(wanted & set(_words(p.text))))[:k]


def get_para(case_id: str, para_no: int) -> Paragraph | None:
    return next((p for p in _paragraphs() if (p.case_id, p.para_no) == (case_id, para_no)), None)
