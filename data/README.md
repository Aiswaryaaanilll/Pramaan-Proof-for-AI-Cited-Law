# data/ (Member 1: Data and retrieval)

- Download 2–3 years of Supreme Court judgments and metadata.
- Extract text with PyMuPDF and split it into numbered paragraphs, using the judgment's own numbers.
- Keep headnotes out of the index, so benchmark answers don't leak. Save them separately for Member 3.
- Build `data/index.db` with SQLite FTS5. It is built locally and not committed.
- Write `lookup(citation)` and `search(text, case_id, k)` as set out in CONTRACTS.md.
- When nothing matches, say "Not found in our index". Never say "fake".
- Own `reproduce.py` at the top of the repo, which reruns everything from `cache/` without API keys.

Deliverable: `lookup()` and `search()` return real paragraphs, plus a working reproduce command.
