# Asset register, weekly review and practice radar: the recipes

One data table for every recipe, cron automation and MCP server (388 rows), refreshed daily by scheduled recipes. A Monday review runs 24 best-practice checks and tracks each finding as new, open, fixed or accepted; a weekly practice radar makes one Model Gateway call to say which assets a new release or advisory affects.

11 recipes, 113 steps: 2 AI, 11 formula/Python, 54 action, 46 control (2 probabilistic, 111 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /asset-register-v1/assets` → **[ALF] API | Asset register | Push** (request)
- `[ALF] API | Asset register | Push` → **[ALF] LF | Asset register | Apply box** (async)
- `[ALF] LF | Asset register | Apply box` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] LF | Asset register | Sync recipes` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] REC | Asset register | Daily recipes` → **[ALF] LF | Asset register | Sync recipes** (waits)
- `POST /asset-register-v1/sync` → **[ALF] API | Asset register | Sync now** (request)
- `[ALF] API | Asset register | Sync now` → **[ALF] LF | Asset register | Sync recipes** (async)
- `POST /asset-register-v1/summary` → **[ALF] API | Asset register | Summary** (request)
- `[ALF] LF | Asset register | Weekly review` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] REC | Asset register | Weekly review` → **[ALF] LF | Asset register | Weekly review** (waits)
- `POST /asset-register-v1/review` → **[ALF] API | Asset register | Review now** (request)
- `[ALF] API | Asset register | Review now` → **[ALF] LF | Asset register | Weekly review** (async)
- `POST /asset-register-v1/review/latest` → **[ALF] API | Asset register | Latest review** (request)
- `POST /asset-register-v1/radar` → **[ALF] API | Practice radar | Judge** (request)
- `[ALF] API | Practice radar | Judge` → **[CMN] RF | Build Ledger | Log run** (async)

## [ALF] API | Asset register | Push

Asset register API: box snapshot accepted; Apply box is updating asset_register

**Starts as:** API endpoint `POST /asset-register-v1/assets`
**Input:** snapshot_json  
**Output:** status, job_id, message, error  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [ALF] LF | Asset register | Apply box | hand the snapshot to Apply box (async; too big for a data table cell, too slow for 30 s) |
| 3 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Accepted: the function runs on its own |
| 4 | CONTROL | &nbsp;&nbsp;On error |  |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows) |

## [ALF] LF | Asset register | Apply box

Asset register: apply a box snapshot (cron automations + MCP servers from ~/ops/asset-register/collect.py) to asset_register. Python reconciles; only new / changed / gone rows are written. 0 AI calls.

**Starts as:** Recipe function `called by other recipes`
**Input:** snapshot_json  
**Output:** summary  
**Connections:** Data tables, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_register | read data table asset_register (every asset row, to upsert by asset_id) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | map the box input to rows, compare with the register, emit only new and changed rows; 'gone' only if the input is at least 80% of what was live |
| 4 | CONTROL | &nbsp;&nbsp;If | CONTROL: input usable? (checked in Python) |
| 5 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: new assets |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · asset_register | add the asset row |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: changed or gone assets |
| 8 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · asset_register | update the asset row |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async) |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the one-line summary to the caller |
| 11 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED with the reason |
| 13 | CONTROL | &nbsp;&nbsp;On error |  |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED with the reason |

## [ALF] LF | Asset register | Sync recipes

Asset register: list every recipe in the workspace (Developer API, exclude_code) and upsert them into asset_register with status, last run and 7-day runs/failures (from a short daily history of lifetime counts). 0 AI calls.

**Starts as:** Recipe function `called by other recipes`
**Input:** mode  
**Output:** summary  
**Connections:** Data tables, HTTP (Workato Developer API (asset register)), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=100&page=1&exclude_code=true | list recipes, page 1 of up to 3 (100 each, exclude_code keeps it ~170 KB; token is in the connection) |
| 3 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=100&page=2&exclude_code=true | list recipes, page 2 of up to 3 (100 each, exclude_code keeps it ~170 KB; token is in the connection) |
| 4 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=100&page=3&exclude_code=true | list recipes, page 3 of up to 3 (100 each, exclude_code keeps it ~170 KB; token is in the connection) |
| 5 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_register | read data table asset_register (every asset row, to upsert by asset_id) |
| 6 | FORMULA | &nbsp;&nbsp;Python code | map the workato input to rows, compare with the register, emit only new and changed rows; 'gone' only if the input is at least 80% of what was live |
| 7 | CONTROL | &nbsp;&nbsp;If | CONTROL: input usable? (checked in Python) |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: new assets |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · asset_register | add the asset row |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: changed or gone assets |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · asset_register | update the asset row |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async) |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the one-line summary to the caller |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 15 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED with the reason |
| 16 | CONTROL | &nbsp;&nbsp;On error |  |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED with the reason |

## [ALF] REC | Asset register | Daily recipes

Asset register: every day at 06:30 London, refresh every recipe's row (status, last run, 7-day runs and failures). The box pushes its own assets at 06:15. 0 AI calls.

**Starts as:** Schedule `cron 30 6 * * * Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Recipe functions, Scheduler

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (waits) · [ALF] LF | Asset register | Sync recipes | run Sync recipes and wait for it |

## [ALF] API | Asset register | Sync now

Asset register API: recipe sync started

**Starts as:** API endpoint `POST /asset-register-v1/sync`
**Input:** mode  
**Output:** status, job_id, message, error  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [ALF] LF | Asset register | Sync recipes | start Sync recipes (async) |
| 3 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Accepted: the function runs on its own |
| 4 | CONTROL | &nbsp;&nbsp;On error |  |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows) |

## [ALF] API | Asset register | Summary

Asset register API: POST /summary {idle_days}: counts by type/status/owner, top failing, idle and never-reviewed assets. 0 AI calls.

**Starts as:** API endpoint `POST /asset-register-v1/summary`
**Input:** idle_days  
**Output:** status, summary_line, total, active, counts_json, top_fails_json, idle_json, n_idle, never_reviewed, error  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_register | read data table asset_register (every asset row) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | counts by type / status / owner, top 10 failing, idle, never reviewed |
| 4 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Return the summary |
| 5 | CONTROL | &nbsp;&nbsp;On error |  |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows) |

## [ALF] LF | Asset register | Weekly review

Asset register: weekly best-practice review. Runs every enabled rule from the three playbooks (MCP servers, Recipe health, Automations) over asset_register plus recipe code facts, and keeps asset_findings current (new / open / fixed). 0 AI calls.

**Starts as:** Recipe function `called by other recipes`
**Input:** mode  
**Output:** summary  
**Connections:** Data tables, HTTP (Workato Developer API (asset register)), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_rules | read data table asset_rules (rule on/off, severity, thresholds; edit there, no push) |
| 3 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_register | read data table asset_register (every asset row) |
| 4 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_findings | read data table asset_findings (findings so far, to mark new / still open / fixed) |
| 5 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=50&page=1 | recipes WITH code, page 1 of 4 (50 each, about 1.5 MB; only small facts leave step 3) |
| 6 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=50&page=2 | recipes WITH code, page 2 of 4 (50 each, about 1.5 MB; only small facts leave step 3) |
| 7 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=50&page=3 | recipes WITH code, page 3 of 4 (50 each, about 1.5 MB; only small facts leave step 3) |
| 8 | ACTION | &nbsp;&nbsp;HTTP request · GET /api/recipes?per_page=50&page=4 | recipes WITH code, page 4 of 4 (50 each, about 1.5 MB; only small facts leave step 3) |
| 9 | FORMULA | &nbsp;&nbsp;Python code | page 1 code -> facts per recipe (steps, unprotected actions, empty catches, retries, AI in loops, token-like strings) |
| 10 | FORMULA | &nbsp;&nbsp;Python code | page 2 code -> facts per recipe (steps, unprotected actions, empty catches, retries, AI in loops, token-like strings) |
| 11 | FORMULA | &nbsp;&nbsp;Python code | page 3 code -> facts per recipe (steps, unprotected actions, empty catches, retries, AI in loops, token-like strings) |
| 12 | FORMULA | &nbsp;&nbsp;Python code | page 4 code -> facts per recipe (steps, unprotected actions, empty catches, retries, AI in loops, token-like strings) |
| 13 | FORMULA | &nbsp;&nbsp;Python code | run every enabled rule over the register and the code facts; new / still open / fixed; digest |
| 14 | CONTROL | &nbsp;&nbsp;If | CONTROL: review ran cleanly? |
| 15 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: new findings |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · asset_findings | add the finding |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: findings that changed or were fixed |
| 18 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · asset_findings | update the finding |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · asset_reviews | save this review (one row) |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async) |
| 21 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the one-line summary to the caller |
| 22 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 23 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED with the reason |
| 24 | CONTROL | &nbsp;&nbsp;On error |  |
| 25 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED with the reason |

## [ALF] REC | Asset register | Weekly review

Asset register: every Monday 07:00 London, run the best-practice review over every asset. 0 AI calls.

**Starts as:** Schedule `cron 0 7 * * 1 Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Recipe functions, Scheduler

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (waits) · [ALF] LF | Asset register | Weekly review | run the weekly review and wait for it |

## [ALF] API | Asset register | Review now

Asset register API: review started; collect it with POST /review/latest

**Starts as:** API endpoint `POST /asset-register-v1/review`
**Input:** mode  
**Output:** status, job_id, message, error  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [ALF] LF | Asset register | Weekly review | start the weekly review (async) |
| 3 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Accepted: the function runs on its own |
| 4 | CONTROL | &nbsp;&nbsp;On error |  |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows) |

## [ALF] API | Asset register | Latest review

Asset register API: POST /review/latest: the latest weekly review and its new high findings (Bob files board items). 0 AI calls.

**Starts as:** API endpoint `POST /asset-register-v1/review/latest`
**Input:** mode  
**Output:** status, run_id, reviewed_at, digest, n_open, n_new, n_fixed, new_high_json, error  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_reviews | read data table asset_reviews (review runs) |
| 3 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_findings | read data table asset_findings (findings) |
| 4 | FORMULA | &nbsp;&nbsp;Python code | latest review row and the high findings first seen in that run |
| 5 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Return the latest review |
| 6 | CONTROL | &nbsp;&nbsp;On error |  |
| 7 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows) |

## [ALF] API | Practice radar | Judge

Practice radar, Judge. Weekly: practice changes (MCP spec/SDK releases and advisories, Claude Code, Workato changelog) come in from Bob's box; ONE Model Gateway call says which of OUR assets (asset_register) should change and how; Python keeps only items we sent and assets that exist. Settings in practice_radar_settings.

**Starts as:** API endpoint `POST /asset-register-v1/radar`
**Input:** run_id, items_json, mode  
**Output:** status, top5_json, digest, n_in, n_new, n_dupes, error  
**Connections:** AI by Workato, API Platform, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · practice_radar_settings | read data table practice_radar_settings (prompt, model route, caps; edit there, no push) |
| 3 | ACTION | &nbsp;&nbsp;Data table: read rows · practice_radar_seen | read data table practice_radar_seen (items already judged, for the 12-week dedupe) |
| 4 | ACTION | &nbsp;&nbsp;Data table: read rows · asset_register | read data table asset_register (our assets: the only ids the model may name) |
| 5 | FORMULA | &nbsp;&nbsp;Python code | validate, drop items judged in the last 12 weeks, cap, build the ONE gateway request with our live assets |
| 6 | CONTROL | &nbsp;&nbsp;If | CONTROL: request valid? (checked in Python) |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: anything new this week? |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 9 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway judges each item: relevance 0-3, which of our assets should change and how |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 11 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 12 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | only items we sent and assets that exist; top 5; digest; one seen row per item |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: judgement parsed with real items and assets? |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: live saves; dry only judges |
| 15 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: remember every judged item for the 12-week dedupe |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · practice_radar_seen | add the item to practice_radar_seen |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · practice_radar_runs | save this week's run |
| 18 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Return the top 5 |
| 20 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 21 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Judgement unusable: nothing saved, say why |
| 22 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 23 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Everything already judged: nothing to do |
| 24 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 25 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Bad request: say why |
| 26 | CONTROL | &nbsp;&nbsp;On error |  |
| 27 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows) |

## Data tables

- **asset_register**: asset_id, type, name, owner, status, source, last_activity, runs_7d, fails_7d, cost_30d, last_reviewed, first_seen, updated_at, details_json
- **asset_rules**: rule_id, title, severity, enabled, params_json, fix, playbook
- **asset_findings**: finding_key, rule_id, severity, asset_id, name, evidence, fix, status, first_seen, last_seen, fixed_at, run_id
- **asset_reviews**: run_id, reviewed_at, n_assets, n_recipes_coded, n_open, n_new, n_fixed, totals_json, digest
- **practice_radar_settings**: name, system_prompt, model_route, max_items, max_tokens, notes, updated_at
- **practice_radar_seen**: item_id, source, title, url, item_date, relevance, assets, change, run_id, first_seen
- **practice_radar_runs**: run_id, run_date, n_in, n_new, n_dupes, top5_json, digest, created_at
