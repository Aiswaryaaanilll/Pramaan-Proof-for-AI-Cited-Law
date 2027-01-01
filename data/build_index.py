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
    seen: set[int] = set()
    i = 1
    while i + 1 < len(chunks):
        para_no = int(chunks[i])
        body = re.sub(r"\s+", " ", chunks[i + 1]).strip()
        if para_no not in seen and body:
            seen.add(para_no)
            out.append((para_no, body))
        i += 2
    return out


def build_db(seed_json: Path, db_path: Path) -> None:
    cases = json.loads(seed_json.read_text(encoding="utf-8"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA_SQL)

    for case in cases:
        case_id = case["case_id"]
        title = case["title"]
        year = int(case["year"])
        aliases = list(dict.fromkeys([case["citation"], *case.get("aliases", [])]))

        for cit in aliases:
            conn.execute(
                "INSERT INTO citations (case_id, citation, norm_citation) VALUES (?, ?, ?)",
                (case_id, cit, _normalize_citation(cit)),
            )

        paras = case.get("paragraphs")
        if paras is None:
            cleaned = strip_headnotes(case["raw_text"])
            paras = [{"para_no": p, "text": t} for p, t in split_paragraphs(cleaned)]

        seen_paras: set[int] = set()
        for p in paras:
            para_no = int(p["para_no"])
            if para_no in seen_paras:
                continue
            seen_paras.add(para_no)
            conn.execute(
                """
                INSERT INTO paragraphs (case_id, title, citation, year, para_no, text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (case_id, title, aliases[0], year, para_no, p["text"].strip()),
            )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=Path, default=Path("data/seed_cases.json"))
    ap.add_argument("--out", type=Path, default=Path("data/index.db"))
    args = ap.parse_args()
    build_db(args.seed, args.out)