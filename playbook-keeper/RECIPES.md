# Playbook Keeper and Build Ledger: the recipes

Any recipe can fetch its playbook (one Google Doc per kind of work) before it runs: keyword match by formula, one AI call only when unclear, then a Drive export. Every job then logs one row to the Build Ledger: steps tagged workflow, AI or action, measured AI tokens and estimated tokens avoided.

3 recipes, 23 steps: 2 AI, 3 formula/Python, 9 action, 9 control (2 probabilistic, 21 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /playbook-keeper-v1/find` → **[CMN] API | Playbook Keeper | Find playbook** (request)
- `[CMN] API | Playbook Keeper | Find playbook` → **[CMN] RF | Build Ledger | Log run** (async)
- `POST /build-ledger-v1/log` → **[CMN] API | Build Ledger** (request)
- `[CMN] API | Build Ledger` → **[CMN] RF | Build Ledger | Log run** (async)

## [CMN] API | Playbook Keeper | Find playbook

Playbook Keeper, Find playbook. POST /find {text} returns the playbook doc that governs the task (or found=false). Registry: data table playbooks. Keywords first (deterministic); ONE Model Gateway call only if no clear match; Google Drive exports the doc as text. steps_json lists each step and AI tokens for the Build Ledger.

**Starts as:** API endpoint `POST /playbook-keeper-v1/find`
**Input:** text  
**Output:** status, found, name, gdoc_id, text, matched_by, steps_json, error, status, found, name, gdoc_id, text, matched_by, steps_json, error  
**Connections:** AI by Workato, API Platform, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions, google_drive (My Google Drive account)

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the lookup; on any error return a 500 with the reason. |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · playbooks | read data table playbooks (one row per playbook doc). Add playbooks there, not here. |
| 3 | FORMULA | &nbsp;&nbsp;Python code | score playbooks by keyword hits; clear match = one top score >= 1 |
| 4 | CONTROL | &nbsp;&nbsp;If | CONTROL: only ask the model when keywords do not give one clear playbook |
| 5 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 6 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | no clear keyword match, so ONE Model Gateway call picks a playbook or none (JSON out) |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 8 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 9 | FORMULA | &nbsp;&nbsp;Python code | map the match or AI pick to a registry row; list steps and AI tokens for the Build Ledger |
| 10 | CONTROL | &nbsp;&nbsp;If | CONTROL: fetch the doc only when a playbook was found |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;google_drive: export_file | Google Drive export the playbook doc as plain text |
| 12 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): which steps were WORKFLOW, AI or ACTION, and the AI tokens |
| 13 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | Return the playbook (or found=false) to the caller |
| 14 | CONTROL | &nbsp;&nbsp;On error |  |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 500 | Return the error with every field populated |

## [CMN] RF | Build Ledger | Log run

Build Ledger, Log run. Every build calls this once at the end of a job (async). Python counts steps by role (WORKFLOW / AI / ACTION), sums the real AI tokens and ESTIMATES the tokens the workflow steps avoided (characters in + out / 4); one row goes to data table build_ledger.

**Starts as:** Recipe function `called by other recipes`
**Input:** build, recipe_name, job_ref, started_at, duration_ms, steps_json  
**Output:** status, est_tokens_avoided  
**Connections:** Data tables, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the write; retry transient errors twice, then fail the job with the reason. |
| 2 | FORMULA | &nbsp;&nbsp;Python code | count steps by role, sum real AI tokens and REVIEW tokens apart, ESTIMATE tokens avoided by workflow steps (chars/4) |
| 3 | ACTION | &nbsp;&nbsp;Data table: add row · build_ledger | write ONE row to data table build_ledger (one task per job) |
| 4 | ACTION | &nbsp;&nbsp;Return result | Return what was logged |
| 5 | CONTROL | &nbsp;&nbsp;On error |  |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Fail the job (do not swallow): the ledger row was not written. |

## [CMN] API | Build Ledger

API Platform POST /log: starts Build Ledger | Log run async and returns 202. For Bob and callers outside Workato.

**Starts as:** API endpoint `POST /build-ledger-v1/log`
**Input:** build, recipe_name, job_ref, started_at, duration_ms, steps_json  
**Output:** status, message  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [CMN] RF | Build Ledger | Log run | start Build Ledger / Log run async |
| 2 | ACTION | Return HTTP response · 202 | Accepted |

## Data tables

- **playbooks**: name, gdoc_id, keywords, owner, updated_at, active
- **build_ledger**: build, recipe_name, job_ref, run_at, duration_ms, steps_total, steps_workflow, steps_ai, steps_action, ai_prompt_tokens, ai_completion_tokens, est_tokens_avoided, steps_json, review_tokens
