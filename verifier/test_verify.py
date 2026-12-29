"""Offline tests: no API key, no quota. Run with: python -m pytest verifier"""
import json

import httpx
import pytest

from verifier import llm
from verifier.config import CONFIG
from verifier.retrieval import lookup, search, split_citation
from verifier.verify import quote_matches, verify

CITE = "(2022) MADE-UP 1"
HOLDING = "delay may be condoned only where sufficient cause is shown for the entire period of delay"


def judge_says(monkeypatch, **changes):
    reply = {"verdict": "VERIFIED", "para_no": 14, "quote": HOLDING, "speaker": "court",
             "reason": "ok", "confidence": 0.9} | changes
    monkeypatch.setattr(llm, "complete", lambda prompt, schema: json.dumps(reply))


def test_lookup_and_search():
    assert lookup(CITE) == lookup("(2022) Made-Up  1, para 12") == ["MADEUP-2022-0001"]
    assert lookup("(2020) MADE-UP 999") == []
    assert split_citation(CITE + ", para 12") == (CITE, 12)
    assert search("sufficient cause for the entire period", "MADEUP-2022-0001", 1)[0].para_no == 14


def test_supported_claim_is_verified(monkeypatch):
    judge_says(monkeypatch)
    for citation in (CITE, CITE + ", para 14"):
        result = verify("x", citation)
        assert (result.verdict, result.para_no, result.quote_ok) == ("VERIFIED", 14, True)


def test_unknown_case_is_not_found_without_calling_the_model(monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda *args: pytest.fail("model was called"))
    assert verify("x", "(2020) MADE-UP 999").verdict == "NOT_FOUND"


@pytest.mark.parametrize("citation, changes, expected", [
    (CITE + ", para 12", {}, "MISATTRIBUTED"),
    (CITE, {"speaker": "counsel"}, "MISATTRIBUTED"),
    (CITE, {"speaker": "unknown"}, "CANNOT_VERIFY"),
    (CITE, {"quote": "delay is always to be excused in the interest of justice"}, "CANNOT_VERIFY"),
    (CITE, {"para_no": 99}, "CANNOT_VERIFY"),
    (CITE, {"confidence": 7}, "CANNOT_VERIFY"),
])
def test_code_checks_overrule_the_model(monkeypatch, citation, changes, expected):
    judge_says(monkeypatch, **changes)
    assert verify("x", citation).verdict == expected


def test_a_quote_we_cannot_find_is_never_shown(monkeypatch):
    judge_says(monkeypatch, verdict="MISATTRIBUTED", quote="these words are not in the judgment")
    result = verify("x", CITE)
    assert (result.evidence, result.quote_ok) == ("", False)


def test_quote_check():
    text = "Notice of 30 days is not by itself sufficient cause for the delay in this appeal."
    assert quote_matches("“is not by itself sufflcient  cause for the delay”", text)
    assert not quote_matches("Notice of 30 days is by itself sufficient cause for the delay", text)
    assert not quote_matches("Notice of 90 days is not by itself sufficient cause", text)
    assert not quote_matches("the delay", text)


def gemini_replies(monkeypatch, tmp_path, *responses):
    calls, queue = [], list(responses)
    monkeypatch.setattr(llm, "CACHE", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: calls.append(a) or queue.pop(0))
    return calls


def answer(text, finish="STOP"):
    content = {"parts": [{"text": "thinking", "thought": True}, {"text": text}]}
    return httpx.Response(200, json={"candidates": [{"content": content, "finishReason": finish}]})


def test_same_call_is_made_once_but_a_new_model_asks_again(monkeypatch, tmp_path):
    calls = gemini_replies(monkeypatch, tmp_path, answer("नमस्ते"), answer("two"))
    assert llm.complete("p", {}) == llm.complete("p", {}) == "नमस्ते"
    assert len(calls) == 1
    monkeypatch.setitem(CONFIG, "model", "another-model")
    assert llm.complete("p", {}) == "two"


@pytest.mark.parametrize("prompt, schema", [("new prompt", {}), ("p", {"type": "OBJECT"})])
def test_a_changed_prompt_or_schema_never_reuses_an_old_reply(monkeypatch, tmp_path, prompt, schema):
    gemini_replies(monkeypatch, tmp_path, answer("old"), answer("new"))
    assert llm.complete("p", {}) == "old"
    assert llm.complete(prompt, schema) == "new"


def test_busy_server_is_retried(monkeypatch, tmp_path):
    calls = gemini_replies(monkeypatch, tmp_path, httpx.Response(429), answer("ok"))
    assert llm.complete("p", {}) == "ok"
    assert len(calls) == 2


@pytest.mark.parametrize("response", [httpx.Response(400), answer("half", finish="MAX_TOKENS")])
def test_failures_are_not_saved(monkeypatch, tmp_path, response):
    gemini_replies(monkeypatch, tmp_path, response)
    with pytest.raises(llm.LLMError):
        llm.complete("p", {})
    assert list(tmp_path.iterdir()) == []
