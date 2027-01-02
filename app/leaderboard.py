"""Score every results/<system>.jsonl against bench/items.jsonl.

Counts the same way as bench/score.py: a bad citation is caught only if it gets the exact verdict expected.
"""
import json
from math import sqrt
from pathlib import Path

from verifier.config import ROOT
from verifier.schemas import Item

ATTACKS = ["invented_case", "wrong_case", "wrong_para", "overstated", "counsel_as_holding"]
FLAGS = {"MISATTRIBUTED", "NOT_FOUND"}


def leaderboard(root: Path = ROOT) -> dict:
    items = {i.item_id: i for i in map(Item.model_validate, read_lines(root / "bench" / "items.jsonl"))}
    systems = []
    for path in sorted((root / "results").glob("*.jsonl")):
        # If an item was run twice, the last answer counts, so no item is counted twice.
        answers = {line["item_id"]: line for line in read_lines(path)}
        pairs = [(items[k], line["verdict"]) for k, line in answers.items() if k in items]
        if not pairs:
            continue
        last = next(reversed(answers.values()))
        systems.append(
            {
                "system": last["system"],
                "model": last["model"],
                "split": "+".join(sorted({i.split for i, _ in pairs})),
                "scores": {
                    "all": _score(pairs),
                    "en": _score([p for p in pairs if p[0].lang == "en"]),
                    "hi": _score([p for p in pairs if p[0].lang == "hi"]),
                },
            }
        )
    systems.sort(key=lambda s: s["split"] != "dev")  # the final test uses other items, so it goes last
    return {"items": len(items), "attacks": ATTACKS, "systems": systems}


def _score(pairs: list[tuple[Item, str]]) -> dict:
    attacks = [(i, v) for i, v in pairs if i.attack_type != "none"]
    flags = sum(v in FLAGS for _, v in pairs)
    correct = [v for i, v in pairs if i.attack_type == "none"]
    caught = sum(v == i.gold_verdict for i, v in attacks)
    alarms = sum(v in FLAGS for v in correct)
    return {
        "items": len(pairs),
        "catch": rate(caught, len(attacks)),
        "precision": rate(caught, flags),
        "false_alarm": rate(alarms, len(correct)),
        "abstain": rate(sum(v == "CANNOT_VERIFY" for _, v in pairs), len(pairs)),
        # "Broken" means the system approved a bad citation. Abstaining is not a break.
        "broken": {
            kind: rate(
                sum(i.attack_type == kind and v == "VERIFIED" for i, v in attacks),
                sum(i.attack_type == kind for i, _ in attacks),
            )
            for kind in ATTACKS
        },
    }


def rate(hits: int, total: int) -> dict | None:
    """A share with its 95% Wilson range, or None if there was nothing to count."""
    if not total:
        return None
    z = 1.96
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return {
        "hits": hits,
        "total": total,
        "rate": p,
        "low": max(0.0, centre - half),
        "high": min(1.0, centre + half),
    }


def read_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8-sig")
    return [json.loads(line) for line in text.splitlines() if line.strip()]
