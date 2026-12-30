"""Approve drafts one by one until there are 60 items:  python bench/review.py"""
import collections, json, random, re
from pathlib import Path

TARGET = {"none": 20, "overstated": 8, "wrong_para": 8, "counsel_as_holding": 8,
          "wrong_case": 8, "invented_case": 8}
items_path, seen_path = Path("bench/items.jsonl"), Path("bench/reviewed.txt")
items = [json.loads(l) for l in items_path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
drafts = [json.loads(l) for l in Path("bench/drafts.jsonl").read_text(encoding="utf-8").splitlines()]
seen = set(seen_path.read_text(encoding="utf-8").splitlines()) if seen_path.exists() else set()
texts = [p.read_text(encoding="utf-8") for p in Path("bench/judgments").glob("*.txt")]
count = collections.Counter(i["attack_type"] for i in items)
random.seed(27)
random.shuffle(drafts)

def paragraph(citation, n):
    cite = citation.split(",")[0]
    text = next((t for t in texts if re.search(re.escape(cite) + r"(?!\d)", t[:600])), None)
    if text is None:
        return "(no such judgment in our set)"
    m = re.search(rf"^\s*{n}\.\s.*?(?=^\s*{n + 1}\.\s|\Z)", text, re.M | re.S)
    return m.group()[:2500] if m else "(paragraph not found: open the file)"

for d in drafts:
    key = d["claim"] + "|" + d["citation"]
    if key in seen or count[d["attack_type"]] >= TARGET.get(d["attack_type"], 0):
        continue
    cited = int(d["citation"].rsplit(" ", 1)[1])
    print("\n" + "=" * 60)
    print(f"{d['attack_type']}  ->  {d['gold_verdict']}\nCLAIM: {d['claim']}\nCITES: {d['citation']}")
    print("\n--- cited paragraph ---\n" + paragraph(d["citation"], cited))
    if d["gold_para"] not in (None, cited):
        print("\n--- paragraph said to support it ---\n" + paragraph(d["citation"], d["gold_para"]))
    answer = input("\nKeep? y = yes, n = no, q = quit: ").strip().lower()
    if answer == "q":
        break
    if answer == "y":
        d = {"item_id": f"B-{len(items) + 1:04d}", **d}
        items.append(d)
        count[d["attack_type"]] += 1
        with items_path.open("a", encoding="utf-8") as f:
            f.write("\n" + json.dumps(d, ensure_ascii=False))
    with seen_path.open("a", encoding="utf-8") as f:
        f.write(key.replace("\n", " ") + "\n")
    print(f"{len(items)}/60 items")

print("Total:", len(items), dict(count))
