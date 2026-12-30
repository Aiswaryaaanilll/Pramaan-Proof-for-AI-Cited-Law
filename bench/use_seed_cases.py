"""Switch the benchmark to the team's seed cases:  python bench/use_seed_cases.py"""
import json, random, re, shutil
from pathlib import Path

N, HELD = 45, 9
cases = json.loads(Path("data/seed_cases.json").read_text(encoding="utf-8"))
good = [c for c in cases
        if set(range(2, 8)) <= {int(n) for n in re.findall(r"^\s*(\d{1,3})\.\s+\S", c["raw_text"], re.M)}
        and len(c["raw_text"]) < 80_000]
random.seed(27)
random.shuffle(good)

folder = Path("bench/judgments")
shutil.rmtree(folder, ignore_errors=True)
folder.mkdir(parents=True)
picked = []
for i, c in enumerate(good[:N]):
    # first line = the citation exactly as the index knows it
    (folder / f"{c['title']}.txt").write_text(c["citation"] + "\n" + c["raw_text"], encoding="utf-8")
    picked.append({"file": c["title"], "split": "held" if i < HELD else "dev"})
Path("bench/picked.json").write_text(json.dumps(picked, indent=2), encoding="utf-8")

# keep the old 2024 items as a backup and start a clean file
old = Path("bench/items.jsonl")
if old.exists() and not Path("bench/items_2024.jsonl").exists():
    old.rename("bench/items_2024.jsonl")
old.write_text("", encoding="utf-8")
for name in ("bench/drafts.jsonl", "bench/reviewed.txt"):
    Path(name).unlink(missing_ok=True)
print(f"{len(cases)} seed cases, {len(good)} usable, picked {len(picked)}")
