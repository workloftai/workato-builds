# LinkedIn carousel: the recipes

Source text in, carousel PDF out. One AI call writes the slides; Python enforces the rules; a separate function renders the PDF; the final step returns it.

4 recipes, 32 steps: 2 AI, 3 formula/Python, 14 action, 13 control (2 probabilistic, 30 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /linkedin-carousel-v1/carousel` → **[CNT] API | LinkedIn carousel | Start** (request)
- `[CNT] API | LinkedIn carousel | Start` → **[CNT] LF | LinkedIn carousel** (async)
- `POST /linkedin-carousel-v1/carousel/result` → **[CNT] API | LinkedIn carousel | Result** (request)
- `[CNT] LF | LinkedIn carousel` → **[CNT] LF | Render carousel PDF** (waits)
- `[CNT] LF | LinkedIn carousel` → **[CMN] RF | Build Ledger | Log run** (async)

## [CNT] API | LinkedIn carousel | Start

POST /carousel {topic, source_text, audience?, handle?}: creates a carousel_runs row, starts LinkedIn carousel async, returns 202 with run_id. Collect with POST /carousel/result.

**Starts as:** API endpoint `POST /linkedin-carousel-v1/carousel`
**Input:** topic, source_text, audience, handle  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · carousel_runs | Create the run row (carousel_runs): run_id = this API job id, status running. |
| 2 | ACTION | Call recipe function (async) · [CNT] LF | LinkedIn carousel | Start LinkedIn carousel asynchronously; it writes the PDF link onto the run row. |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once (API Platform cuts sync jobs at 30 s). |

## [CNT] API | LinkedIn carousel | Result

POST /carousel/result {run_id}: returns the carousel run (status running | done | failed | not_found, pdf_url, checks).

**Starts as:** API endpoint `POST /linkedin-carousel-v1/carousel/result`
**Input:** run_id  
**Output:** status, run_id, topic, pdf_url, html_url, pages, checks, error, function_job_id  
**Connections:** API Platform, Data tables, Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · carousel_runs | Read the run rows (get_records ignores the column filter, gotcha G05; matched in Python). |
| 2 | FORMULA | Python code | pick the row for this run_id, map column ids to names |
| 3 | ACTION | Return HTTP response · 200 | Return the run. |

## [CNT] LF | LinkedIn carousel

Source text → LinkedIn carousel PDF. ONE Model Gateway call writes the slides; Python checks guarantee no em-dashes, word limits and no number that is not in the source; Render carousel PDF makes the 1080x1350 PDF. Planned with the Recipe Recipe.

**Starts as:** Recipe function `called by other recipes`
**Input:** topic, source_text, audience, handle, run_record_id  
**Output:** status, pdf_url, html_url, pages, checks, error_message  
**Connections:** AI by Workato, Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the pipeline; on any error record the failure on the run row and fail the job. |
| 2 | CONTROL | &nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 3 | AI | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | one Model Gateway call writes the slides (hook, 6 to 8 content, CTA) as JSON. Source trimmed to 12k chars. |
| 4 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 5 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 6 | FORMULA | &nbsp;&nbsp;Python code | parse the answer, no em-dashes, word limits, drop any number not in the source, 6 to 8 content slides |
| 7 | CONTROL | &nbsp;&nbsp;If | stop if the checks failed |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 9 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Mark the run failed with the check results |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Not enough slides survived the checks: fail the job with the reasons (caught below, written to the run row). |
| 11 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · [CNT] LF | Render carousel PDF | render the PDF (recipe function Render carousel PDF, which holds the render service connection) |
| 12 | CONTROL | &nbsp;&nbsp;If | stop unless the render says done |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Mark the run failed with the render error |
| 15 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Render failed: fail the job with the render error. |
| 16 | CONTROL | &nbsp;&nbsp;If |  |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Store the PDF link on the run row (carousel_runs) for the API caller |
| 18 | FORMULA | &nbsp;&nbsp;Python code | list the steps, real AI tokens and chars for the Build Ledger |
| 19 | ACTION | &nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 20 | ACTION | &nbsp;&nbsp;Return result | return the carousel PDF |
| 21 | CONTROL | &nbsp;&nbsp;On error |  |
| 22 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 23 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Mark the run failed with the reason |
| 24 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED after recording the error. |

## [CNT] LF | Render carousel PDF

Carousel JSON → render service /carousel-pdf → PDF link. Called by LinkedIn carousel.

**Starts as:** Recipe function `called by other recipes`
**Input:** carousel_json  
**Output:** status, pdf_url, html_url, pages, error  
**Connections:** HTTP (Render service), Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | HTTP request · POST /carousel-pdf | POST the checked carousel to the render service /carousel-pdf (weasyprint, 1080x1350 portrait, Workato deck look) and get back the PDF link. Always answers 200 with status done/failed. |
| 2 | ACTION | Return result | Return the PDF link |

## Data tables

- **carousel_runs**: run_id, status, topic, pdf_url, html_url, pages, checks, error, function_job_id
