# verifier/ (Member 2: AI verification engine)

- Extract claims and citations from pasted text.
- Call the LLM, saving every call in `cache/`. Prompts go in `prompts/`.
- Ask the LLM whether the retrieved paragraphs support the claim, with a supporting quote.
- Check every quote in code against the real paragraph, with a fuzzy match.
- Tell the Court's holding apart from counsel's argument.
- For Hindi claims, translate to English for search and keep the Hindi for display.
- Return one of the four verdicts in CONTRACTS.md.

Deliverable: `verify(claim, citation, lang)` returns a Verdict as set out in CONTRACTS.md.
