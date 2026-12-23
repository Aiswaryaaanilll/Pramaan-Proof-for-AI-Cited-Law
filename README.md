# Pramaan: Proof for AI-Cited Law

Pramaan crash-tests AI on Indian case law in English and Hindi, publishes where it breaks,
and shows a verifier that fixes it.

Read [CONTRACTS.md](CONTRACTS.md) before writing code. It sets the IDs, record formats,
functions and API that we all share.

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

Still to add at the top: `reproduce.py` (Member 1), `requirements.txt` and `config.yaml`.

## Setup

Python 3.11. Once `requirements.txt` exists:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

API keys go only in `.env`, which is never committed. Model names go in `config.yaml`.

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

## Key dates

| Date | Milestone |
|---|---|
| 28 Dec | Prompts frozen; held-out run, once |
| 29 Dec | Build complete |
| 30 Dec | Code freeze; record the video |
| 2 Jan | Submit (window closes 3 Jan) |

## Credits

- [NyayaCheck](https://github.com/sridhar24nathan/nyayacheck), earlier work on checking Supreme Court citations against claims
- [Indian Supreme Court judgments dataset](https://github.com/vanga/indian-supreme-court-judgments)
