import re

_PINPOINT = re.compile(r"[\s,]*(?:\bat\s+)?\bpara(?:graph)?\.?\s*(\d+)\s*$", re.IGNORECASE)


def split_citation(citation: str) -> tuple[str, int | None]:
    """'(2022) MADE-UP 1, para 12' -> ('(2022) MADE-UP 1', 12)"""
    match = _PINPOINT.search(citation)
    if not match:
        return citation.strip(), None
    return citation[: match.start()].strip(), int(match.group(1))
