# app/ (Member 4: Frontend, Hindi and submission)

One web page with two tabs, **Verify** and **Break the Machine**, and the API behind it.

## Run it

From the top folder, after the setup in the main README:

```powershell
python -m uvicorn app.server:app --port 8000
```

Open http://localhost:8000. The built-in examples use saved replies, so they need no API key.
A new or edited claim calls Gemini and needs `GEMINI_API_KEY` in `.env`.

Tests: `python -m pytest app`

## API

| Route | What it does |
|---|---|
| `POST /verify` | Takes `{claim, citation, lang}`, returns a Verdict (CONTRACTS.md) |
| `GET /leaderboard` | Scores from `results/*.jsonl` and `bench/items.jsonl`, worked out on each request |
| `POST /extract` | Takes `{text}`, returns `[{claim, citation, lang}]`. Plain rules, no model |
| `GET /evidence` | The paragraph the verdict points to, and the paragraph that was cited |
| `GET /examples` | Example text, from development items only |

If the model gives no answer, `/verify` returns error 503. It is never shown as a verdict.

## How the leaderboard counts

- **Caught**: a bad citation given exactly the verdict expected, as in `bench/score.py`.
- **Development** and **final test** scores come from different items, so they are listed separately.
- **False alarm**: a correct citation marked `MISATTRIBUTED` or `NOT_FOUND`.
- **Got through**: a bad citation marked `VERIFIED`. `CANNOT_VERIFY` is neither caught nor got through.
- Ranges are 95% Wilson ranges. If a file has an item twice, the last line counts.

## Real or sample judgments

`retrieval: data.retriever` in `config.yaml` uses the real judgments, and the example comes from
`bench/items.jsonl`. `verifier.sample_search` switches to made-up samples and shows a "practice mode" notice.

## Still to do

- A Hindi reader must check the Hindi in `static/strings.js`.
- The Hindi benchmark items, the user test, the slides and the video.
