# The Recipe Recipe

A recipe that plans recipes. The agent runs it before building anything.

`POST /plan {job, systems, volume, notes}` returns a blueprint: trigger, every step tagged FORMULA / AI / ACTION / CONTROL,
error handling, config, a cost estimate, open questions, the guidance applied and a build checklist.

1. Read data table `recipe_guidance` (one row per rule).
2. **Python** (`py/select.py`): keyword-match the rules that apply, regex the job for thresholds, IDs, schedules, events, bulk and AI work, suggest a trigger.
3. **Model Gateway**: design the blueprint as JSON (judgement only).
4. **Python** (`py/finish.py`): check the plan itself (an AI step that reads like a rule, more than one AI call, no error handling, thresholds with no formula step, invented rule IDs), estimate cost, render markdown.

The guidance lives in [`guidance/`](./guidance): house rules (H), gotchas from our own builds (G), and Workato best practice
from the docs (W, researched 5 Dec 2026, report included). A new lesson is a new row (`seed.py` upserts by `rule_id`), so the
next plan improves without editing the recipe.

Files: `build_recipe.py` (generates the recipe + API endpoint JSON), `prompts.py`, `py/`, `seed.py` (needs `WORKATO_API_TOKEN`
and the `table_created.json` response from creating the table), `plan.py` (client).
