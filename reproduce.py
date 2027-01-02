"""Reproduce our scores from the saved AI answers. No API key needed.

    python reproduce.py

This checks the files, builds the index, reruns Pramaan on the development and final test
items, and scores every system. The flags run single steps instead.
"""
import argparse
import json
import pathlib
import sqlite3
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent

REQUIRED_PATHS = [
    "config.yaml",
    "requirements.txt",
    "data/build_index.py",
    "data/make_seed.py",
    "data/retriever.py",
    "data/seed_cases.json",
    "bench/items.jsonl",
    "bench/judgments",
    "cache",
    "prompts/baseline_v1.txt",
    "results/leaderboard.json",
    "results/pramaan.jsonl",
    "results/pramaan_held.jsonl",
    "verifier/run_bench.py",
    "verifier/verify.py",
]


def run(cmd: list[str]) -> None:
    print(">>", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def cross_check() -> None:
    missing = [p for p in REQUIRED_PATHS if not (ROOT / p).exists()]
    if missing:
        raise FileNotFoundError("Missing required repo paths: " + ", ".join(missing))

    seed_data = json.loads((ROOT / "data/seed_cases.json").read_text(encoding="utf-8"))
    seed_rows = seed_data if isinstance(seed_data, list) else seed_data.get("cases", [])
    if not isinstance(seed_rows, list) or not seed_rows:
        raise RuntimeError("data/seed_cases.json has no case records.")

    bench_items = [
        json.loads(line)
        for line in (ROOT / "bench/items.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not bench_items:
        raise RuntimeError("bench/items.jsonl is empty.")

    item_ids = [it.get("item_id") for it in bench_items if isinstance(it, dict)]
    if any(not x for x in item_ids):
        raise RuntimeError("One or more bench/items.jsonl rows are missing item_id.")
    unique_ids = set(item_ids)
    if len(unique_ids) != len(item_ids):
        raise RuntimeError(f"Duplicate item_id values found: {len(item_ids) - len(unique_ids)}")

    missing_citation = [it.get("item_id") for it in bench_items if not it.get("citation")]
    if missing_citation:
        raise RuntimeError(f"Items missing citation: {missing_citation[:10]}")

    splits: dict[str, int] = {}
    for it in bench_items:
        sp = str(it.get("split") or "unknown")
        splits[sp] = splits.get(sp, 0) + 1

    judgment_files = list((ROOT / "bench/judgments").glob("*.txt"))
    cache_files = list((ROOT / "cache").glob("*.json"))

    db_path = ROOT / "data/index.db"
    db_summary = "missing"
    if db_path.exists():
        con = sqlite3.connect(db_path)
        try:
            cases = con.execute("SELECT COUNT(DISTINCT case_id) FROM paragraphs").fetchone()[0]
            paras = con.execute("SELECT COUNT(*) FROM paragraphs").fetchone()[0]
            bad_para = con.execute("SELECT COUNT(*) FROM paragraphs WHERE para_no IS NULL OR para_no <= 0").fetchone()[0]
            empty_text = con.execute("SELECT COUNT(*) FROM paragraphs WHERE length(trim(text)) < 15").fetchone()[0]
            db_summary = f"cases={cases}, paras={paras}, bad_para={bad_para}, empty_text={empty_text}"
        finally:
            con.close()

    print(f"[check] seed_rows={len(seed_rows)} | bench_items={len(bench_items)} | unique_item_ids={len(unique_ids)} | splits={splits}")
    print(f"[check] judgment_txts={len(judgment_files)} | cache_jsons={len(cache_files)} | index.db=({db_summary})")
    print("[check] OK: all cross-checks passed.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reproduce Pramaan's scores from saved AI answers. With no step flags, runs every step."
    )
    parser.add_argument("--check-only", action="store_true", help="Run cross-checks and exit")
    parser.add_argument("--install", action="store_true", help="Install dependencies from requirements.txt")
    parser.add_argument("--rebuild-index", action="store_true", help="Rebuild data/index.db from data/seed_cases.json")
    parser.add_argument("--run-dev", action="store_true", help="Run verifier.run_bench --split dev")
    parser.add_argument("--run-held", action="store_true", help="Run verifier.run_bench --split held")
    parser.add_argument("--score", action="store_true", help="Score every system and write results/leaderboard.json")
    parser.add_argument("--try-sample", metavar="SAMPLE", help="Run verifier.run_bench --try SAMPLE")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing")
    args = parser.parse_args()

    cross_check()
    if args.check_only:
        return

    if not any([args.install, args.rebuild_index, args.run_dev, args.run_held, args.score, args.try_sample]):
        args.rebuild_index = args.run_dev = args.run_held = args.score = True

    py = sys.executable
    commands: list[list[str]] = []
    if args.install:
        commands.append([py, "-m", "pip", "install", "-r", "requirements.txt"])
    if args.rebuild_index:
        commands.append([py, "data/build_index.py", "--seed", "data/seed_cases.json", "--out", "data/index.db"])
    if args.run_dev:
        commands.append([py, "-m", "verifier.run_bench", "--split", "dev"])
    if args.run_held:
        commands.append([py, "-m", "verifier.run_bench", "--split", "held"])
    if args.score:
        commands.append([py, "bench/score.py"])
    if args.try_sample:
        commands.append([py, "-m", "verifier.run_bench", "--try", args.try_sample])

    for cmd in commands:
        if args.dry_run:
            print("[dry-run]", " ".join(cmd))
        else:
            run(cmd)


if __name__ == "__main__":
    main()
