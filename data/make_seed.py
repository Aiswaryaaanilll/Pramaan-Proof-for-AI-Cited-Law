import json, pathlib, re
raw_dir = pathlib.Path("data/raw_pdfs")
cases = []
for i, txt_path in enumerate(sorted(raw_dir.glob("*.txt")), start=1):
    text = txt_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text: continue
    insc = re.search(r"\b(19\d\d|20\d\d)\s+INSC\s+\d+", text)
    scr = re.search(r"\[\d{4}\]\s+\d+\s+S\.C\.R\.\s+\d+", text)
    prefix_year = re.match(r"^(19\d\d|20\d\d)_", txt_path.stem)
    if insc:
        year, citation = int(insc.group(1)), insc.group(0)
    elif prefix_year:
        year = int(prefix_year.group(1))
        citation = scr.group(0) if scr else txt_path.stem
    else:
        year, citation = 2026, txt_path.stem
    cases.append({"case_id": f"sc_{i:03d}", "title": txt_path.stem, "citation": citation, "aliases": [scr.group(0)] if scr else [], "year": year, "raw_text": text})
pathlib.Path("data/seed_cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Wrote {len(cases)} cases")
