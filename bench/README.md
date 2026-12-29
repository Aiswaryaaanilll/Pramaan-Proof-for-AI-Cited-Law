# bench/ (Member 3: Break the Machine)

- Choose 50 judgments: 40 for development (`dev`) and 10 held out (`held`) until prompts are frozen.
- Write 100 correct claims from headnotes, paraphrased.
- Generate 40 items for each of the five attacks: `invented_case`, `wrong_case`, `wrong_para`,
  `overstated`, `counsel_as_holding`.
- Save all items in `bench/items.jsonl`, in the Item format from CONTRACTS.md.
- Write the scoring script: catch rate, precision, false alarms and abstentions, each with a 95% range.

Deliverable: 300 locked items, cached outputs, leaderboard JSON and a results report.
