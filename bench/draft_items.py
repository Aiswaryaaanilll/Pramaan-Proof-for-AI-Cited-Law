"""Draft items with AI:  python bench/draft_items.py gemini <model-name>"""
import json, os, random, re, sys, time
from pathlib import Path
import requests
from dotenv import load_dotenv

URLS = {"gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "groq": "https://api.groq.com/openai/v1/chat/completions",
        "openrouter": "https://openrouter.ai/api/v1/chat/completions"}
PROMPT = """From the Indian Supreme Court judgment below, write 6 test claims. Use ONLY the judgment.
Reply with only a JSON list of objects: {"type": ..., "claim": ..., "para": <integer paragraph number>}
- three of type "none": correct paraphrases of what the Court itself held or directed, from different paragraphs
- one "overstated": a holding made subtly too broad or with one condition changed, so it is false; para = the real paragraph
- one "wrong_para": a correct, specific holding; para = the paragraph that really supports it
- one "counsel_as_holding": an argument made by a party's counsel that the Court did NOT adopt, written as a plain legal statement; para = where counsel argues it
Each claim is one sentence and must not name the case.

JUDGMENT:
"""

load_dotenv()
if len(sys.argv) != 3 or sys.argv[1] not in URLS:
    sys.exit(__doc__)
provider, model = sys.argv[1:]
key = os.environ[f"{provider.upper()}_API_KEY"]
random.seed(27)
picked = json.loads(Path("bench/picked.json").read_text(encoding="utf-8-sig"))
done = Path("bench/items.jsonl").read_text(encoding="utf-8-sig")
out = Path("bench/drafts.jsonl")
have = out.read_text(encoding="utf-8") if out.exists() else ""

cases = []
for p in picked:
    text = Path(f"bench/judgments/{p['file']}.txt").read_text(encoding="utf-8")
    cite = text.splitlines()[0].strip()
    if cite not in done:
        cases.append((cite, p["split"], text))

for i, (cite, split, text) in enumerate(cases):
    if cite in have:
        continue
    for attempt in range(4):
        r = requests.post(URLS[provider], headers={"Authorization": f"Bearer {key}"}, timeout=180,
                          json={"model": model, "temperature": 0.4,
                                "messages": [{"role": "user", "content": PROMPT + text}]})
        if r.status_code != 429:
            break
        time.sleep(30 * (attempt + 1))
    if not r.ok:
        sys.exit(f"{r.status_code}: {r.text[:500]}")
    try:
        reply = r.json()["choices"][0]["message"]["content"]
        claims = json.loads(re.search(r"\[.*\]", reply, re.S).group())
        rows = []
        def add(kind, claim, citation, verdict, para):
            rows.append({"claim": claim, "citation": citation, "lang": "en", "attack_type": kind,
                         "gold_verdict": verdict, "gold_para": para, "split": split})
        for c in claims:
            kind, para = c["type"], int(c["para"])
            cited = para + 1 if kind == "wrong_para" else para
            add(kind, c["claim"], f"{cite}, para {cited}",
                "VERIFIED" if kind == "none" else "MISATTRIBUTED", para)
        true = [c for c in claims if c["type"] == "none"]
        # wrong_case: a true claim attached to another judgment of the same split
        others = [c for c, s, _ in cases if s == split and c != cite]
        if others:
            add("wrong_case", true[0]["claim"], f"{random.choice(others)}, para {true[0]['para']}",
                "MISATTRIBUTED", None)
        add("invented_case", true[-1]["claim"], f"[{random.randint(2022, 2025)}] {random.randint(13, 16)} S.C.R. {random.randint(100, 900)}, para {random.randint(3, 15)}",
            "NOT_FOUND", None)
    except Exception as e:
        print("skipped", cite, "-", e)
        continue
    with out.open("a", encoding="utf-8") as f:
        f.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    print(f"{i + 1}/{len(cases)} {cite}: {len(rows)} drafts")
    time.sleep(2)
