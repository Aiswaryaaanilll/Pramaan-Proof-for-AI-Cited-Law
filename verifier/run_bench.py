"""Run Pramaan on the benchmark and write results/pramaan.jsonl.

python -m verifier.run_bench [--split held] [--try 12]

--try runs a few items spread over the attack types and writes no results file.
The held items are for one final run, after the prompts are frozen.
Saved replies are reused, so a run that stops can simply be started again.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from .config import CONFIG, ROOT
from .llm import LLMError
from .schemas import Item
from .verify import verify_with_raw

SYSTEM = "pramaan"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "held"], default="dev")
    parser.add_argument("--try", type=int, dest="sample")
    args = parser.parse_args()

    text = (ROOT / "bench" / "items.jsonl").read_text(encoding="utf-8-sig")
    items = [Item.model_validate_json(line) for line in text.splitlines() if line.strip()]
    items = [item for item in items if item.split == args.split]
    if args.sample:
        items = sorted(items, key=lambda i: (i.attack_type, i.item_id))[:: len(items) // args.sample]

    out_of_quota = Event()

    def run(item: Item):
        if out_of_quota.is_set():
            return None
        try:
            return verify_with_raw(item.claim, item.citation, item.lang)
        except LLMError as error:
            if "PerDay" in str(error) or "per day" in str(error):
                out_of_quota.set()
            print(f"{item.item_id}: {str(error)[:200]}", file=sys.stderr, flush=True)
            return None

    lines, right = [], 0
    with ThreadPoolExecutor(3) as pool:
        for done, (item, outcome) in enumerate(zip(items, pool.map(run, items)), 1):
            if done % 25 == 0:
                print(f"{done}/{len(items)}", flush=True)
            if outcome is None:
                continue
            verdict, raw = outcome
            right += verdict.verdict == item.gold_verdict
            if args.sample:
                print(f"{item.attack_type:19}{item.gold_verdict:14} got {verdict.verdict}", flush=True)
            lines.append({
                "item_id": item.item_id, "system": SYSTEM, "model": CONFIG["model"],
                "prompt_version": CONFIG["prompt_version"], "raw_output": raw,
                "verdict": verdict.verdict,
            })

    print(f"{right} of {len(lines)} match the expected verdict")
    missing = len(items) - len(lines)
    if missing:
        sys.exit(f"{missing} got no answer, so nothing was written. Run again to finish.")
    if not args.sample:
        name = SYSTEM if args.split == "dev" else f"{SYSTEM}_held"
        path = ROOT / "results" / f"{name}.jsonl"
        rows = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        path.write_text(rows, encoding="utf-8", newline="\n")
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
