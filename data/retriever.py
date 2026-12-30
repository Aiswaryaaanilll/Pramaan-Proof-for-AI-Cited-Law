import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "index.db"

_PARA_SUFFIX_RE = re.compile(
    r"(?:,?\s*(?:para(?:graph)?\.?|¶|at\s+para(?:graph)?\.?)\s*\d+\s*)$",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"[\w]+", re.UNICODE)


def _normalize_citation(citation: str) -> str:
    cleaned = _PARA_SUFFIX_RE.sub("", (citation or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;")
    return cleaned.lower()


def _escape_fts5_query(text: str) -> str:
    tokens = _TOKEN_RE.findall(text or "")
    if not tokens:
        return ""
    return " OR ".join(f'"{t.replace(chr(34), chr(34) * 2)}"' for t in tokens[:24])


class Retriever:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = str(db_path)
        self._local = threading.local()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            self._local.conn = conn
        return conn

    def lookup(self, citation: str) -> list[str]:
        norm = _normalize_citation(citation)
        if not norm:
            return []
        conn = self._conn()
        rows = conn.execute(
            """
            SELECT DISTINCT case_id
            FROM citations
            WHERE norm_citation = ?
               OR lower(citation) = ?
            ORDER BY case_id
            """,
            (norm, norm),
        ).fetchall()
        if rows:
            return [r["case_id"] for r in rows]

        rows = conn.execute(
            """
            SELECT DISTINCT case_id
            FROM paragraphs
            WHERE lower(citation) = ?
            ORDER BY case_id
            """,
            (norm,),
        ).fetchall()
        return [r["case_id"] for r in rows]

    def search(self, text: str, case_id: str | None = None, k: int = 5) -> list[dict[str, Any]]:
        if k <= 0 or not (text or "").strip():
            return []
        conn = self._conn()
        fts_query = _escape_fts5_query(text)
        results: list[dict[str, Any]] = []

        if fts_query:
            try:
                if case_id:
                    rows = conn.execute(
                        """
                        SELECT p.case_id, p.title, p.citation, p.year, p.para_no, p.text,
                               bm25(paragraphs_fts) AS score
                        FROM paragraphs_fts
                        JOIN paragraphs p ON p.rowid = paragraphs_fts.rowid
                        WHERE paragraphs_fts MATCH ? AND p.case_id = ?
                        ORDER BY score
                        LIMIT ?
                        """,
                        (fts_query, case_id, k),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT p.case_id, p.title, p.citation, p.year, p.para_no, p.text,
                               bm25(paragraphs_fts) AS score
                        FROM paragraphs_fts
                        JOIN paragraphs p ON p.rowid = paragraphs_fts.rowid
                        WHERE paragraphs_fts MATCH ?
                        ORDER BY score
                        LIMIT ?
                        """,
                        (fts_query, k),
                    ).fetchall()
                results = [dict(r) for r in rows]
            except sqlite3.Error:
                results = []

        if not results:
            like_pat = f"%{text.strip()[:80]}%"
            if case_id:
                rows = conn.execute(
                    """
                    SELECT case_id, title, citation, year, para_no, text, 0.0 AS score
                    FROM paragraphs
                    WHERE case_id = ? AND text LIKE ?
                    ORDER BY para_no
                    LIMIT ?
                    """,
                    (case_id, like_pat, k),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT case_id, title, citation, year, para_no, text, 0.0 AS score
                    FROM paragraphs
                    WHERE text LIKE ?
                    ORDER BY case_id, para_no
                    LIMIT ?
                    """,
                    (like_pat, k),
                ).fetchall()
            results = [dict(r) for r in rows]

        return results

    def get_para(self, case_id: str, para_no: int) -> dict[str, Any] | None:
        conn = self._conn()
        row = conn.execute(
            """
            SELECT case_id, title, citation, year, para_no, text
            FROM paragraphs
            WHERE case_id = ? AND para_no = ?
            """,
            (case_id, para_no),
        ).fetchone()
        return dict(row) if row else None


_DEFAULT_RETRIEVER = Retriever()


def lookup(citation: str) -> list[str]:
    return _DEFAULT_RETRIEVER.lookup(citation)


def search(text: str, case_id: str | None = None, k: int = 5) -> list[dict[str, Any]]:
    return _DEFAULT_RETRIEVER.search(text, case_id=case_id, k=k)


def get_para(case_id: str, para_no: int) -> dict[str, Any] | None:
    return _DEFAULT_RETRIEVER.get_para(case_id, para_no)