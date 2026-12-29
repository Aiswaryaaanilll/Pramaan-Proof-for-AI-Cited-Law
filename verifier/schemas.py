"""Shared types. Must match CONTRACTS.md."""
from typing import Literal

from pydantic import BaseModel, Field

VerdictName = Literal["VERIFIED", "MISATTRIBUTED", "NOT_FOUND", "CANNOT_VERIFY"]
AttackType = Literal[
    "none", "invented_case", "wrong_case", "wrong_para", "overstated", "counsel_as_holding"
]
Lang = Literal["en", "hi"]
Split = Literal["dev", "held"]
Speaker = Literal["court", "counsel", "unknown"]


class Paragraph(BaseModel):
    case_id: str
    title: str
    citation: str
    year: int
    para_no: int
    text: str

    @property
    def para_id(self) -> str:
        return f"{self.case_id}-p{self.para_no}"


class Item(BaseModel):
    item_id: str
    claim: str
    citation: str
    lang: Lang
    attack_type: AttackType
    gold_verdict: VerdictName
    gold_para: int | None
    split: Split


class Verdict(BaseModel):
    verdict: VerdictName
    case_id: str | None = None
    para_no: int | None = None
    evidence: str = ""
    reason: str
    quote_ok: bool = False
    speaker: Speaker | None = None
    confidence: float = Field(default=0.0, ge=0, le=1)


class RunLine(BaseModel):
    item_id: str
    system: str
    model: str
    prompt_version: str
    raw_output: str
    verdict: VerdictName
