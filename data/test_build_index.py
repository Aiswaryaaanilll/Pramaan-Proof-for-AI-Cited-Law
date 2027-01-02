import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_index import build_db, own_paragraphs, scr_citation
from retriever import Retriever


def test_quoted_paragraphs_do_not_replace_the_real_ones():
    paras = [
        (11, "The High Court held as under: “12. The clause covers all disputes."),
        (13, "The second dispute is about the extension.”"),
        (12, "The appellant then came to this Court."),
        (13, "The Public Premises Act does not bar arbitration."),
        (14, "The appeal is dismissed."),
    ]
    own = dict(own_paragraphs(paras))
    assert list(own) == [11, 12, 13, 14]
    assert own[13].startswith("The Public Premises Act")
    assert "extension" in own[11]  # the quoted text stays with the paragraph that quotes it


def test_table_rows_are_not_paragraphs():
    paras = [
        (1, "The appellant was injured."),
        (2, "The Tribunal awarded:"),
        (1, "Pain and suffering 50,000/-"),
        (2, "Medical expenses 1,20,404/-"),
        (3, "Loss of amenities 75,000/-"),
        (3, "The High Court reduced the award."),
        (4, "We have heard counsel."),
    ]
    assert dict(own_paragraphs(paras))[3] == "The High Court reduced the award."


def test_a_missing_number_does_not_end_the_judgment():
    assert [n for n, _ in own_paragraphs([(1, "a"), (2, "b"), (4, "d"), (5, "e")])] == [1, 2, 4, 5]
    assert own_paragraphs([]) == []


def test_scr_citation_comes_from_the_file_name(tmp_path):
    assert scr_citation("2022_10_102_126_EN.txt") == "[2022] 10 S.C.R. 102"
    assert scr_citation("notes.txt") is None
    case = {"case_id": "x", "title": "2022_10_102_126_EN", "citation": "2022_10_102_126_EN", "year": 2022,
            "source_file": "2022_10_102_126_EN.txt", "paragraphs": [{"para_no": 1, "text": "The appeal is allowed."}]}
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps([case]), encoding="utf-8")
    build_db(seed, tmp_path / "index.db")
    index = Retriever(tmp_path / "index.db")
    assert index.lookup("[2022] 10 S.C.R. 102, para 1") == ["x"]
    assert index.get_para("x", 1)["citation"] == "[2022] 10 S.C.R. 102"
    index._conn().close()


def test_a_new_index_is_ready_for_several_threads(tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text("[]", encoding="utf-8")
    build_db(seed, tmp_path / "index.db")
    conn = sqlite3.connect(tmp_path / "index.db")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    conn.close()
