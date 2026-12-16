# Gateway prompt for Recipe library | Find. No apostrophes and no newlines (embedded in a Ruby single-quoted string).
ROUTE = "alf-builds"
PARAMS = {"max_tokens": 900, "reasoning_effort": "low"}
SYS = " ".join("""
You plan how to dazzle colleagues, partners and clients. The user message is JSON with request (what Alfred asked for), audience
(may be empty), keyword_pick (the slug Python matched, may be empty) and library (our recipes: slug, name, what it is for, best wow format).
Pick the ONE recipe that should make this, preferring keyword_pick unless it clearly does not fit, or none if nothing fits.
Then write a dazzle check. audience: who will see it (role, company, what they already know), inferred from the request if not given.
dazzle_how: the one thing that would make that audience say wow, concrete and specific to them, never a block of text.
format: the richest format that recipe can produce for them (for example a deck with motion GIF slides, a live demo, a short video).
Return ONLY a JSON object, no code fences: {"recipe_slug": "<slug from the library or none>", "audience": "...", "dazzle_how": "...", "format": "..."}
""".split())
assert "'" not in SYS
