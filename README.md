# Pramaan: Proof for AI-Cited Law

Pramaan checks whether the Supreme Court of India judgments cited in AI-written text really say
what the text claims. It also crash-tests AI models on citations we broke on purpose, and
publishes where they fail.

## Results

300 citations with known answers: 107 correct and 193 broken on purpose, in five ways.

**Development items (231).** We improved Pramaan using these, so its score here is probably a little high.

| System | Exactly right | Bad citations caught | Correct citations wrongly flagged |
|---|---|---|---|
| **Pramaan** | **97.0%** (94–99%) | **98.7%** (95–100%) | 3.7% (1–10%) |
| Gemini 3.5 Flash-Lite, given the judgment text | 77.1% (71–82%) | 64.4% (56–72%) | **0%** (0–4%) |
| Gemini 3.5 Flash-Lite alone | 38.5% (32–45%) | 30.9% (24–39%) | 26.8% (18–37%) |

**Final test (69 held-back items, one run with everything frozen).** Pramaan got 69 of 69 exactly
right (95–100%). The Gemini baselines were not run on these items.

Brackets show 95% ranges. "Caught" means the system gave exactly the verdict expected. Pramaan uses
the same Gemini model as the baselines. Partial GPT-OSS-120B runs are in
[`results/leaderboard.json`](results/leaderboard.json).

**Limits**

- The final test is small: 69 items, all in English. Hindi is supported but not yet benchmarked.
- On the development items Pramaan made 7 mistakes, including approving one false claim.
- While checking the answer key and the index, we looked at some held-back items before the final
  run. That corrected one answer (B-0067); with the old answer the score would be 68 of 69.
- We corrected one development citation (B-0203) after the baselines had run. Leaving it out changes
  no score in the table by more than 0.4 points.
- The index holds 50 judgments. "Not found" means only that a case is not in our index.
- Three of the 50 judgments are only partly indexed: [2022] 9 S.C.R. 785, [2022] 10 S.C.R. 1106 and
  [2023] 10 S.C.R. 1049. Checks on them may be wrong. No benchmark claim uses them.
- This is a research prototype, not legal advice.

## Setup

Python 3.11 or later:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Reproduce the results

```powershell
python reproduce.py
```

This needs no API key, because every AI answer is saved in `cache/`. It builds the index, reruns
Pramaan on both sets and scores every system. Expect `224 of 231`, then `69 of 69`.

## Run the app

Build the index first. `reproduce.py` does this, or run `python data/build_index.py`.

```powershell
python -m uvicorn app.server:app --port 8000
```

Open http://localhost:8000. The built-in example needs no API key. To check your own text, put
`GEMINI_API_KEY=...` in a file called `.env`, which is never committed. Model names go in `config.yaml`.

## How it works

1. Look up the cited case in the index, and fetch the cited paragraph and the most relevant others.
2. Ask the AI whether they support the claim, and for the exact quote.
3. Check in code that the quote is really in the judgment, with no dropped "not" or changed number.
4. Check that the words are the Court's, not counsel's, and that they are in the paragraph cited.

## Folders

| Folder | Owner | What goes here |
|---|---|---|
| [`data/`](data/) | Member 1: Data and retrieval | Judgments, paragraph splitting, the search index, `lookup()` and `search()` |
| [`verifier/`](verifier/) | Member 2: AI verification engine | `verify()`, the LLM calls and the quote check |
| [`prompts/`](prompts/) | Member 2 | Prompts, one file per version |
| [`bench/`](bench/) | Member 3: Break the Machine | Benchmark items and the scoring script |
| [`results/`](results/) | Member 3 | Model outputs and the leaderboard |
| [`app/`](app/) | Member 4: Frontend, Hindi and submission | The web page and the API |
| [`cache/`](cache/) | Everyone | Saved LLM calls, so results can be reproduced without API keys |

[`reproduce.py`](reproduce.py) (Member 1) reruns everything from the saved answers.
Read [CONTRACTS.md](CONTRACTS.md) before writing code. It sets the formats and functions we all share.

## Working with Git

Each person works on their own branch. Nobody pushes directly to `main`.

```powershell
git checkout -b member1-data
git push -u origin member1-data
```

Every day, bring in the latest `main`, then open a pull request on GitHub to merge your work:

```powershell
git pull origin main
git push
```

## Verdicts

| Verdict | When |
|---|---|
| `VERIFIED` | Case found, paragraph found, and it supports the claim; quote matches |
| `MISATTRIBUTED` | Case is real but the paragraph, case or holding is wrong, including overstated holdings and counsel's argument shown as the Court's |
| `NOT_FOUND` | No matching case in our index. This does not prove the case doesn't exist |
| `CANNOT_VERIFY` | Text is unclear, retrieval is weak, or the model is unsure |

## Credits

- [NyayaCheck](https://github.com/sridhar24nathan/nyayacheck), earlier work on checking Supreme Court citations against claims
- [Indian Supreme Court judgments dataset](https://github.com/vanga/indian-supreme-court-judgments)
