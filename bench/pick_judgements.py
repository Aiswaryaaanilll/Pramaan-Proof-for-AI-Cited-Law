"""Pick judgments that have numbered paragraphs and save their text.
Run from the repo root:  python bench/pick_judgments.py
"""
import json, random, re
from pathlib import Path
import pymupdf

N, HELD = 15, 3
OUT = Path("bench/judgments")
OUT.mkdir(parents=True, exist_ok=True)

pdfs = sorted(Path("data").rglob("*.pdf"))
random.seed(27)
random.shuffle(pdfs)

picked = []
for pdf in pdfs:
    try:
        with pymupdf.open(pdf) as doc:
            text = "\n".join(page.get_text() for page in doc)
    except Exception as e:
        print("skipped", pdf.name, e)
        continue
    numbers = {int(n) for n in re.findall(r"^\s*(\d{1,3})\.\s+\S", text, re.M)}
    # want paragraphs 1-10 present, a headnote, and a manageable length
    if set(range(1, 11)) <= numbers and "headnote" in text.lower() and len(text) < 80_000:
        split = "held" if len(picked) < HELD else "dev"
        (OUT / f"{pdf.stem}.txt").write_text(text, encoding="utf-8")
        picked.append({"file": pdf.stem, "split": split})
        if len(picked) == N:
            break

Path("bench/picked.json").write_text(json.dumps(picked, indent=2), encoding="utf-8")
print(f"found {len(pdfs)} PDFs, picked {len(picked)}")