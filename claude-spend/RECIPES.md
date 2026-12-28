# Claude spend daily: one line a day, an alert before the limit: the recipes

Every morning a recipe takes yesterday's Claude API spend from our own meter (every call logged by caller and priced from the router's model list), checks a daily and a monthly limit in Python, appends one line to a Google Doc once per date, and raises an alert when a limit trips. No AI calls, no admin keys needed.

4 recipes, 29 steps: 0 AI, 4 formula/Python, 12 action, 13 control (0 probabilistic, 29 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `[ALF] REC | Claude spend | Daily` → **[ALF] LF | Claude spend | Run** (async)
- `[ALF] LF | Claude spend | Run` → **[ALF] LF | Claude spend | VPS call** (waits)
- `[ALF] LF | Claude spend | Run` → **[ALF] LF | Claude spend | VPS call** (waits)
- `[ALF] LF | Claude spend | Run` → **[ALF] LF | Claude spend | VPS call** (waits)
- `[ALF] LF | Claude spend | Run` → **[CMN] RF | Build Ledger | Log run** (async)
- `[ALF] LF | Claude spend | Run` → **[ALF] LF | Claude spend | VPS call** (waits)
- `POST /claude-spend-v1/run` → **[ALF] API | Claude spend | Run now** (request)
- `[ALF] API | Claude spend | Run now` → **[ALF] LF | Claude spend | Run** (async)

## [ALF] REC | Claude spend | Daily

Claude spend: every day at 07:15 London, report yesterday's spend (doc line + alert).

**Starts as:** Schedule `cron 15 7 * * * Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Recipe functions, Scheduler

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [ALF] LF | Claude spend | Run | start Run in the background |

## [ALF] LF | Claude spend | Run

Claude spend: yesterday's Claude API spend from our own meter (VPS), thresholds in Python ($10 a day, 80% of $110 a month), one line into the spend Google Doc (once per date), bob-alert when a threshold trips. No AI.

**Starts as:** Recipe function `called by other recipes`
**Input:** test, date  
**Output:** status, date, line, breach, reason, day_usd, month_usd, doc_written, error  
**Connections:** Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: monitor the whole job (no retry: the doc write is once per date anyway) |
| 2 | FORMULA | &nbsp;&nbsp;Python code | which day (the date asked for, else empty: the VPS takes yesterday in UTC, the meter clock); test = fixed fiction |
| 3 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Claude spend | VPS call | that day and the month to date from our own meter, priced from Ruby's models.yaml (VPS) |
| 4 | FORMULA | &nbsp;&nbsp;Python code | thresholds ($10 a day, 80% of $110 a month), the doc line, the alert |
| 5 | CONTROL | &nbsp;&nbsp;If | 3b CONTROL: usable figures from the meter? |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Claude spend | VPS call | the line into the spend Google Doc (VPS; once per date, a re-run never posts twice; tests skipped) |
| 7 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | 4b DETERMINISTIC: did the doc call really succeed? (G162) |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 4c CONTROL: a failed doc write fails the job |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Claude spend | VPS call | bob-alert claude-spend fail with the reason when a threshold trips, ok otherwise (VPS; tests skipped) |
| 11 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | 5b DETERMINISTIC: did the alert call really succeed? (G162) |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 5c CONTROL: a failed alert call fails the job |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | 5d CONTROL: tests never write a Build Ledger row (the ledger has no test field) |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | Build Ledger (async) |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: return the line, the thresholds result and whether the doc was written |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 18 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | CONTROL: fail the job so the daily Health check sees it |
| 19 | CONTROL | &nbsp;&nbsp;On error | E CONTROL: on any error, notify then fail (WR2) |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [ALF] LF | Claude spend | VPS call | E1 ACTION: notify (WR2): bob-alert claude-spend-run with the error, recipe URL and job URL (VPS route) |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | E2 CONTROL: then stop with error so the daily Health check sees it |

## [ALF] LF | Claude spend | VPS call

Calls the render service on the VPS for Claude spend: /spend/day (figures from the meter), /spend/doc (the line into the Google Doc), /spend/alert and /spend/error (bob-alert). Credentials stay on the VPS.

**Starts as:** Recipe function `called by other recipes`
**Input:** path, body_json  
**Output:** status, result_json, error  
**Connections:** HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | CONTROL: retry a flaky call twice (WR1), then report it |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · POST #{_dp('{"pill_type": "output", "provider": "workato_recipe_function", "line": "trigger", "path": ["parameters", "path"]}')} | POST the render service on the VPS (/spend/day, /spend/doc, /spend/alert or /spend/error). The meter log, the doc credentials and the alert tool live there, never in Workato. |
| 3 | ACTION | &nbsp;&nbsp;Return result | RESPONSE: return the VPS answer as JSON |
| 4 | CONTROL | &nbsp;&nbsp;On error | CONTROL: catch vps |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | RESPONSE: report the failure to the caller |

## [ALF] API | Claude spend | Run now

Claude spend: POST /run {test, date} runs the report now (on demand and for tests, G47).

**Starts as:** API endpoint `POST /claude-spend-v1/run`
**Input:** test, date  
**Output:** status, error  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · [ALF] LF | Claude spend | Run | start Run in the background (G04) |
| 2 | ACTION | Return HTTP response · 200 | RESPONSE: accepted |
