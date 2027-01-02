import json
import pathlib
import re

raw = pathlib.Path(r"C:\Users\shrad\data\raw_pdfs")
out = pathlib.Path("data/seed_cases.json")


def clean_name(text: str, fallback: str) -> str:
    head = re.sub(r"\s+", " ", text[:1500]).strip()
    m = re.search(
        r"([A-Z][A-Za-z0-9\s.,&()' -]{2,80}\s+(?:v\.?|vs\.?)\s+[A-Z][A-Za-z0-9\s.,&()' -]{2,80})",
        head,
    )
    return m.group(1).strip(" .,-:") if m else fallback


def strip_headnote(text: str) -> str:
    m = re.search(
        r"\b(?:J\s*U\s*D\s*G\s*M\s*E\s*N\s*T|O\s*R\s*D\s*E\s*R)\b", text
    )
    return text[m.end() :] if m else text


def split_native_paras(body: str) -> list[dict]:
    parts = re.split(r"(?m)^\s*(\d{1,3})\.\s+", body)
    paras = []
    for i in range(1, len(parts) - 1, 2):
        pno = int(parts[i])
        ptxt = re.sub(r"\s+", " ", parts[i + 1]).strip()
        if pno > 0 and len(ptxt) >= 20:
            paras.append({"para_no": pno, "text": ptxt})
    return paras


cases = []
for idx, txt_path in enumerate(sorted(raw.glob("*.txt")), 1):
    text = txt_path.read_text(encoding="utf-8", errors="replace")
    m_yr = re.match(r"^(202\d)_", txt_path.name)
    year = int(m_yr.group(1)) if m_yr else 0
    m_cit = re.search(r"(202\d\s+INSC\s+\d+)", text[:3000])
    citation = m_cit.group(1) if m_cit else txt_path.stem
    case_name = clean_name(text, txt_path.stem)
    paras = split_native_paras(strip_headnote(text))
    if not paras:
        continue
    cases.append({
        "case_id": f"sc_{idx:03d}",
        "case_name": case_name,
        "citation": citation,
        "year": year,
        "source_file": txt_path.name,
        "paragraphs": paras,
    })

out.write_text(json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Wrote {len(cases)} clean cases to {out}")