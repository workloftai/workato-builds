# Diagram Builder: a brief in, a checked diagram out: the recipes

One AI call drafts a simple diagram's words and order as JSON; Python enforces the house rules (word caps, British spelling, no invented numbers); the VPS draws it in house style and the Graphics check recipe scores it. Only a diagram scoring 4/5 or more on every check passes; otherwise one redraft with the check's own fixes.

4 recipes, 60 steps: 2 AI, 9 formula/Python, 21 action, 28 control (2 probabilistic, 58 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /diagram-builder-v1/start` → **[ALF] API | Diagram builder | Start** (request)
- `[ALF] API | Diagram builder | Start` → **[ALF] LF | Diagram builder | VPS call** (waits)
- `[ALF] API | Diagram builder | Start` → **[ALF] LF | Diagram builder | Run** (async)
- `[ALF] LF | Diagram builder | Run` → **[ALF] LF | Diagram builder | VPS call** (waits)
- `[ALF] LF | Diagram builder | Run` → **[ALF] LF | Diagram builder | VPS call** (waits)
- `[ALF] LF | Diagram builder | Run` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] LF | Diagram builder | Run` → **[ALF] LF | Diagram builder | VPS call** (waits)
- `[ALF] LF | Diagram builder | Run` → **[ALF] LF | Diagram builder | VPS call** (waits)
- `[ALF] LF | Diagram builder | Run` → **[ALF] LF | Diagram builder | VPS call** (waits)
- `POST /diagram-builder-v1/result` → **[ALF] API | Diagram builder | Result** (request)
- `[ALF] API | Diagram builder | Result` → **[ALF] LF | Diagram builder | VPS call** (waits)

## [ALF] API | Diagram builder | Start

Diagram Builder: POST /start {brief, audience, brand, format, redraft_of, redraft_notes, test} → run_id; Run draws and checks it in the background; POST /result {run_id} reads the outcome.

**Starts as:** API endpoint `POST /diagram-builder-v1/start`
**Input:** brief, audience, brand, format, redraft_of, redraft_notes, test  
**Output:** status, run_id, error  
**Connections:** API Platform, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: Monitor the whole job |
| 2 | FORMULA | &nbsp;&nbsp;Python code | brief present; the run id from the job id; the body for the VPS |
| 3 | CONTROL | &nbsp;&nbsp;If | 1b CONTROL: a usable request? |
| 4 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | record the run on the VPS (refuses a redraft of a redraft) |
| 5 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | recorded, refused or failed? |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 3b CONTROL: recorded? |
| 7 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [ALF] LF | Diagram builder | Run | start Run in the background (model + render + check can pass 30 s, G04) |
| 8 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: accepted, with the run id for Result |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: refused or not recorded, with the reason |
| 11 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: invalid request |
| 13 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, answer failed with the reason |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | E1 RESPONSE: answer 200 failed + the reason (G29) |

## [ALF] LF | Diagram builder | Run

Diagram Builder: ONE Model Gateway call drafts a simple diagram's words as JSON; Python enforces the house rules; the VPS draws it (Workloft style) and the Graphics check recipe scores it; passed only at 4/5 or more on every check; the outcome is stored for Result. On error, alert then fail.

**Starts as:** Recipe function `called by other recipes`
**Input:** run_id, brief, audience, brand, format, redraft_notes, test  
**Output:** status, run_id, png_url, verdict, min_score, error  
**Connections:** AI by Workato, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: Monitor the whole job (no retry: the Graphics check and ledger would run twice) |
| 2 | FORMULA | &nbsp;&nbsp;Python code | brief, brand and format checked; the ONE Model Gateway request (rules in Python, H01) |
| 3 | CONTROL | &nbsp;&nbsp;If | 1b CONTROL: can the job run? |
| 4 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | CONTROL: Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 5 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway, ONE call: the diagram's words, order and icons as JSON |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error | CONTROL: ask gateway failed |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 8 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | word caps, 3-6 stages, icons, British spelling, no dashes, no number the brief lacks |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 3b CONTROL: the draft follows every rule? |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | draw the PNG and run the Graphics check recipe on it (VPS; test=fail fails here on purpose) |
| 11 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | passed only if the check says PASS and every score is 4 or more; else needs_review |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 5b CONTROL: render or check did not happen -> fail the job (catch alerts) |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the catch alerts |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | store the outcome (Result reads it) |
| 15 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | 6b DETERMINISTIC: did /diagram/finish store the outcome? |
| 16 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 6b CONTROL: not stored -> fail the job (catch alerts, marks it failed) |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the catch alerts |
| 18 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: tests never write a Build Ledger row |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | Build Ledger (async) |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: the outcome to the caller |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 22 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | 3c ACTION: the draft broke a rule: store needs_review with the reasons (a redraft can fix it) |
| 23 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | 3e DETERMINISTIC: did /diagram/finish store the outcome? |
| 24 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 3e CONTROL: not stored -> fail the job (catch alerts, marks it failed) |
| 25 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the catch alerts |
| 26 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | 3d RESPONSE: rejected draft, with the reasons |
| 27 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 28 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | 1c ACTION: store refused, with the reason |
| 29 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | 1e DETERMINISTIC: did /diagram/finish store the outcome? |
| 30 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 1e CONTROL: not stored -> fail the job (catch alerts, marks it failed) |
| 31 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the catch alerts |
| 32 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | 1d RESPONSE: refused, with the reason |
| 33 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, notify then fail (WR2) |
| 34 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | E1 ACTION: notify (WR2): bob-alert diagram-builder-run with the error, recipe URL and job URL; marks the run failed |
| 35 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | E2 CONTROL: then stop with error so the daily Health check sees it |

## [ALF] API | Diagram builder | Result

Diagram Builder: POST /result {run_id} → status (running | passed | needs_review | refused | failed), PNG URL, scores.

**Starts as:** API endpoint `POST /diagram-builder-v1/result`
**Input:** run_id  
**Output:** run_id, status, error, png_url, verdict, min_score, scores_json, fixes_json, summary, spec_json, redraft_of  
**Connections:** API Platform, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: Monitor the whole job |
| 2 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Diagram builder | VPS call | the run's state from the VPS |
| 3 | FORMULA | &nbsp;&nbsp;Python code | the fields, or why it could not be read |
| 4 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: the run's state |
| 5 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, answer failed with the reason |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | E1 RESPONSE: answer 200 failed + the reason (G29) |

## [ALF] LF | Diagram builder | VPS call

Calls the render service on the VPS for Diagram Builder: /diagram/start, /diagram/render (PNG + Graphics check), /diagram/finish, /diagram/result, /diagram/error. The renderer and the run state live there.

**Starts as:** Recipe function `called by other recipes`
**Input:** path, body_json  
**Output:** status, result_json, error  
**Connections:** HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: Retry a flaky call twice (WR1), then report it |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · POST #{_dp('{"pill_type": "output", "provider": "workato_recipe_function", "line": "trigger", "path": ["parameters", "path"]}')} | POST the render service on the VPS (/diagram/start, /render, /finish, /result or /error). The renderer, the PNGs and the run state live there, never in Workato. |
| 3 | ACTION | &nbsp;&nbsp;Return result | RESPONSE: Return the VPS answer as JSON |
| 4 | CONTROL | &nbsp;&nbsp;On error | CONTROL: catch vps |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: Report the failure to the caller |
