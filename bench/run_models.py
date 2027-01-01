"""Test a model on the dev items, alone and with the judgment text.
From the repo root:  python bench/run_models.py <provider> <model-name>
provider: gemini | groq | openrouter  (key in .env, e.g. GROQ_API_KEY=...)
"""
import hashlib, json, os, re, sys, time
from pathlib import Path
import requests
from dotenv import load_dotenv

URLS = {"gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "groq": "https://api.groq.com/openai/v1/chat/completions",
        "openrouter": "https://openrouter.ai/api/v1/chat/completions"}
PROMPT = """You are checking a claim about Indian Supreme Court case law.
Claim: {claim}
Citation: {citation}
{context}
Answer with exactly one word:
VERIFIED (the cited paragraph supports the claim as the Court's own view),
MISATTRIBUTED (real case, but wrong paragraph, case or holding, or only a party's argument),
NOT_FOUND (no such case),
CANNOT_VERIFY (you are not sure)."""
VERDICTS = ["VERIFIED", "MISATTRIBUTED", "NOT_FOUND", "CANNOT_VERIFY"]

load_dotenv()
if len(sys.argv) != 3 or sys.argv[1] not in URLS:
    sys.exit(__doc__)
provider, model = sys.argv[1:]
key = os.environ[f"{provider.upper()}_API_KEY"]
for d in ("cache", "results", "prompts"):
    Path(d).mkdir(exist_ok=True)
Path("prompts/baseline_v1.txt").write_text(PROMPT, encoding="utf-8")
texts = [p.read_text(encoding="utf-8") for p in Path("bench/judgments").glob("*.txt")]
items = [json.loads(l) for l in Path("bench/items.jsonl").read_text(encoding="utf-8-sig").splitlines() if l.strip()]

def judgment_for(citation):
    neutral = citation.split(",")[0].strip()
    pattern = re.escape(neutral) + r"(?!\d)"
    # the judgment's own citation is near the top of its file
    return next((t for t in texts if re.search(pattern, t[:600])), None)

def ask(prompt):
    path = Path("cache") / (hashlib.sha256(f"{provider}|{model}|{prompt}".encode()).hexdigest() + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["output"]
    for attempt in range(5):
        r = requests.post(URLS[provider], headers={"Authorization": f"Bearer {key}"}, timeout=120,
                          json={"model": model, "temperature": 0,
                                "messages": [{"role": "user", "content": prompt}]})
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        time.sleep((30 if r.status_code == 429 else 10) * (attempt + 1))
    if not r.ok:
        sys.exit(f"{r.status_code}: {r.text[:500]}")
    out = r.json()["choices"][0]["message"]["content"] or ""
    path.write_text(json.dumps({"model": model, "prompt": prompt, "output": out}), encoding="utf-8")
    return out

name = re.sub(r"[^\w.-]", "_", model)
for mode in ("alone", "with_text"):
    system = f"{name}_{mode}"
    with open(f"results/{system}.jsonl", "w", encoding="utf-8") as f:
        right = total = 0
        for it in (i for i in items if i["split"] == "dev"):
            context = ""
            if mode == "with_text":
                context = "Judgment text:\n" + (judgment_for(it["citation"]) or "(no judgment with this citation was found)")
            raw = ask(PROMPT.format(claim=it["claim"], citation=it["citation"], context=context))
            found = re.findall("|".join(VERDICTS), raw.upper())
            verdict = found[-1] if found else "CANNOT_VERIFY"
            f.write(json.dumps({"item_id": it["item_id"], "system": system, "model": model,
                                "prompt_version": "baseline_v1", "raw_output": raw, "verdict": verdict}) + "\n")
            right += verdict == it["gold_verdict"]
            total += 1
    print(f"{system}: {right}/{total} matched the gold verdict")