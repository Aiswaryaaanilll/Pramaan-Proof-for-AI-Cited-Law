"""The web page and the API.   python -m uvicorn app.server:app --port 8000"""
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from verifier.config import CONFIG, ROOT
from verifier.llm import LLMError
from verifier.retrieval import get_para, lookup
from verifier.schemas import Lang, Paragraph, Verdict
from verifier.verify import verify

from . import leaderboard as board
from .extract import cited_para, extract

STATIC = Path(__file__).resolve().parent / "static"
MADE_UP = CONFIG["retrieval"] == "verifier.sample_search"
log = logging.getLogger("uvicorn.error")
app = FastAPI(title="Pramaan")


class VerifyRequest(BaseModel):
    claim: str = Field(min_length=1, max_length=2000)
    citation: str = Field(min_length=1, max_length=300)
    lang: Lang = "en"


class ExtractRequest(BaseModel):
    text: str = Field(max_length=20000)


class Evidence(BaseModel):
    found: Paragraph | None  # the paragraph the verdict points to
    cited: Paragraph | None  # the paragraph the citation points to
    cited_para: int | None


@app.post("/verify")
def post_verify(request: VerifyRequest) -> Verdict:
    try:
        return verify(request.claim, request.citation, request.lang)
    except LLMError as error:
        log.error("No answer from the model: %s", error)
        code = "no_key" if "GEMINI_API_KEY" in str(error) else "model_unavailable"
        raise HTTPException(503, code) from error


@app.post("/extract")
def post_extract(request: ExtractRequest) -> list[dict]:
    return extract(request.text)


@app.get("/evidence")
def get_evidence(case_id: str, citation: str, para_no: int | None = None) -> Evidence:
    cited = cited_para(citation)
    return Evidence(
        found=None if para_no is None else get_para(case_id, para_no),
        cited=None if cited is None else get_para(case_id, cited),
        cited_para=cited,
    )


@app.get("/leaderboard")
def get_leaderboard() -> dict:
    return board.leaderboard()


@app.get("/examples")
def get_examples() -> dict:
    """Text to try, built from development items only, never the held-out ones."""
    folder = ROOT / "verifier" / "samples" / "claims.jsonl" if MADE_UP else ROOT / "bench" / "items.jsonl"
    texts = {}
    for lang in ("en", "hi"):
        chosen = {}
        for item in board.read_lines(folder):
            kind = item["attack_type"]
            seen = [other["claim"] for other in chosen.values()]
            if item["split"] != "dev" or item["lang"] != lang or kind in chosen or item["claim"] in seen:
                continue
            if kind == "invented_case" or lookup(item["citation"]):
                chosen[kind] = item
        if set(chosen) - {"invented_case"}:
            texts[lang] = " ".join(_sentence(i) for i in list(chosen.values())[:4])
    return {"made_up": MADE_UP, "texts": texts}


def _sentence(item: dict) -> str:
    claim = item["claim"].strip()
    return f"{claim[:-1]}, {item['citation']}{claim[-1]}"


@app.get("/")
def page() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
