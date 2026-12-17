# Podcast on demand: the recipes

I send a plain-English source doc; the recipe starts a Gemini Notebook episode on our own render service, long-polls until it is ready, saves the run, emails me the link and logs the job to the Build Ledger. Async API: start returns a run id at once, result returns the MP3. No AI calls inside Workato.

3 recipes, 27 steps: 0 AI, 1 formula/Python, 19 action, 7 control (0 probabilistic, 27 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `[CNT] LF | Podcast on demand | Make episode` → **[CMN] RF | Build Ledger | Log run** (async)
- `[CNT] LF | Podcast on demand | Make episode` → **[CMN] RF | Build Ledger | Log run** (async)
- `POST /podcast-v1/podcast/start` → **[CNT] API | Podcast on demand | Start** (request)
- `[CNT] API | Podcast on demand | Start` → **[CNT] LF | Podcast on demand | Make episode** (async)
- `POST /podcast-v1/podcast/result` → **[CNT] API | Podcast on demand | Result** (request)

## [CNT] LF | Podcast on demand | Make episode

Podcast on demand: Bob's source doc in, Gemini Notebook podcast out, link emailed to Alf, run logged to the Build Ledger. Started by Podcast API (POST /podcast/start), polled via POST /podcast/result.

**Starts as:** Recipe function `called by other recipes`
**Input:** run_id, run_record_id, title, focus, format, source_text, email_to  
**Output:** status, mp3_url, podcast_id, error  
**Connections:** Data tables, Gmail (My Gmail account), HTTP (Render service), Recipe functions, Variables

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job; on any error mark the run failed and fail the job. |
| 2 | ACTION | &nbsp;&nbsp;HTTP request · POST /podcast | render service POST /podcast (no wait). Gemini Notebook only: makes the notebook, adds the source doc, starts the Audio Overview. Retries off so a timeout never makes a second notebook. |
| 3 | ACTION | &nbsp;&nbsp;Variables: declare_variable | WORKFLOW: pod_status = the status the start call returned (queued) |
| 4 | ACTION | &nbsp;&nbsp;Variables: declare_variable | WORKFLOW: poll deadline = now + 30 minutes (epoch seconds) |
| 5 | CONTROL | &nbsp;&nbsp;Repeat | CONTROL: repeat the long-poll until done, failed or past the deadline |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · GET /podcast/#{_dp('{"pill_type": "output", "provider": "rest", "line": "start_podcast", "path": ["response", "podcast_id"]}')}?wait_s=110 | 4a ACTION: long-poll GET /podcast/<id>?wait_s=110 (the service holds the request until done/failed or 110 s, under the HTTP timeout) |
| 7 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | 4b WORKFLOW: store the latest status for the loop condition |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Repeat while |  |
| 9 | CONTROL | &nbsp;&nbsp;If | WORKFLOW: done or not? (a formula, not the model) |
| 10 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · podcast_runs | save the result on the run row |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Gmail: send_mail | email Alf the MP3 link, or the reason it failed (never a silent miss) |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job (done) to the Build Ledger (async, one task): which steps were WORKFLOW or ACTION. No AI tokens: Gemini Notebook does the generation as an outside service. |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the result to the caller |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · podcast_runs | save the failure on the run row |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Gmail: send_mail | email Alf the MP3 link, or the reason it failed (never a silent miss) |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job (failed) to the Build Ledger (async, one task): which steps were WORKFLOW or ACTION. No AI tokens: Gemini Notebook does the generation as an outside service. |
| 18 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | Return the result to the caller |
| 19 | CONTROL | &nbsp;&nbsp;On error |  |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · podcast_runs | Mark the run failed |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED after recording the error |

## [CNT] API | Podcast on demand | Start

POST /podcast/start {title, focus, format, source_text, email_to}: run row, worker async, 202 {run_id}.

**Starts as:** API endpoint `POST /podcast-v1/podcast/start`
**Input:** title, focus, format, source_text, email_to  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · podcast_runs | Create the run row: run_id = this API job id, status running |
| 2 | ACTION | Call recipe function (async) · [CNT] LF | Podcast on demand | Make episode | Start the worker asynchronously (the podcast takes 5 to 10 minutes) |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once |

## [CNT] API | Podcast on demand | Result

POST /podcast/result {run_id}: status running | done | failed | not_found, mp3_url, error.

**Starts as:** API endpoint `POST /podcast-v1/podcast/result`
**Input:** run_id  
**Output:** status, run_id, title, mp3_url, podcast_id, error, created_at, finished_at  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · podcast_runs | Read the run rows (filter in Python, G05) |
| 2 | FORMULA | Python code | this run's row |
| 3 | ACTION | Return HTTP response · 200 | Return the run |

## Data tables

- **podcast_runs**: run_id, title, focus, format, status, mp3_url, podcast_id, error, created_at, finished_at, function_job_id
