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

- **Caught**: a bad citation marked `MISATTRIBUTED` or `NOT_FOUND`.
- **False alarm**: a correct citation marked `MISATTRIBUTED` or `NOT_FOUND`.
- **Got through**: a bad citation marked `VERIFIED`. `CANNOT_VERIFY` is neither caught nor got through.
- Ranges are 95% Wilson ranges. If a file has an item twice, the last line counts.

## Switching to the real judgments

Set `retrieval` in `config.yaml` to Member 1's module. The "practice mode" notice then disappears,
and the examples come from `bench/items.jsonl`, using only cases that are in the index.

## Still to do

- A Hindi reader must check the Hindi in `static/strings.js`.
- The Hindi benchmark items, the user test, the slides and the video.
