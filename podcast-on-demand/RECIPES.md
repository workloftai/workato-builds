# Podcast on demand: the recipes

I send a plain-English source doc; the recipe starts a Gemini Notebook episode on our own render service, long-polls until it is ready, saves the run, emails me the link and logs the job to the Build Ledger. Async API: start returns a run id at once, result returns the MP3. No AI calls inside Workato.

3 recipes, 9 steps: 0 AI, 1 formula/Python, 8 action, 0 control.

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /podcast-v1/podcast/start` → **Podcast API** (request)
- `Podcast API` → **Podcast on demand | Make episode** (async)
- `POST /podcast-v1/podcast/result` → **Podcast result API** (request)

## Podcast radar: research to podcast

Podcast radar: research text in, podcast MP3 out, link emailed. Gemini Notebook Audio Overview when its login is alive, else Claude/Kimi script + Cartesia voices. Callable from the weekly radar recipe.

**Starts as:** Recipe function `called by other recipes`
**Input:** research_text, title, source_urls, focus, format, length, engine, email_to  
**Output:** status, mp3_url, engine, fallback, duration_s, notebook_id, podcast_id, error  
**Connections:** Gmail (My Gmail account), HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | HTTP request · POST /podcast | Create notebook, add sources, generate the Audio Overview, download, convert to MP3. wait=true holds the request until done/failed (up to 25 min). Retries off so a timeout never makes a second notebook. |
| 2 | ACTION | Gmail: send_mail | Deliver: MP3 link on success, the reason on failure (never a silent miss). Flags when the Gemini Notebook login has expired and the fallback voices were used. |
| 3 | ACTION | Return result | Hand the result back to the caller (the weekly radar recipe or a manual test). |

## Podcast API

POST /podcast/start {title, focus, format, source_text, email_to}: run row, worker async, 202 {run_id}.

**Starts as:** API endpoint `POST /podcast-v1/podcast/start`
**Input:** title, focus, format, source_text, email_to  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · podcast_runs | Create the run row: run_id = this API job id, status running |
| 2 | ACTION | Call recipe function (async) · Podcast on demand | Make episode | Start the worker asynchronously (the podcast takes 5 to 10 minutes) |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once |

## Podcast result API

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
