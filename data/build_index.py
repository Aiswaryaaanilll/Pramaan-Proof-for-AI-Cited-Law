import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retriever import _normalize_citation

SCHEMA_SQL = """
DROP TABLE IF EXISTS paragraphs;
DROP TABLE IF EXISTS citations;
DROP TABLE IF EXISTS paragraphs_fts;

CREATE TABLE paragraphs (
    case_id TEXT NOT NULL,
    title TEXT NOT NULL,
    citation TEXT NOT NULL,
    year INTEGER NOT NULL,
    para_no INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (case_id, para_no)
);

CREATE TABLE citations (
    case_id TEXT NOT NULL,
    citation TEXT NOT NULL,
    norm_citation TEXT NOT NULL
);

CREATE INDEX idx_citations_norm ON citations(norm_citation);

CREATE VIRTUAL TABLE paragraphs_fts USING fts5(
    text,
    content='paragraphs',
    content_rowid='rowid',
    tokenize='unicode61'
);

CREATE TRIGGER paragraphs_ai AFTER INSERT ON paragraphs BEGIN
    INSERT INTO paragraphs_fts(rowid, text) VALUES (new.rowid, new.text);
END;

CREATE TRIGGER paragraphs_ad AFTER DELETE ON paragraphs BEGIN
    INSERT INTO paragraphs_fts(paragraphs_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
END;

CREATE TRIGGER paragraphs_au AFTER UPDATE ON paragraphs BEGIN
    INSERT INTO paragraphs_fts(paragraphs_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
    INSERT INTO paragraphs_fts(rowid, text) VALUES (new.rowid, new.text);
END;
"""


def strip_headnotes(raw_text: str) -> str:
    markers = [
        r"\n\s*(?:JUDGMENT|ORDER|J U D G M E N T)\s*\n",
        r"\n\s*1\.\s+[A-Z]",
    ]
    for pat in markers:
        m = re.search(pat, raw_text)
        if m and m.start() > 0:
            return raw_text[m.start() :]
    return raw_text


def split_paragraphs(text: str) -> list[tuple[int, str]]:
    chunks = re.split(r"\n(?=\s*(\d{1,3})[\.\)]\s+)", text.strip())
    out: list[tuple[int, str]] = []
    i = 1
    while i + 1 < len(chunks):
        para_no = int(chunks[i])
        body = re.sub(r"\s+", " ", chunks[i + 1]).strip()
        if body:
            out.append((para_no, body))
        i += 2
    return out


def scr_citation(source_file: str) -> str | None:
    """2022_10_102_126_EN.txt -> [2022] 10 S.C.R. 102"""
    m = re.match(r"(\d{4})_(\d+)_(\d+)_\d+_", source_file)
    return f"[{m[1]}] {m[2]} S.C.R. {m[3]}" if m else None


def own_paragraphs(paras: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Keep the judgment's own paragraphs when it quotes others with the same numbers.

    The judgment's own numbers form the longest run counting up (a few may be missing).
    Quoted paragraphs are joined to the paragraph that quotes them, so that text stays searchable.
    """
    if not paras:
        return []
    best: list[float] = []
    previous: list[int] = []
    in_quote = False
    quoted_number = None  # the last number known to belong to a quoted judgment
    for i, (number, text) in enumerate(paras):
        in_numbered_quote = quoted_number is not None and number == quoted_number + 1
        quoted = in_quote or in_numbered_quote
        follows_last = i > 0 and paras[i - 1][0] == number - 1
        score, prev = 0.0, -1
        for j in range(i):
            step = number - paras[j][0]
            if 1 <= step <= 4:
                link = best[j] - (step - 1) * 0.5
                if follows_last and j != i - 1:
                    link -= 0.5  # it continues the quoted paragraph just before it
                if link > score:
                    score, prev = link, j
        # A quoted paragraph or a row of a compensation table counts for less.
        best.append(score + (0.5 if quoted or "/-" in text[:80] else 1))
        previous.append(prev)
        if "“" in text or "”" in text:
            in_quote = text.rfind("“") > text.rfind("”")
        opening = re.findall(r"“\s*(\d{1,3})[.)]\s", text)  # a quote that starts with its own number
        closed = text.count("”") > text.count("“")
        quoted_number = int(opening[-1]) if opening else number if in_numbered_quote and not closed else None

    i = max(range(len(paras)), key=best.__getitem__)
    own = set()
    while i >= 0:
        own.add(i)
        i = previous[i]

    out: list[tuple[int, str]] = []
    for i, (number, text) in enumerate(paras):
        if i in own:
            out.append((number, text))
        elif out:
            out[-1] = (out[-1][0], f"{out[-1][1]} {number}. {text}")
    return out


def build_db(seed_json: Path, db_path: Path) -> None:
    cases = json.loads(seed_json.read_text(encoding="utf-8"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    # Set here, once. Otherwise several threads try to switch it on first use: "database is locked".
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA_SQL)

    for case in cases:
        case_id = case["case_id"]
        title = case["title"]
        year = int(case["year"])
        names = [case["citation"], *case.get("aliases", [])]
        scr = scr_citation(case.get("source_file", ""))
        if scr:
            # Some cases have only the file name as their citation.
            names = [n for n in names if n != Path(case["source_file"]).stem] + [scr]
        aliases = list(dict.fromkeys(names))

        for cit in aliases:
            conn.execute(
                "INSERT INTO citations (case_id, citation, norm_citation) VALUES (?, ?, ?)",
                (case_id, cit, _normalize_citation(cit)),
            )

        paras = case.get("paragraphs")
        if paras is None:
            cleaned = strip_headnotes(case["raw_text"])
            paras = [{"para_no": p, "text": t} for p, t in split_paragraphs(cleaned)]

        for para_no, text in own_paragraphs([(int(p["para_no"]), p["text"].strip()) for p in paras]):
            conn.execute(
                """
                INSERT INTO paragraphs (case_id, title, citation, year, para_no, text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (case_id, title, aliases[0], year, para_no, text),
            )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=Path, default=Path("data/seed_cases.json"))
    ap.add_argument("--out", type=Path, default=Path("data/index.db"))
    args = ap.parse_args()
    build_db(args.seed, args.out)
