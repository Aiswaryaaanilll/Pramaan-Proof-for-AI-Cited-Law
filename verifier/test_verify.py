"""Offline tests: no API key, no quota. Run with: python -m pytest verifier"""
import json

import httpx
import pytest

from verifier import llm, retrieval, sample_search
from verifier.check_retrieval import problems
from verifier.citation import split_citation
from verifier.config import CONFIG
from verifier.retrieval import lookup, search
from verifier.verify import quote_matches, verify


@pytest.fixture(autouse=True)
def made_up_cases(monkeypatch):
    monkeypatch.setattr(retrieval, "_source", sample_search)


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


def test_retrieval_check_passes_the_stand_in():
    assert problems(CITE, 14) == []


def test_retrieval_check_catches_a_missing_get_para(monkeypatch):
    monkeypatch.delattr(retrieval._source, "get_para")
    assert [p for p in problems(CITE, 14) if p.startswith("get_para() returns the paragraph")]


def test_search_accepts_dicts_and_rejects_bad_records(monkeypatch):
    good = sample_search.search("delay", None, 1)[0].model_dump()
    monkeypatch.setattr(retrieval._source, "search", lambda *args: [good])
    assert search("x", None)[0].para_no == good["para_no"]
    monkeypatch.setattr(retrieval._source, "search", lambda *args: [good | {"para_no": "12A"}])
    with pytest.raises(ValueError):
        search("x", None)


def test_a_case_without_text_abstains_without_calling_the_model(monkeypatch):
    monkeypatch.setattr(retrieval._source, "search", lambda *args: [])
    monkeypatch.setattr(llm, "complete", lambda *args: pytest.fail("model was called"))
    assert verify("x", CITE + ", para 99").verdict == "CANNOT_VERIFY"


def record_calls(monkeypatch):
    """Record every prompt and search query. The stand-in model finds no support."""
    prompts, queries, search_samples = [], [], sample_search.search

    def model(prompt, schema):
        prompts.append(prompt)
        if "english" in schema["properties"]:
            return json.dumps({"english": "ENGLISH QUERY"})
        return json.dumps({"verdict": "CANNOT_VERIFY", "para_no": None, "quote": "",
                           "speaker": "unknown", "reason": "ok", "confidence": 0})

    def spy(text, case_id, k):
        queries.append(text)
        return search_samples(text, case_id, k)

    monkeypatch.setattr(llm, "complete", model)
    monkeypatch.setattr(retrieval._source, "search", spy)
    return prompts, queries


def test_hindi_is_translated_for_search_only(monkeypatch):
    prompts, queries = record_calls(monkeypatch)
    verify("देरी माफ की जानी चाहिए।", CITE, "hi")
    assert queries == ["ENGLISH QUERY"]
    assert len(prompts) == 2
    assert "देरी माफ की जानी चाहिए।" in prompts[1] and "ENGLISH QUERY" not in prompts[1]


def test_english_is_not_translated(monkeypatch):
    prompts, queries = record_calls(monkeypatch)
    verify("Delay is excused.", CITE)
    assert queries == ["Delay is excused."] and len(prompts) == 1


def test_cited_paragraph_is_always_shown_to_the_model_once(monkeypatch):
    prompts, _ = record_calls(monkeypatch)
    monkeypatch.setitem(CONFIG, "search_k", 1)
    for cited in (11, 14):  # search alone finds only 14
        verify("sufficient cause for the entire period", f"{CITE}, para {cited}")
        assert prompts[-1].count("[para 14]") == 1
        assert prompts[-1].count("[para 11]") == (cited == 11)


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


PAGE_BREAK = (
    "Payment of the enhanced rate was not made with effect from the earlier date it "
    "[2024] 10 S.C.R. 1401 The Patna Municipal Corporation & Ors. v. M/s Tribro Ad Bureau & Ors. "
    "was notified by the Corporation. The demand was raised later. We find no error in the demand."
)


def test_quote_may_cross_a_page_header():
    assert quote_matches("with effect from the earlier date it was notified by the Corporation", PAGE_BREAK)
    assert quote_matches("with effect from the earlier date it [...] was notified by the Corporation", PAGE_BREAK)
    # The same gap is refused when it hides a "not".
    hidden = PAGE_BREAK.replace("Ors. was notified", "Ors. was not notified")
    assert not quote_matches("with effect from the earlier date it was notified by the Corporation", hidden)
    assert not quote_matches("the enhanced rate was made with effect from the earlier date it was notified", PAGE_BREAK)


def test_quote_may_skip_only_whole_sentences():
    assert quote_matches("was notified by the Corporation. ... We find no error in the demand.", PAGE_BREAK)
    assert not quote_matches("We find no error in the demand. ... was notified by the Corporation.", PAGE_BREAK)
    text = "The High Court may, in a proper case and for reasons recorded, grant bail to the accused person."
    assert not quote_matches("The High Court may, ... grant bail to the accused person.", text)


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


def test_a_used_up_daily_quota_is_not_retried(monkeypatch, tmp_path):
    spent = httpx.Response(429, text='"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"')
    calls = gemini_replies(monkeypatch, tmp_path, spent)
    with pytest.raises(llm.LLMError):
        llm.complete("p", {})
    assert len(calls) == 1


@pytest.mark.parametrize("response", [httpx.Response(400), answer("half", finish="MAX_TOKENS")])
def test_failures_are_not_saved(monkeypatch, tmp_path, response):
    gemini_replies(monkeypatch, tmp_path, response)
    with pytest.raises(llm.LLMError):
        llm.complete("p", {})
    assert list(tmp_path.iterdir()) == []
