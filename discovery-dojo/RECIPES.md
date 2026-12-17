# Disco Dojo: the recipes

Practise discovery calls out loud: one AI call invents a fictional buyer, you talk to them by voice, and when you hang up a scorecard arrives. Counts by code, one AI call to judge against your own discovery rules, every quote checked against the transcript.

4 recipes, 42 steps: 4 AI, 6 formula/Python, 18 action, 14 control (4 probabilistic, 38 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /dojo-v1/prospect` → **[DJ] API | Disco Dojo | New prospect** (request)
- `[DJ] API | Disco Dojo | New prospect` → **[DJ] LF | Disco Dojo | VPS call** (waits)
- `[DJ] API | Disco Dojo | New prospect` → **[CMN] RF | Build Ledger | Log run** (async)
- `[DJ] API | Disco Dojo | New prospect` → **[DJ] LF | Disco Dojo | VPS call** (waits)
- `[DJ] WH | Disco Dojo | Score call` → **[DJ] LF | Disco Dojo | VPS call** (waits)
- `[DJ] WH | Disco Dojo | Score call` → **[CMN] RF | Build Ledger | Log run** (async)
- `[DJ] SCH | Disco Dojo | Weekly progress` → **[DJ] LF | Disco Dojo | VPS call** (waits)
- `[DJ] SCH | Disco Dojo | Weekly progress` → **[CMN] RF | Build Ledger | Log run** (async)

## [DJ] API | Disco Dojo | New prospect

Disco Dojo: POST /prospect {product, industry, difficulty}. One AI call invents a fictional prospect; Python fixes the persona's behaviour rules and loads it into the ElevenLabs voice agent; returns the brief and the talk link.

**Starts as:** API endpoint `POST /dojo-v1/prospect`
**Input:** product, industry, difficulty, language, chat  
**Output:** status, prospect_id, company, persona, brief, talk_url, error  
**Connections:** AI by Workato, API Platform, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the pipeline; on an unexpected error answer 200 failed with the reason. |
| 2 | FORMULA | &nbsp;&nbsp;Python code | check product, industry and difficulty; build the ONE persona request (public product context only, a made-up company) |
| 3 | CONTROL | &nbsp;&nbsp;If | CONTROL: a valid request goes on to the model |
| 4 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 5 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | invent the fictional prospect (company, buyer, systems, 3 hidden pains, objections) as JSON |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 8 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | parse and validate the persona; write the voice agent's prompt (behaviour rules fixed here, not by the AI) and the 3-line brief |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: only a valid persona goes to the voice agent |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [DJ] LF | Disco Dojo | VPS call | load the persona into the ElevenLabs voice agent (PATCH on the VPS) and get the talk link |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async) |
| 12 | FORMULA | &nbsp;&nbsp;Python code | one answer from whichever step stopped the run |
| 13 | CONTROL | &nbsp;&nbsp;If | CONTROL: store only a prospect the agent really took |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: add row · dojo_prospects | 9a ACTION: add the prospect to dojo_prospects (the scorer reads the newest ready one) |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · [DJ] LF | Disco Dojo | VPS call | 9b ACTION: render the call pack PDF on the VPS (Alf's large-type format, locked in code) and send it to the chat; returns at once, the PDF follows in ~15 s |
| 16 | ACTION | &nbsp;&nbsp;Return HTTP response · 200 | RESPONSE: the brief, the talk link, or the reason it failed |
| 17 | CONTROL | &nbsp;&nbsp;On error |  |
| 18 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | On error: answer 200 failed + the reason (G29), then fail the job |
| 19 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Then fail the job so the daily Health check sees it |

## [DJ] WH | Disco Dojo | Score call

Disco Dojo: ElevenLabs post-call webhook in. Drill calls (17 Dec) are marked round by round against the hidden answers. Python counts what has one right answer (talk ratio, questions, stacking, first product mention); one AI call scores the call against Alf's house-style rules; Python checks the quotes and sends the scorecard on Telegram.

**Starts as:** workato_webhooks `new_event`
**Input:** none  
**Output:** none  
**Connections:** AI by Workato, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions, workato_webhooks

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · dojo_rubric | read the house-style rubric (dojo_rubric; edit the rules there) |
| 2 | ACTION | Data table: read rows · dojo_prospects | read the prospects (the newest ready one is this call's buyer) |
| 3 | ACTION | Data table: read rows · dojo_drills | 2b ACTION: read the drills (a drill call is marked against the newest ready one) |
| 4 | FORMULA | Python code | guard (secret, transcript event, our agent), pick the prospect, count talk ratio, open vs closed, stacked questions, first product mention, longest monologue; build the ONE judging request |
| 5 | CONTROL | If | CONTROL: only a real transcript from our agent, with the secret, gets scored |
| 6 | CONTROL | &nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | score the call against the house rules; pains uncovered, best and worst moment, 3 fixes |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 9 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 10 | FORMULA | &nbsp;&nbsp;Python code | parse the scores, drop any quote not in the transcript, overall score, write the scorecard |
| 11 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · [DJ] LF | Disco Dojo | VPS call | send Alf the scorecard on Telegram (Bob's bot, on the VPS; chat 1 = test, never sent) |
| 12 | ACTION | &nbsp;&nbsp;Data table: add row · dojo_sessions | store the session in dojo_sessions (metrics, scores, fixes, transcript) |
| 13 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async) |

## [DJ] SCH | Disco Dojo | Weekly progress

Disco Dojo: Fridays 17:00 UK, a plain-text trend per house rule from dojo_sessions to Telegram. No AI.

**Starts as:** Schedule `cron 0 17 * * 5 Europe/London`
**Input:** none  
**Output:** none  
**Connections:** Data tables, Python, Recipe functions, Scheduler

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · dojo_sessions | read the practice sessions |
| 2 | FORMULA | Python code | this week vs before, per rule; nothing if there were no real sessions this week |
| 3 | CONTROL | If | CONTROL: skip silently when there were no sessions this week |
| 4 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · [DJ] LF | Disco Dojo | VPS call | send the weekly progress on Telegram |
| 5 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger |

## [DJ] LF | Disco Dojo | VPS call

Calls the render service on the VPS for Disco Dojo: /dojo/agent loads a persona into the ElevenLabs voice agent, /dojo/notify sends Alf a Telegram message. Keys stay on the VPS.

**Starts as:** Recipe function `called by other recipes`
**Input:** path, body_json  
**Output:** status, result_json, error  
**Connections:** HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Retry a flaky call twice, then report it |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · POST #{_dp('{"pill_type": "output", "provider": "workato_recipe_function", "line": "trigger", "path": ["parameters", "path"]}')} | POST the render service on the VPS (/dojo/agent or /dojo/notify). The ElevenLabs key and Bob's bot token live there, never in Workato. |
| 3 | ACTION | &nbsp;&nbsp;Return result | Return the VPS answer as JSON |
| 4 | CONTROL | &nbsp;&nbsp;On error |  |
| 5 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Report the failure to the caller |

## Data tables

- **dojo_prospects**: prospect_id, created, product, industry, difficulty, company, persona, brief, prospect_json, talk_url, status, job_id
- **dojo_sessions**: conversation_id, created, prospect_id, company, duration_secs, metrics_json, scores_json, overall, pains_uncovered, fixes, best_quote, worst_quote, scorecard, transcript, chat, ai_path, job_id
- **dojo_rubric**: key, rule, good_looks_like, position
