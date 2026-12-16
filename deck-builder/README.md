# Deck Builder

A brief in, a finished deck out. Async API: `POST /start {brief_json}` returns a run id; `POST /result {run_id}` returns the slides when done.

- `build_recipe.py` generates the three recipes (start, draft, result) and the run table.
- `py/prep.py` trims the brief and fixes the slide plan (exact slide count, allowed layouts, delivery).
- `prompts.py`: one AI call drafts every slide and its speaker notes.
- `py/enforce.py`: the house rules in code. Fixed layouts, word limits, no em dashes, numbers only if they appear in the sources,
  no pricing or roadmap dates, a never-name list. Since 16 Dec 2026: `delivery` = `present` (40-word slides, detail in the talk track),
  `pdf` (up to 110 words so each slide stands alone) or `both`; and a draft with empty slides is flagged "needs review".
- `py/pick_run.py` reads a run back for the result endpoint.

Rendering into Google Slides (house theme, motion GIFs, still frames for PDFs) is a separate private Python renderer.
Personal build, not official Workato content.
