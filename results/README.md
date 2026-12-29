# results/ (Member 3)

One file per system: `results/<system>.jsonl`. Every line has
`item_id, system, model, prompt_version, raw_output, verdict`, so one script can score any run.

The scoring script writes the leaderboard here, and `GET /leaderboard` serves it.
