# Health: run everything: the recipes

One call checks the whole lab: every live recipe is running and its last job worked, every connection those recipes use is still signed in, each build's saved tests still pass, and Bob's other daily checks actually ran. Fixed rules in Python, no AI. It emails me only when something new breaks.

1 recipes, 17 steps: 0 AI, 1 formula/Python, 9 action, 7 control (0 probabilistic, 17 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /health-check-v1/run` → **[OPS] API | Health | Run everything** (request)
- `[OPS] API | Health | Run everything` → **[CMN] RF | Build Ledger | Log run** (async)

## [OPS] API | Health | Run everything

Health, Run everything (daily and on demand). Judges Bob's snapshot of every live Workato build (running, last job, connections, saved tests, connectors and feeds, API keys, open alerts, daily checks), records problems in health_issues and the day's line in health_daily. Emails Alf only when something new breaks. No AI.

**Starts as:** API endpoint `POST /health-check-v1/run`
**Input:** snapshot_json  
**Output:** status, issues_count, issues_json, health_line, error  
**Connections:** API Platform, Data tables, Gmail (My Gmail account), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole check |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · health_issues | read data table health_issues (filtered in Python, G05) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | recipes, last jobs, connections, saved tests, connectors, API keys (credit, expiry, fallback), open alerts, daily checks; new and cleared issues, email text, daily line (no model) |
| 4 | CONTROL | &nbsp;&nbsp;If | CONTROL: snapshot usable? (a formula) |
| 5 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: new issues only |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · health_issues | one row per NEW issue (status open) |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;For each | CONTROL: issues no longer present |
| 8 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · health_issues | mark a cleared issue resolved |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · health_daily | store the daily health line |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: only email when something NEW is wrong |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Gmail: send_mail | email Alf what is broken (text built in Python, no AI) |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task) |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Return the issues and the health line |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Bad snapshot: say why |
| 16 | CONTROL | &nbsp;&nbsp;On error |  |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: reported, not retried (a retry would duplicate rows and emails) |

## Data tables

- **health_issues**: issue_key, issue, since, evidence, fix, status, first_seen, last_seen
- **health_daily**: date, line, issues_count
