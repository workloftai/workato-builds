# Deck Builder: the recipes

A brief in, a finished deck out. The recipe reads the slides playbook, one AI call drafts every slide and its speaker notes, and fixed Python rules enforce the house style (layouts, word limits, numbers only from sources). A delivery setting makes a sparse deck to present, a self-explanatory PDF, or both.

3 recipes, 29 steps: 2 AI, 3 formula/Python, 15 action, 9 control (2 probabilistic, 27 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /deck-builder-v1/start` → **[CNT] API | Deck Builder | Start** (request)
- `[CNT] API | Deck Builder | Start` → **[CNT] LF | Deck Builder | Draft deck** (async)
- `[CNT] LF | Deck Builder | Draft deck` → **[CMN] RF | Build Ledger | Log run** (async)
- `[CNT] LF | Deck Builder | Draft deck` → **[CMN] RF | Build Ledger | Log run** (async)
- `POST /deck-builder-v1/result` → **[CNT] API | Deck Builder | Result** (request)

## [CNT] API | Deck Builder | Start

POST /deck-builder-v1/start {brief_json}: run row, Deck Builder | Draft deck async, 202 {run_id}.

**Starts as:** API endpoint `POST /deck-builder-v1/start`
**Input:** brief_json  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · deck_runs | Create the run row: run_id = this API job id, status running |
| 2 | ACTION | Call recipe function (async) · [CNT] LF | Deck Builder | Draft deck | Start the worker asynchronously (a deck takes 1 to 3 minutes, over the 30 s API limit, G04) |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once |

## [CNT] LF | Deck Builder | Draft deck

Deck Builder: Bob's deck brief in, every slide drafted as JSON (ONE Model Gateway call reading the Slides playbook doc), house rules enforced in Python, saved on the deck_runs row, logged to the Build Ledger. Rendering is Bob's render.py.

**Starts as:** Recipe function `called by other recipes`
**Input:** run_id, run_record_id, brief_json  
**Output:** status, slide_count, error  
**Connections:** AI by Workato, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions, google_drive (My Google Drive account)

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job; on any error mark the run failed and fail the job. |
| 2 | ACTION | &nbsp;&nbsp;google_drive: export_file | Google Drive export the Slides playbook doc as plain text (the doc is the rule) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | parse the brief, cap sizes, exact slide count and layout plan, build the model input |
| 4 | CONTROL | &nbsp;&nbsp;If | CONTROL: valid brief? (a formula) |
| 5 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 6 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | ONE Model Gateway call drafts every slide (fixed layouts, speaker notes as Alf's talk track) as JSON |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 8 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 9 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | house rules in code (layouts, word limits, exact count, no em dashes, numbers only from sources, no pricing or roadmap dates, never-name list, notes); split into slides_1..4 |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: usable slides? (a formula) |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · deck_runs | save the slides on the run row |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the result to the caller |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · deck_runs | Save the failure on the run row |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the result to the caller |
| 18 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · deck_runs | Invalid brief: save why |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the result to the caller |
| 21 | CONTROL | &nbsp;&nbsp;On error |  |
| 22 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · deck_runs | Mark the run failed |
| 23 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED after recording the error |

## [CNT] API | Deck Builder | Result

POST /deck-builder-v1/result {run_id}: status running | done | failed | not_found, slide_count, slides_json, error.

**Starts as:** API endpoint `POST /deck-builder-v1/result`
**Input:** run_id  
**Output:** status, run_id, title, slide_count, slides_json, error, created_at, finished_at  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · deck_runs | Read the run rows (filter in Python, G05) |
| 2 | FORMULA | Python code | this run's row; join slides_1..4 back into slides_json |
| 3 | ACTION | Return HTTP response · 200 | Return the run |

## Data tables

- **deck_runs**: run_id, title, status, slide_count, slides_1, slides_2, slides_3, slides_4, error, created_at, finished_at, function_job_id
