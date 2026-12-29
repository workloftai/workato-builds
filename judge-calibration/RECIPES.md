# Judge calibration: can a judge predict a yes or no?: the recipes

Every day, new offer/reply pairs between an assistant agent and the person it works for are labelled by one Model Gateway call that sees the reply and predicted blind by a second call that never does. Python measures agreement, kappa and how many of the person's nos the judge caught over the last 60, and posts one line a week, so an always-yes judge can't hide.

6 recipes, 63 steps: 4 AI, 8 formula/Python, 21 action, 30 control (4 probabilistic, 59 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `[ALF] REC | Judge calibration | Daily` → **[ALF] LF | Judge calibration | Run** (async)
- `[ALF] LF | Judge calibration | Run` → **[ALF] LF | Judge calibration | VPS call** (waits)
- `[ALF] LF | Judge calibration | Run` → **[ALF] LF | Judge calibration | Label** (waits)
- `[ALF] LF | Judge calibration | Run` → **[ALF] LF | Judge calibration | Judge** (waits)
- `[ALF] LF | Judge calibration | Run` → **[ALF] LF | Judge calibration | VPS call** (waits)
- `[ALF] LF | Judge calibration | Run` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] LF | Judge calibration | Run` → **[ALF] LF | Judge calibration | VPS call** (waits)
- `POST /judge-calibration-v1/run` → **[ALF] API | Judge calibration | Run now** (request)
- `[ALF] API | Judge calibration | Run now` → **[ALF] LF | Judge calibration | Run** (async)

## [ALF] REC | Judge calibration | Daily

Judge calibration: every day at 07:00 London, run the test on new pairs (one board line per week).

**Starts as:** Schedule `cron 0 7 * * * Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Recipe functions, Scheduler

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [ALF] LF | Judge calibration | Run | start Run in the background (two AI calls can pass 30 s) |

## [ALF] LF | Judge calibration | Run

Judge calibration: new offer/reply pairs from Bob's logs (VPS); Label call (sees the reply); Judge call (blind, offer + past cases only); one row per pair in judge_calibration; agreement, kappa and catch rates over the last 60; the line to the Loop board every run (one per ISO week, kept by the VPS); on error, alert then fail.

**Starts as:** Recipe function `called by other recipes`
**Input:** test  
**Output:** status, line, kappa, n, n_new, n_found, run_id, error  
**Connections:** Data tables, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: monitor the whole job (no retry: a retry would add rows twice) |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · judge_calibration | read judge_calibration (every pair so far) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | newest pair we have, the pairs we know, the labelled history for examples, the run id |
| 4 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Judge calibration | VPS call | new offer/reply pairs from Bob's logs, each with 6 similar past cases (VPS; test = fiction) |
| 5 | FORMULA | &nbsp;&nbsp;Python code | the new pairs, and the ONE Label request (the only step that sees the replies) |
| 6 | CONTROL | &nbsp;&nbsp;If | 4b CONTROL: the VPS answered |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 4c CONTROL: any new pairs since the last run? |
| 8 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Judge calibration | Label | Label function (one Model Gateway call) |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 5b CONTROL: Label answer usable? |
| 10 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | keep the labels; the ONE Judge request from offers + past cases; blindness check |
| 11 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 6b CONTROL: labels usable and the judge request is blind? |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 6c CONTROL: anything left to judge (OTHER is never judged)? |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Judge calibration | Judge | Judge function (one Model Gateway call, never sees the replies) |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | 7b CONTROL: an unreadable Judge answer fails the job |
| 15 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 16 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Python code | one row per pair: label + blind prediction |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: each new pair |
| 18 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · judge_calibration | add the pair row |
| 19 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 20 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 22 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 23 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: read rows · judge_calibration | read judge_calibration again (with today's rows) |
| 24 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: read rows · daily_options | 10b ACTION: read daily_options (the option-order test rows from Judge pick) |
| 25 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | last 60 judged pairs: agreement, kappa, nos caught, yeses caught, how often it said yes |
| 26 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Judge calibration | VPS call | the line to the Loop board on every run; the VPS keeps one line per ISO week (first run of the week wins, so a failed Monday catches up on Tuesday) and skips tests |
| 27 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | 12b DETERMINISTIC: did the board call really succeed? |
| 28 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 12c CONTROL: a failed board call fails the job (G162) |
| 29 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 30 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 12d CONTROL: tests never write a Build Ledger row (the ledger has no test field) |
| 31 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | Build Ledger (async) |
| 32 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: return the line, the kappa and the counts to the caller |
| 33 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 34 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 35 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, notify then fail (WR2) |
| 36 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Judge calibration | VPS call | E1 ACTION: notify (WR2): bob-alert judge-calibration-run with the error, recipe URL and job URL (VPS route) |
| 37 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | E2 CONTROL: then stop with error so the daily Health check sees it |

## [ALF] LF | Judge calibration | Label

Judge calibration: ONE Model Gateway call to label each of Alfred's replies ACCEPT / CHANGE / REJECT / OTHER (the only call that sees his reply). The request is built by Run's Python; this returns JSON.

**Starts as:** Recipe function `called by other recipes`
**Input:** request_json  
**Output:** status, result_json, error, prompt_tokens, completion_tokens  
**Connections:** AI by Workato, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 2 | AI | &nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway, ONE call: label each of Alfred's replies ACCEPT / CHANGE / REJECT / OTHER (the only call that sees his reply) |
| 3 | CONTROL | &nbsp;&nbsp;On error | CONTROL: ask gateway failed |
| 4 | AI | &nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 5 | FORMULA | Python code | read the JSON answer, count tokens for the Build Ledger |
| 6 | CONTROL | If | 2b CONTROL: usable answer? |
| 7 | ACTION | &nbsp;&nbsp;Return result | RESPONSE: return the parsed answer |
| 8 | CONTROL | &nbsp;&nbsp;Else |  |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: return why it could not be read |

## [ALF] LF | Judge calibration | Judge

Judge calibration: ONE Model Gateway call to predict ACCEPT or NOT for each offer from the offer and similar past cases only (never sees the reply). The request is built by Run's Python; this returns JSON.

**Starts as:** Recipe function `called by other recipes`
**Input:** request_json  
**Output:** status, result_json, error, prompt_tokens, completion_tokens  
**Connections:** AI by Workato, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 2 | AI | &nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | Model Gateway, ONE call: predict ACCEPT or NOT for each offer from the offer and similar past cases only (never sees the reply) |
| 3 | CONTROL | &nbsp;&nbsp;On error | CONTROL: ask gateway failed |
| 4 | AI | &nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 5 | FORMULA | Python code | read the JSON answer, count tokens for the Build Ledger |
| 6 | CONTROL | If | 2b CONTROL: usable answer? |
| 7 | ACTION | &nbsp;&nbsp;Return result | RESPONSE: return the parsed answer |
| 8 | CONTROL | &nbsp;&nbsp;Else |  |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: return why it could not be read |

## [ALF] LF | Judge calibration | VPS call

Calls the render service on the VPS for Judge calibration: /judge/context (new offer/reply pairs from Bob's logs and similar past cases), /judge/board (the weekly line on the Loop board). Logs and keys stay on the VPS.

**Starts as:** Recipe function `called by other recipes`
**Input:** path, body_json  
**Output:** status, result_json, error  
**Connections:** HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: retry a flaky call twice (WR1), then report it |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · POST #{_dp('{"pill_type": "output", "provider": "workato_recipe_function", "line": "trigger", "path": ["parameters", "path"]}')} | POST the render service on the VPS (/options/context, /options/pick, /options/alert or /dojo/notify). Bob's logs and the board key live there, never in Workato. |
| 3 | ACTION | &nbsp;&nbsp;Return result | RESPONSE: return the VPS answer as JSON |
| 4 | CONTROL | &nbsp;&nbsp;On error | CONTROL: catch vps |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: report the failure to the caller |

## [ALF] API | Judge calibration | Run now

Judge calibration: POST /run {test} runs the test now (on demand and for tests, G47).

**Starts as:** API endpoint `POST /judge-calibration-v1/run`
**Input:** test  
**Output:** status, error  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [ALF] LF | Judge calibration | Run | start Run in the background (two AI calls can pass 30 s, G04) |
| 2 | ACTION | Return HTTP response · 200 | RESPONSE: accepted |

## Data tables

- **judge_calibration**: pair_key, ts, offer, reply, label, label_why, pred, p_accept, judge_why, run_id, is_test, created, job_id
