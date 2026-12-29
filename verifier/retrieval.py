"""STAND-IN for Member 1: reads made-up paragraphs from samples/.

When the real lookup() and search() are ready, import them here instead.
"""
import re
from functools import lru_cache

from .config import ROOT
from .schemas import Paragraph

SAMPLE = ROOT / "verifier" / "samples" / "paragraphs.jsonl"
_PINPOINT = re.compile(r"[\s,]*(?:\bat\s+)?\bpara(?:graph)?\.?\s*(\d+)\s*$", re.IGNORECASE)


@lru_cache
def _paragraphs() -> list[Paragraph]:
    lines = SAMPLE.read_text(encoding="utf-8").splitlines()
    return [Paragraph.model_validate_json(line) for line in lines if line.strip()]


def split_citation(citation: str) -> tuple[str, int | None]:
    """'(2022) MADE-UP 1, para 12' -> ('(2022) MADE-UP 1', 12)"""
    match = _PINPOINT.search(citation)
    if not match:
        return citation.strip(), None
    return citation[: match.start()].strip(), int(match.group(1))


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold().replace(".", ""))


def lookup(citation: str) -> list[str]:
    """Return matching case_ids. An empty list means not found in our index."""
    wanted = _words(split_citation(citation)[0])
    return sorted({p.case_id for p in _paragraphs() if _words(p.citation) == wanted})


def search(text: str, case_id: str | None, k: int = 5) -> list[Paragraph]:
    """Return the k best paragraphs, ranked by shared words, within one case if given."""
    wanted = set(_words(text))
    pool = [p for p in _paragraphs() if case_id is None or p.case_id == case_id]
    return sorted(pool, key=lambda p: -len(wanted & set(_words(p.text))))[:k]
