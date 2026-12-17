# Video script: the recipes

A staged recipe that stops to ask a human between stages: script from demo notes, revise with notes, then LinkedIn post copy from the final transcript. One data table row holds the state.

4 recipes, 35 steps: 2 AI, 5 formula/Python, 17 action, 11 control (2 probabilistic, 33 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /video-script-v1/video/start` → **[CNT] API | Video script | Start** (request)
- `[CNT] API | Video script | Start` → **[CNT] LF | Video script | Stage** (async)
- `POST /video-script-v1/video/next` → **[CNT] API | Video script | Next** (request)
- `[CNT] API | Video script | Next` → **[CNT] LF | Video script | Stage** (async)
- `POST /video-script-v1/video/result` → **[CNT] API | Video script | Result** (request)
- `[CNT] LF | Video script | Stage` → **[CMN] RF | Build Ledger | Log run** (async)

## [CNT] API | Video script | Start

POST /video/start {context_json, input_text, topic}: new video_runs row, stage script async, 202 {run_id}.

**Starts as:** API endpoint `POST /video-script-v1/video/start`
**Input:** context_json, input_text, topic  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · video_runs | Create the run row: run_id = this API job id, stage script, status running |
| 2 | ACTION | Call recipe function (async) · [CNT] LF | Video script | Stage | Start stage script asynchronously |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once |

## [CNT] API | Video script | Next

POST /video/next {run_id, stage: revise|post|proof, input_text}: starts the next stage async, 202.

**Starts as:** API endpoint `POST /video-script-v1/video/next`
**Input:** run_id, stage, input_text  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · video_runs | Read the run rows (filter in Python, G05) |
| 2 | FORMULA | Python code | find this run's row and record id |
| 3 | CONTROL | If | Only start a stage for a known run that is not already running |
| 4 | ACTION | &nbsp;&nbsp;Data table: update row · video_runs | Mark the run running for this stage |
| 5 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CNT] LF | Video script | Stage | Start the stage asynchronously |
| 6 | ACTION | &nbsp;&nbsp;Return HTTP response · 202 | Accepted |
| 7 | CONTROL | &nbsp;&nbsp;Else |  |
| 8 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 202 | Not started |

## [CNT] API | Video script | Result

POST /video/result {run_id}: status needs_input | done | running | failed, plus script, post, questions, checks.

**Starts as:** API endpoint `POST /video-script-v1/video/result`
**Input:** run_id  
**Output:** status, run_id, stage, topic, script_md, post_text, questions, checks, error, versions_json  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · video_runs | Read the run rows (filter in Python, G05) |
| 2 | FORMULA | Python code | this run's row (versions_json = number of script versions) |
| 3 | ACTION | Return HTTP response · 200 | Return the run |

## [CNT] LF | Video script | Stage

Staged video script (house rule H06): stage script | revise | post. Python builds ONE Model Gateway request per stage from the run row; Python checks (no em-dashes, no trailer lines, only real UI labels, no money on dashboard beats, length vs target, post numbers only from the transcript). Bob asks Alfred between stages.

**Starts as:** Recipe function `called by other recipes`
**Input:** run_id, stage, input_text, context_json, run_record_id  
**Output:** status, stage, script_md, post_text, questions, checks  
**Connections:** AI by Workato, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the stage; on any error mark the run failed and fail the job. |
| 2 | ACTION | &nbsp;&nbsp;Data table: read rows · video_runs | read video_runs (the run row holds the context and the current script) |
| 3 | FORMULA | &nbsp;&nbsp;Python code | load the run state and build the ONE gateway request for this stage |
| 4 | CONTROL | &nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 5 | AI | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | one Model Gateway call for this stage (script, revise or post), JSON out |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 8 | FORMULA | &nbsp;&nbsp;Python code | parse, fix dashes, check UI labels / trailer lines / money / length / numbers, render markdown |
| 9 | CONTROL | &nbsp;&nbsp;If | the answer did not parse or had no beats |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · video_runs | Mark the run failed with the reasons |
| 11 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Fail the job |
| 12 | CONTROL | &nbsp;&nbsp;If | Save: the post stage writes post_text only; script stages write the script and its version history |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · video_runs | Save the post copy on the run row |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · video_runs | Save the script version on the run row |
| 16 | FORMULA | &nbsp;&nbsp;Python code | list the steps, real AI tokens and chars for the Build Ledger |
| 17 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this stage to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 18 | ACTION | &nbsp;&nbsp;Return result | Return the stage output and what Bob must ask Alfred |
| 19 | CONTROL | &nbsp;&nbsp;On error |  |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · video_runs | Mark the run failed |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED after recording the error |

## Data tables

- **video_runs**: run_id, status, stage, topic, context_json, script_md, script_json, versions_json, post_text, questions, checks, error, function_job_id
