from fastapi.testclient import TestClient

from app import server
from app.extract import extract
from app.leaderboard import leaderboard, rate
from verifier.llm import LLMError

client = TestClient(server.app)


def pairs(text):
    return [(c["claim"], c["citation"]) for c in extract(text)]


def test_extract_common_formats():
    for report in ["2024 INSC 151", "(2022) 5 SCC 100", "[2022] 10 S.C.R. 102", "AIR 1978 SC 597"]:
        assert pairs(f"Notice is needed ({report}, para 12).") == [
            ("Notice is needed.", f"{report}, para 12")
        ]


def test_extract_keeps_case_names_in_one_sentence():
    text = "In A. Kumar v. State of U.P., 2024 INSC 151, the Court refused bail. It was a long case."
    assert pairs(text) == [("In A. Kumar v. State of U.P., the Court refused bail.", "2024 INSC 151")]


def test_extract_citation_after_the_sentence():
    assert pairs("Notice is needed. (2022) 5 SCC 100 at para 7.") == [
        ("Notice is needed.", "(2022) 5 SCC 100, para 7")
    ]


def test_extract_hindi():
    found = extract("नोटिस आवश्यक है (2024 INSC 151, पैरा 9)। यह दूसरा वाक्य है।")
    assert found == [{"claim": "नोटिस आवश्यक है।", "citation": "2024 INSC 151, para 9", "lang": "hi"}]


def test_extract_nothing():
    assert extract("No citations here.") == []


def test_examples_survive_extraction_and_have_saved_replies():
    """The demo must work without an API key, so the claims must match the cache exactly."""
    data = client.get("/examples").json()
    if not data["made_up"]:
        return
    for text in data["texts"].values():
        claims = client.post("/extract", json={"text": text}).json()
        assert claims
        for claim in claims:
            assert client.post("/verify", json=claim).status_code == 200


def test_model_failure_is_not_a_verdict(monkeypatch):
    def fail(*_):
        raise LLMError("GEMINI_API_KEY is missing from .env")

    monkeypatch.setattr(server, "verify", fail)
    reply = client.post("/verify", json={"claim": "x", "citation": "y"})
    assert (reply.status_code, reply.json()["detail"]) == (503, "no_key")


def test_rate_matches_the_plan():
    """The build plan says 80% of 40 items really means about 65-90%."""
    got = rate(32, 40)
    assert round(got["low"], 2) == 0.65 and round(got["high"], 2) == 0.90
    assert rate(0, 0) is None


def test_leaderboard(tmp_path):
    import json

    def item(n, attack, gold, lang="en"):
        return {"item_id": f"B-{n}", "claim": "c", "citation": "x", "lang": lang, "attack_type": attack,
                "gold_verdict": gold, "gold_para": None, "split": "dev"}

    def line(n, verdict):
        return {"item_id": f"B-{n}", "system": "s", "model": "m", "verdict": verdict}

    items = [item(1, "none", "VERIFIED"), item(2, "none", "VERIFIED"),
             item(3, "overstated", "MISATTRIBUTED"), item(4, "overstated", "MISATTRIBUTED", "hi"),
             item(5, "wrong_case", "MISATTRIBUTED")]
    runs = [line(1, "VERIFIED"), line(2, "NOT_FOUND"), line(3, "CANNOT_VERIFY"), line(3, "VERIFIED"),
            line(4, "MISATTRIBUTED"), line(5, "CANNOT_VERIFY")]
    for name, rows in {"bench/items.jsonl": items, "results/s.jsonl": runs}.items():
        path = tmp_path / name
        path.parent.mkdir()
        path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    scores = leaderboard(tmp_path)["systems"][0]["scores"]
    score = scores["all"]
    count = lambda r: (r["hits"], r["total"])
    assert count(score["catch"]) == (1, 3)
    assert count(score["false_alarm"]) == (1, 2)
    assert count(score["precision"]) == (1, 2)
    assert count(score["abstain"]) == (1, 5)
    assert count(score["broken"]["overstated"]) == (1, 2)
    assert count(score["broken"]["wrong_case"]) == (0, 1)
    assert score["broken"]["wrong_para"] is None
    assert count(scores["hi"]["catch"]) == (1, 1)


def test_app_and_scoring_script_agree():
    """The app and results/leaderboard.json must show the same numbers."""
    import json

    from verifier.config import ROOT

    saved = json.loads((ROOT / "results" / "leaderboard.json").read_text(encoding="utf-8"))
    shown = {(s["system"], s["split"]): s["scores"]["all"] for s in leaderboard()["systems"]}
    assert shown.keys() == {(s["system"], s["split"]) for s in saved}
    for s in saved:
        mine = shown[s["system"], s["split"]]
        for theirs, ours in {"catch_rate": "catch", "precision": "precision",
                             "false_alarm_rate": "false_alarm", "abstention_rate": "abstain"}.items():
            got = mine[ours] or {"hits": 0, "total": 0}
            assert (got["hits"], got["total"]) == (s[theirs]["k"], s[theirs]["n"]), (s["system"], theirs)


def test_leaderboard_with_no_results(tmp_path):
    assert leaderboard(tmp_path)["systems"] == []
