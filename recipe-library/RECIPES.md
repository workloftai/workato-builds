# Recipe library: the recipes

Every request goes through the Recipe library first: which of our recipes makes this, who is the audience, and what would wow them. Keyword match first, one AI call for the dazzle check, and the pick must be a real library recipe.

1 recipes, 12 steps: 2 AI, 2 formula/Python, 4 action, 4 control (2 probabilistic, 10 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /recipe-library-v1/find` → **[CMN] API | Recipe library | Find** (request)
- `[CMN] API | Recipe library | Find` → **[CMN] RF | Build Ledger | Log run** (async)

## [CMN] API | Recipe library | Find

Recipe library, Find. POST /find {text, audience?} returns the recipe that should make it (name, how to run it, best wow format) plus a dazzle check (audience, how to wow them, format). Keyword match first (deterministic); ONE Model Gateway call for the dazzle check; the pick is accepted only if it is a real library recipe.

**Starts as:** API endpoint `POST /recipe-library-v1/find`
**Input:** text, audience  
**Output:** status, found, slug, name, project, for_what, run, wow, matched_by, audience, dazzle_how, format, steps_json, error, status, found, slug, name, project, for_what, run, wow, matched_by, audience, dazzle_how, format, steps_json, error  
**Connections:** AI by Workato, API Platform, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the lookup; on any error return a 500 with the reason. |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · recipe_library | read data table recipe_library (one row per recipe). Edit library.json and re-run seed.py, not here. |
| 3 | FORMULA | &nbsp;&nbsp;Python code | score recipes by keyword hits (longer keywords weigh more); keyword_pick + catalogue |
| 4 | CONTROL | &nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 5 | AI | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | ONE Model Gateway call confirms the recipe and writes the dazzle check (audience, how to wow them, format), JSON out |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 8 | FORMULA | &nbsp;&nbsp;Python code | accept the model pick only if it is a real library slug; recipe row + dazzle check; steps for the Ledger |
| 9 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): which steps were WORKFLOW, AI or ACTION, and the AI tokens |
| 10 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Return the recipe and the dazzle check to the caller |
| 11 | CONTROL | &nbsp;&nbsp;On error |  |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 500 | Return the error with every field populated |

## Data tables

- **recipe_library**: slug, name, project, for, keywords, run, wow
