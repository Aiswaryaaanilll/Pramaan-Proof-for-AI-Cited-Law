# Contracts

Everyone uses these formats. Change this file only when all four of us agree.

## 1. IDs

One format everywhere:

- `case_id = "SC-2022-0457"`
- `para_id = "SC-2022-0457-p12"`
- `item_id = "B-0001"`

Paragraph numbers are integers taken from the judgment's own numbering, not counted by us.

## 2. Fixed word lists

Copy-paste these spellings exactly; don't retype them.

- verdict: `VERIFIED`, `MISATTRIBUTED`, `NOT_FOUND`, `CANNOT_VERIFY`
- attack_type: `none`, `invented_case`, `wrong_case`, `wrong_para`, `overstated`, `counsel_as_holding`
- lang: `en`, `hi`
- split: `dev`, `held`

## 3. The three records

Paragraph:

```json
{"case_id":"SC-2022-0457","title":"A v. B","citation":"(2022) 5 SCC 100","year":2022,"para_no":12,"text":"..."}
```

Item:

```json
{"item_id":"B-0001","claim":"...","citation":"(2022) 5 SCC 100, para 12","lang":"en","attack_type":"wrong_para","gold_verdict":"MISATTRIBUTED","gold_para":14,"split":"dev"}
```

In an Item, the citation ends with the cited paragraph, if there is one: `, para 12`.
Here the claim cites paragraph 12, but the support is in paragraph 14 (`gold_para`).

Verdict:

```json
{"verdict":"MISATTRIBUTED","case_id":"SC-2022-0457","para_no":14,"evidence":"...","reason":"...","quote_ok":true,"speaker":"court","confidence":0.8}
```

## 4. Function signatures

Member 1 to Member 2:

- `lookup(citation: str) -> list[case_id]` (empty list means not found; ignores a `, para 12` ending)
- `search(text: str, case_id: str | None, k: int = 5) -> list[Paragraph]`

Member 2 to everyone:

- `verify(claim: str, citation: str, lang: str = "en") -> Verdict` (the citation may end with `, para 12`)

## 5. API routes (for Member 4)

- `POST /verify` takes `{claim, citation, lang}` and returns a Verdict.
- `GET /leaderboard` returns Member 3's results JSON.

## 6. Files and places

Use JSONL, one record per line, UTF-8, so Hindi survives.

- `data/index.db`: the index
- `bench/items.jsonl`: the items
- `results/<system>.jsonl`: the outputs
- `cache/`: the saved LLM calls
- `prompts/`: the prompts

## 7. Model outputs

Every run line has `item_id, system, model, prompt_version, raw_output, verdict`.
This way Member 3 can score anyone's run with one script.

## 8. Setup

- Python 3.11, one `requirements.txt`.
- API keys only in `.env` (never committed).
- Model names in `config.yaml`.
- Each person works on their own branch and merges to `main` daily. Nobody pushes directly to `main`.
