# Recipe router: use, change, new or none, before the agent acts: the recipes

Every chat request to our assistant agent goes through a sync Workato API first: one Model Gateway call says USE an existing recipe, CHANGE one, NEW (plan a recipe first) or NONE, Python checks the recipe really exists and attaches how to run it, and every decision is logged. The agent's first reply must name the recipe; a weekly line shows how often it followed the verdict.

6 recipes, 57 steps: 2 AI, 5 formula/Python, 23 action, 27 control (2 probabilistic, 55 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /recipe-router-v1/route` → **[ALF] API | Recipe router | Route** (request)
- `[ALF] API | Recipe router | Route` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] API | Recipe router | Route` → **[ALF] LF | Recipe router | VPS call** (async)
- `POST /recipe-router-v1/outcome` → **[ALF] API | Recipe router | Outcome** (request)
- `[ALF] API | Recipe router | Outcome` → **[ALF] LF | Recipe router | VPS call** (async)
- `[ALF] LF | Recipe router | Weekly` → **[ALF] LF | Recipe router | VPS call** (waits)
- `[ALF] LF | Recipe router | Weekly` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] LF | Recipe router | Weekly` → **[ALF] LF | Recipe router | VPS call** (waits)
- `[ALF] REC | Recipe router | Weekly` → **[ALF] LF | Recipe router | Weekly** (async)
- `POST /recipe-router-v1/report` → **[ALF] API | Recipe router | Report now** (request)
- `[ALF] API | Recipe router | Report now` → **[ALF] LF | Recipe router | Weekly** (async)

## [ALF] API | Recipe router | Route

Recipe router: POST /route {text, source, correlation_id}. ONE Model Gateway call says USE, CHANGE, NEW or NONE; Python checks the recipe is really in the library (else NEW) and attaches how to run it; every decision is logged to recipe_routing. Sync, meant to answer in a few seconds.

**Starts as:** API endpoint `POST /recipe-router-v1/route`
**Input:** text, source, correlation_id  
**Output:** status, verdict, recipe, project, run, reason, correlation_id, downgraded, error  
**Connections:** AI by Workato, API Platform, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · recipe_library | read the recipe library (Common) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | the catalogue (name + what it is for) and the ONE request for the model |
| 4 | CONTROL | &nbsp;&nbsp;If | 2b CONTROL: text and library present? |
| 5 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | CONTROL: model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 6 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway, ONE call: USE, CHANGE, NEW or NONE, the recipe name and a one-line reason |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error | CONTROL: ask gateway failed |
| 8 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 9 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | verdict one of four? recipe really in the library? (else NEW, with the reason); run from the table |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 4b CONTROL: a valid verdict? |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · recipe_routing | log the decision to recipe_routing |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 5b CONTROL: tests never write a Build Ledger row |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | Build Ledger (async) |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: the verdict, the recipe, how to run it and the reason |
| 16 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | 4c RESPONSE: unreadable model answer: failed + reason (the hook falls back to keywords) |
| 18 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | 2c RESPONSE: invalid input: failed + reason (G29) |
| 20 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, notify then fail (WR2) |
| 21 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [ALF] LF | Recipe router | VPS call | E1 ACTION: notify (WR2), fired without waiting: bob-alert recipe-router-run with the error, recipe URL and job URL |
| 22 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | E2 CONTROL: stop with error: the job shows as failed and the caller gets the platform's error answer at once (an API return would end the job as succeeded, G169) |

## [ALF] API | Recipe router | Outcome

Recipe router: POST /outcome {correlation_id, followed, override_reason, source}. Bob's reply guard records whether he followed the verdict. No AI.

**Starts as:** API endpoint `POST /recipe-router-v1/outcome`
**Input:** correlation_id, followed, override_reason, source  
**Output:** status, correlation_id, error  
**Connections:** API Platform, Data tables, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: monitor the whole job |
| 2 | FORMULA | &nbsp;&nbsp;Python code | correlation id present, followed yes or no |
| 3 | CONTROL | &nbsp;&nbsp;If | 1b CONTROL: valid outcome? |
| 4 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · recipe_routing_outcomes | one recipe_routing_outcomes row (append-only; joined on correlation_id weekly) |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: recorded |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 7 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | 1c RESPONSE: invalid input: failed + reason (G29) |
| 8 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, notify then fail (WR2) |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [ALF] LF | Recipe router | VPS call | E1 ACTION: notify (WR2), fired without waiting: bob-alert recipe-router-run with the error, recipe URL and job URL |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | E2 CONTROL: stop with error: the job shows as failed and the caller gets the platform's error answer (G169) |

## [ALF] LF | Recipe router | Weekly

Recipe router weekly: last 7 days of routing (verdicts, follow-through, overrides, new recipe asks), one line on the Loop board per ISO week, bob-alert when Bob followed under 80% of verdicts (5+ outcomes). No AI.

**Starts as:** Recipe function `called by other recipes`
**Input:** test  
**Output:** status, line, error  
**Connections:** Data tables, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · recipe_routing | read data table recipe_routing (the last requests) |
| 3 | ACTION | &nbsp;&nbsp;Data table: read rows · recipe_routing_outcomes | read data table recipe_routing_outcomes (what Bob did) |
| 4 | FORMULA | &nbsp;&nbsp;Python code | last 7 days: requests, verdicts, followed vs overridden (joined on correlation_id), new recipe asks |
| 5 | CONTROL | &nbsp;&nbsp;If | 3b CONTROL: summary usable? |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Recipe router | VPS call | the line to the Loop board (one per ISO week on the VPS); bob-alert if follow-through < 80% (tests skipped) |
| 7 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | 4b DETERMINISTIC: did the board call really succeed? (G162) |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 4c CONTROL: a failed board call fails the job |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 4d CONTROL: tests never write a Build Ledger row |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | Build Ledger (async) |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: return the line |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 15 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, notify then fail (WR2) |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Recipe router | VPS call | E1 ACTION: notify (WR2): bob-alert recipe-router-run with the error, recipe URL and job URL (VPS route) |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | E2 CONTROL: then stop with error so the daily Health check sees it |

## [ALF] REC | Recipe router | Weekly

Recipe router: every Monday at 07:30 London, the weekly follow-through line.

**Starts as:** Schedule `cron 30 7 * * 1 Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Recipe functions, Scheduler

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [ALF] LF | Recipe router | Weekly | start Weekly in the background |

## [ALF] API | Recipe router | Report now

Recipe router: POST /report {test} runs the weekly report now (G47).

**Starts as:** API endpoint `POST /recipe-router-v1/report`
**Input:** test  
**Output:** status, error  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [ALF] LF | Recipe router | Weekly | start Weekly in the background (G04) |
| 2 | ACTION | Return HTTP response · 200 | RESPONSE: accepted |

## [ALF] LF | Recipe router | VPS call

Calls the render service on the VPS for the Recipe router: /router/board (weekly line) and /router/error (bob-alert).

**Starts as:** Recipe function `called by other recipes`
**Input:** path, body_json  
**Output:** status, result_json, error  
**Connections:** HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: retry a flaky call twice (WR1), then report it |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · POST #{_dp('{"pill_type": "output", "provider": "workato_recipe_function", "line": "trigger", "path": ["parameters", "path"]}')} | POST the render service on the VPS (/router/board or /router/error). The board key and the alert tool live there, never in Workato. |
| 3 | ACTION | &nbsp;&nbsp;Return result | RESPONSE: return the VPS answer as JSON |
| 4 | CONTROL | &nbsp;&nbsp;On error | CONTROL: catch vps |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: report the failure to the caller |

## Data tables

- **recipe_routing**: correlation_id, ts, source, text, verdict, recipe, reason, model_verdict, model_recipe, downgraded, ms, job_id
- **recipe_routing_outcomes**: correlation_id, ts, followed, override_reason, source, job_id
