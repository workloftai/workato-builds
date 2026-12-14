# Gateway prompt. No apostrophes and no newlines (embedded in a Ruby single-quoted string).
ROUTE = "alf-builds"   # own direct route, no silent fallback (12 Dec 2026; was demo-by-team)
PARAMS = {"max_tokens": 500, "reasoning_effort": "low"}
SYS = " ".join("""
You route a task to a playbook. The user message is JSON with text (what Alf or Bob is about to work on) and playbooks
(a list of playbook names with keywords). Pick the ONE playbook that clearly governs this task, or none if no playbook fits.
Do not stretch: a loose topical overlap is none. Return ONLY a JSON object, no code fences: {"playbook": "<exact name from the list or none>"}
""".split())
assert "'" not in SYS
