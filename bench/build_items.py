"""Validate drafts in bench/drafts.jsonl and build the 300-item bench/items.jsonl.

Usage:
    python bench/build_items.py
"""
import collections
import json
import re
from pathlib import Path

TARGET = {
    "none": 100,
    "overstated": 40,
    "wrong_para": 40,
    "counsel_as_holding": 40,
    "wrong_case": 40,
    "invented_case": 40,
}

EXPECTED_VERDICT = {
    "none": "VERIFIED",
    "invented_case": "NOT_FOUND",
    "wrong_case": "MISATTRIBUTED",
    "wrong_para": "MISATTRIBUTED",
    "overstated": "MISATTRIBUTED",
    "counsel_as_holding": "MISATTRIBUTED",
}


def load_judgments() -> dict[str, set[int]]:
    """Map judgment citation -> set of valid integer paragraph numbers."""
    judgments: dict[str, set[int]] = {}
    for p in Path("bench/judgments").glob("*.txt"):
        text = p.read_text(encoding="utf-8")
        lines = text.splitlines()
        if not lines:
            continue
        cite = lines[0].strip()
        paras = {int(n) for n in re.findall(r"^\s*(\d{1,3})\.\s+\S", text, re.M)}
        judgments[cite] = paras
    return judgments


def main() -> None:
    judgments = load_judgments()
    all_seed_cites = {
        c["citation"].strip()
        for c in json.loads(Path("data/seed_cases.json").read_text(encoding="utf-8"))
    }
    drafts = [
        json.loads(l)
        for l in Path("bench/drafts.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]

    seen: set[tuple[str, str]] = set()
    by_type: dict[str, list[dict]] = collections.defaultdict(list)
    rejected = 0

    for d in drafts:
        at = d.get("attack_type")
        if at not in TARGET:
            rejected += 1
            continue
        if d.get("gold_verdict") != EXPECTED_VERDICT[at]:
            rejected += 1
            continue
        claim = (d.get("claim") or "").strip()
        citation = (d.get("citation") or "").strip()
        if not claim or ", para " not in citation:
            rejected += 1
            continue

        cite_part, para_part = citation.rsplit(", para ", 1)
        cite_part = cite_part.strip()
        if not para_part.isdigit():
            rejected += 1
            continue
        cited_para = int(para_part)
        gold_para = d.get("gold_para")

        if at == "invented_case":
            if cite_part in judgments or cite_part in all_seed_cites:
                rejected += 1
                continue
            gold_para = None
        else:
            if cite_part not in judgments:
                rejected += 1
                continue
            paras = judgments[cite_part]
            if at == "wrong_case":
                gold_para = None
            elif at == "wrong_para":
                if not isinstance(gold_para, int) or gold_para not in paras:
                    rejected += 1
                    continue
                if cited_para == gold_para or cited_para not in paras:
                    # Pick an existing paragraph in the same judgment different from gold_para
                    alt = next((p for p in sorted(paras) if p != gold_para and abs(p - gold_para) <= 3), None)
                    if alt is None:
                        alt = next((p for p in sorted(paras) if p != gold_para), None)
                    if alt is None:
                        rejected += 1
                        continue
                    citation = f"{cite_part}, para {alt}"
            else:
                if not isinstance(gold_para, int) or gold_para not in paras or cited_para != gold_para:
                    rejected += 1
                    continue

        key = (claim, citation)
        if key in seen:
            rejected += 1
            continue
        seen.add(key)

        by_type[at].append({
            "claim": claim,
            "citation": citation,
            "lang": "en",
            "attack_type": at,
            "gold_verdict": EXPECTED_VERDICT[at],
            "gold_para": gold_para,
            "split": d.get("split", "dev"),
        })

    selected: list[dict] = []
    for at, target_n in TARGET.items():
        pool = by_type[at]
        if len(pool) < target_n:
            print(f"WARNING: {at} has only {len(pool)}/{target_n} valid drafts")
        selected.extend(pool[:target_n])

    # Sort deterministically: held first, then dev, keeping item IDs B-0001..B-0300
    selected.sort(key=lambda r: (0 if r["split"] == "held" else 1, r["attack_type"], r["citation"]))
    out_lines = []
    for idx, row in enumerate(selected, start=1):
        rec = {"item_id": f"B-{idx:04d}", **row}
        out_lines.append(json.dumps(rec, ensure_ascii=False))

    out_path = Path("bench/items.jsonl")
    out_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    counts_at = collections.Counter(r["attack_type"] for r in selected)
    counts_split = collections.Counter(r["split"] for r in selected)
    print(f"Valid drafts: {sum(len(v) for v in by_type.values())}, rejected: {rejected}")
    print(f"Wrote {len(selected)} items to {out_path}")
    print("By attack_type:", dict(counts_at))
    print("By split:", dict(counts_split))


if __name__ == "__main__":
    main()
