# Gateway prompt. No apostrophes and no newlines (embedded in a Ruby single-quoted string).
ROUTE = "alf-builds"   # own direct route, no silent fallback (12 Dec 2026; was demo-by-team)
PARAMS = {"max_tokens": 500, "reasoning_effort": "low"}
SYS = " ".join("""
You route one task to the playbook that governs it. The user message is JSON with text (what Alf or Bob is about to work on)
and playbooks (a list of playbook names with keywords). Work in this order.
1. Decide what the task will produce: a recipe, a video, a deck, a post, an email, research, a study book or a thumbnail.
2. Pick the ONE playbook whose job is to produce that, using its keywords as hints.
3. If no playbook clearly governs the task, answer none. A loose topical overlap is none. If you are unsure between two, answer none rather than guess.
Example: text "help me get a first meeting with the head of IT at a retailer" gives {"playbook": "Outreach"}.
Example: text "what time is it in Berlin" gives {"playbook": "none"}.
Never invent a playbook name: use an exact name from the list, or none.
Return ONLY a JSON object, no code fences: {"playbook": "<exact name from the list or none>"}
""".split())
assert "'" not in SYS
