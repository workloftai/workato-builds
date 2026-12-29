# The Recipe Recipe: the recipes

A recipe that plans recipes. Guidance rows from a data table, Python picks what applies, one AI call designs the blueprint, Python checks the plan.

4 recipes, 34 steps: 4 AI, 8 formula/Python, 15 action, 7 control (4 probabilistic, 30 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /recipe-recipe-v1/plan` → **[BLD] API | Recipe Recipe** (request)
- `[BLD] API | Recipe Recipe` → **[CMN] RF | Build Ledger | Log run** (async)
- `[BLD] LF | Recipe Recipe | Plan` → **[CMN] RF | Build Ledger | Log run** (async)
- `POST /recipe-recipe-v1/start` → **[BLD] API | Recipe Recipe | Start** (request)
- `[BLD] API | Recipe Recipe | Start` → **[BLD] LF | Recipe Recipe | Plan** (async)
- `POST /recipe-recipe-v1/result` → **[BLD] API | Recipe Recipe | Result** (request)

## [BLD] API | Recipe Recipe

Bob runs this before building any Workato recipe. POST /plan {job, systems, volume, notes} returns a blueprint: trigger, steps tagged FORMULA or AI, error handling, config, cost, open questions. Guidance lives in data table recipe_guidance (one row per rule). Model Gateway does the design judgement only; Python enforces the house rules.

**Starts as:** API endpoint `POST /recipe-recipe-v1/plan`
**Input:** job, systems, volume, notes  
**Output:** status, parse_ok, blueprint_md, blueprint_json, checks, rule_count, model, prompt_tokens, completion_tokens, reasoning_tokens, gateway_latency_ms  
**Connections:** AI by Workato, API Platform, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · recipe_guidance | read data table recipe_guidance (one row per best practice or gotcha). Add rows there, not here. |
| 2 | ACTION | Data table: read rows · build_settings | 1b ACTION: read build_settings (row build recipe-recipe, key max_ai_rules: the cap on rules sent to the AI; edit there, no push) |
| 3 | FORMULA | Python code | pick the rules that apply, read the job for rule-like signals, suggest a trigger |
| 4 | CONTROL | Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 5 | AI | &nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway designs the blueprint (steps tagged FORMULA / AI), JSON out |
| 6 | CONTROL | &nbsp;&nbsp;On error |  |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 8 | FORMULA | Python code | enforce the house rules on the blueprint, estimate cost, render markdown |
| 9 | FORMULA | Python code | list the steps, real AI tokens and chars for the Build Ledger |
| 10 | ACTION | Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 11 | ACTION | Return HTTP response · 200 | Return the blueprint to the caller (Bob) |

## [BLD] LF | Recipe Recipe | Plan

Recipe Recipe worker (async): the same plan as POST /plan (guidance table, ONE Model Gateway call, house rules in Python), saved on the rr_runs row and logged to the Build Ledger. Started by Recipe Recipe start API.

**Starts as:** Recipe function `called by other recipes`
**Input:** run_id, run_record_id, job, systems, volume, notes  
**Output:** status, error  
**Connections:** AI by Workato, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job; on any error mark the run failed and fail the job. |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · recipe_guidance | read data table recipe_guidance (one row per best practice or gotcha). Add rows there, not here. |
| 3 | ACTION | &nbsp;&nbsp;Data table: read rows · build_settings | 1b ACTION: read build_settings (row build recipe-recipe, key max_ai_rules: the cap on rules sent to the AI; edit there, no push) |
| 4 | FORMULA | &nbsp;&nbsp;Python code | pick the rules that apply, read the job for rule-like signals, suggest a trigger |
| 5 | CONTROL | &nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 6 | AI | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway designs the blueprint (steps tagged FORMULA / AI), JSON out |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 8 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 9 | FORMULA | &nbsp;&nbsp;Python code | enforce the house rules on the blueprint, estimate cost, render markdown |
| 10 | FORMULA | &nbsp;&nbsp;Python code | list the steps, real AI tokens and chars for the Build Ledger |
| 11 | FORMULA | &nbsp;&nbsp;Python code | pack the full response as JSON into out_1..4 (data-table text fields cap at 10,000 chars) |
| 12 | ACTION | &nbsp;&nbsp;Data table: update row · rr_runs | save the blueprint on the run row |
| 13 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 14 | ACTION | &nbsp;&nbsp;Return result | Return the result to the caller |
| 15 | CONTROL | &nbsp;&nbsp;On error |  |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · rr_runs | Mark the run failed |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED after recording the error |

## [BLD] API | Recipe Recipe | Start

POST /recipe-recipe-v1/start {job, systems, volume, notes}: run row, Recipe Recipe | Plan async, 202 {run_id}.

**Starts as:** API endpoint `POST /recipe-recipe-v1/start`
**Input:** job, systems, volume, notes  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · rr_runs | Create the run row: run_id = this API job id, status running |
| 2 | ACTION | Call recipe function (async) · [BLD] LF | Recipe Recipe | Plan | Start the worker asynchronously (keeps the plan off the 30 s API limit, G04) |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once |

## [BLD] API | Recipe Recipe | Result

POST /recipe-recipe-v1/result {run_id}: status running | done | failed | not_found, response_json (the blueprint), error.

**Starts as:** API endpoint `POST /recipe-recipe-v1/result`
**Input:** run_id  
**Output:** status, run_id, response_json, error, created_at, finished_at  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · rr_runs | Read the run rows (filter in Python, G05) |
| 2 | FORMULA | Python code | this run's row; join out_1..4 back into response_json |
| 3 | ACTION | Return HTTP response · 200 | Return the run |

## Data tables

- **recipe_guidance**: rule_id, area, kind, rule, why, keywords, source, active, review_by, failure_class
- **rr_runs**: run_id, status, request_json, out_1, out_2, out_3, out_4, error, created_at, finished_at, function_job_id
