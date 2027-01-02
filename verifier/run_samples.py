"""Run the sample claims and compare with the expected verdicts.

python -m verifier.run_samples [--split held | --only T-0007,T-0009] [--model gemini-3.8-flash]

The "held" claims are kept aside: run them only once the prompt is final.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from . import retrieval, sample_search
from .config import CONFIG, ROOT
from .llm import LLMError
from .schemas import Item
from .verify import verify_with_raw

CLAIMS = ROOT / "verifier" / "samples" / "claims.jsonl"


def load_claims() -> list[Item]:
    lines = CLAIMS.read_text(encoding="utf-8").splitlines()
    return [Item.model_validate_json(line) for line in lines]


def run(item: Item):
    try:
        return verify_with_raw(item.claim, item.citation, item.lang)
    except LLMError as error:
        return error


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # so Hindi prints on Windows
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=CONFIG["model"])
    parser.add_argument("--split", choices=["dev", "held"], default="dev")
    parser.add_argument("--only", type=lambda ids: ids.split(","), help="item_ids, with commas")
    args = parser.parse_args()
    CONFIG["model"] = args.model

    retrieval._source = sample_search  # these claims cite made-up cases
    items = load_claims()
    if args.only:
        items = [item for item in items if item.item_id in args.only]
    else:
        items = [item for item in items if item.split == args.split]
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(run, items))

    right = failed = 0
    for item, outcome in zip(items, results):
        if isinstance(outcome, LLMError):
            failed += 1
            print(f"ERROR {item.item_id} no answer from the model: {outcome}\n")
            continue
        result, raw = outcome
        ok = result.verdict == item.gold_verdict
        if item.gold_para is not None:
            ok = ok and result.para_no == item.gold_para and result.quote_ok
        right += ok
        ai_alone = json.loads(raw)["verdict"] if raw else "not asked"
        print(f"{'ok   ' if ok else 'WRONG'} {item.item_id} {item.attack_type} ({item.lang})")
        print(f"      Claim:    {item.claim}  [{item.citation}]")
        print(f"      Expected: {item.gold_verdict} (para {item.gold_para})   Got: {result.verdict}   AI alone: {ai_alone}")
        print(f"      Para {result.para_no}, {result.speaker}: {result.evidence or '(no quote)'}")
        print(f"      Reason:   {result.reason}\n")
    print(f"{right} of {len(items)} as expected, using {CONFIG['model']}")
    if failed:
        sys.exit(f"{failed} got no answer. Run again: saved replies are reused.")


if __name__ == "__main__":
    main()
