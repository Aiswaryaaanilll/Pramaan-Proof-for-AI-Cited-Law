"""Score model/verifier runs against bench/items.jsonl and write results/leaderboard.json.

Usage:
    python bench/score.py
    python bench/score.py --split dev
"""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

Z_95 = 1.96
ROOT = Path(__file__).resolve().parents[1]
SPLIT_NAMES = {"dev": "development", "held": "final test"}


def wilson_ci(k: int, n: int) -> dict:
    """Return proportion and 95% Wilson score confidence interval."""
    if n == 0:
        return {"rate": 0.0, "ci_95": [0.0, 0.0], "k": 0, "n": 0}
    p = k / n
    denom = 1.0 + Z_95**2 / n
    center = (p + Z_95**2 / (2.0 * n)) / denom
    half = (Z_95 * math.sqrt((p * (1.0 - p) + Z_95**2 / (4.0 * n)) / n)) / denom
    return {
        "rate": round(p, 4),
        "ci_95": [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)],
        "k": k,
        "n": n,
    }


def score_file(path: Path, items_by_id: dict[str, dict], split: str | None) -> dict | None:
    """Score one results/<system>.jsonl file against gold items."""
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    paired = []
    for r in rows:
        gold = items_by_id.get(r.get("item_id", ""))
        if gold is None:
            continue
        if split and gold.get("split") != split:
            continue
        paired.append((r, gold))
    if not paired:
        return None

    first = paired[0][0]
    total = len(paired)
    exact = sum(1 for r, g in paired if r.get("verdict") == g["gold_verdict"])

    attacks = [(r, g) for r, g in paired if g["gold_verdict"] != "VERIFIED"]
    caught = sum(1 for r, g in attacks if r.get("verdict") == g["gold_verdict"])

    flagged = [(r, g) for r, g in paired if r.get("verdict") in ("MISATTRIBUTED", "NOT_FOUND")]
    true_flagged = sum(1 for r, g in flagged if r.get("verdict") == g["gold_verdict"])

    valid = [(r, g) for r, g in paired if g["gold_verdict"] == "VERIFIED"]
    false_alarms = sum(1 for r, g in valid if r.get("verdict") in ("MISATTRIBUTED", "NOT_FOUND"))

    abstentions = sum(1 for r, _ in paired if r.get("verdict") == "CANNOT_VERIFY")

    by_attack = defaultdict(lambda: [0, 0])
    for r, g in paired:
        at = g["attack_type"]
        by_attack[at][1] += 1
        if r.get("verdict") == g["gold_verdict"]:
            by_attack[at][0] += 1

    return {
        "system": first.get("system", path.stem),
        "split": "+".join(sorted({g.get("split", "") for _, g in paired})),
        "model": first.get("model", ""),
        "prompt_version": first.get("prompt_version", ""),
        "scored_items": total,
        "accuracy": wilson_ci(exact, total),
        "catch_rate": wilson_ci(caught, len(attacks)),
        "precision": wilson_ci(true_flagged, len(flagged)),
        "false_alarm_rate": wilson_ci(false_alarms, len(valid)),
        "abstention_rate": wilson_ci(abstentions, total),
        "by_attack": {
            at: {"k": k, "n": n, "rate": round(k / n, 4) if n else 0.0}
            for at, (k, n) in sorted(by_attack.items())
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Score Pramaan benchmark runs.")
    parser.add_argument("--split", choices=["dev", "held"], default=None, help="Optional split filter")
    args = parser.parse_args()

    items_path = ROOT / "bench" / "items.jsonl"
    items = [json.loads(l) for l in items_path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    items_by_id = {it["item_id"]: it for it in items}

    results_dir = ROOT / "results"
    board = []
    for p in sorted(results_dir.glob("*.jsonl")):
        entry = score_file(p, items_by_id, args.split)
        if entry is not None:
            board.append(entry)

    # Development and final test scores come from different items, so they are listed separately.
    board.sort(key=lambda e: (e["split"] != "dev", -e["catch_rate"]["rate"], -e["accuracy"]["rate"]))
    out_path = results_dir / "leaderboard.json"
    out_path.write_text(json.dumps(board, indent=2), encoding="utf-8", newline="\n")

    print(f"Scored {len(board)} system(s) -> {out_path}")
    for e in board:
        print(
            f"  {e['system']} ({SPLIT_NAMES.get(e['split'], e['split'])}): n={e['scored_items']} "
            f"acc={e['accuracy']['rate']:.1%} "
            f"catch={e['catch_rate']['rate']:.1%} "
            f"prec={e['precision']['rate']:.1%} "
            f"fa={e['false_alarm_rate']['rate']:.1%} "
            f"abst={e['abstention_rate']['rate']:.1%}"
        )


if __name__ == "__main__":
    main()
