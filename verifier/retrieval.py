"""Connects verify() to lookup(), search() and get_para(). config.yaml says which module provides them."""
from importlib import import_module

from .config import CONFIG
from .schemas import Paragraph

_source = import_module(CONFIG["retrieval"])


def lookup(citation: str) -> list[str]:
    return list(_source.lookup(citation))


def search(text: str, case_id: str | None, k: int = 5) -> list[Paragraph]:
    """Accepts records or plain dicts, and raises an error if a field is missing or wrong."""
    found = _source.search(text, case_id, k)
    return [Paragraph.model_validate(p, from_attributes=True) for p in found]


def get_para(case_id: str, para_no: int) -> Paragraph | None:
    """The paragraph with this number, or None if the case has no such paragraph."""
    found = _source.get_para(case_id, para_no)
    return None if found is None else Paragraph.model_validate(found, from_attributes=True)
