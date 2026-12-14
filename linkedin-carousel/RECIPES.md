# LinkedIn carousel: the recipes

Source text in, carousel PDF out. One AI call writes the slides; Python enforces the rules; a separate function renders the PDF; the final step returns it.

4 recipes, 29 steps: 1 AI, 3 formula/Python, 14 action, 11 control (1 probabilistic, 28 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /linkedin-carousel-v1/carousel` → **LinkedIn carousel API** (request)
- `LinkedIn carousel API` → **LinkedIn carousel** (async)
- `POST /linkedin-carousel-v1/carousel/result` → **LinkedIn carousel result API** (request)
- `LinkedIn carousel` → **Render carousel PDF** (waits)
- `LinkedIn carousel` → **Build Ledger | Log run** (async)

## LinkedIn carousel API

POST /carousel {topic, source_text, audience?, handle?}: creates a carousel_runs row, starts LinkedIn carousel async, returns 202 with run_id. Collect with POST /carousel/result.

**Starts as:** API endpoint `POST /linkedin-carousel-v1/carousel`
**Input:** topic, source_text, audience, handle  
**Output:** status, run_id, message  
**Connections:** API Platform, Data tables, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: add row · carousel_runs | Create the run row (carousel_runs): run_id = this API job id, status running. |
| 2 | ACTION | Call recipe function (async) · LinkedIn carousel | Start LinkedIn carousel asynchronously; it writes the PDF link onto the run row. |
| 3 | ACTION | Return HTTP response · 202 | Accepted: return the run id at once (API Platform cuts sync jobs at 30 s). |

## LinkedIn carousel result API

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

## LinkedIn carousel

Source text → LinkedIn carousel PDF. ONE Model Gateway call writes the slides; Python checks guarantee no em-dashes, word limits and no number that is not in the source; Render carousel PDF makes the 1080x1350 PDF. Planned with the Recipe Recipe.

**Starts as:** Recipe function `called by other recipes`
**Input:** topic, source_text, audience, handle, run_record_id  
**Output:** status, pdf_url, html_url, pages, checks, error_message  
**Connections:** Data tables, HTTP (Workato AI Gateway), Python, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the pipeline; on any error record the failure on the run row and fail the job. |
| 2 | AI | &nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | one Model Gateway call writes the slides (hook, 6 to 8 content, CTA) as JSON. Source trimmed to 12k chars. |
| 3 | FORMULA | &nbsp;&nbsp;Python code | parse the answer, no em-dashes, word limits, drop any number not in the source, 6 to 8 content slides |
| 4 | CONTROL | &nbsp;&nbsp;If | stop if the checks failed |
| 5 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Mark the run failed with the check results |
| 7 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Not enough slides survived the checks: fail the job with the reasons (caught below, written to the run row). |
| 8 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · Render carousel PDF | render the PDF (recipe function Render carousel PDF, which holds the render service connection) |
| 9 | CONTROL | &nbsp;&nbsp;If | stop unless the render says done |
| 10 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Mark the run failed with the render error |
| 12 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Render failed: fail the job with the render error. |
| 13 | CONTROL | &nbsp;&nbsp;If |  |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Store the PDF link on the run row (carousel_runs) for the API caller |
| 15 | FORMULA | &nbsp;&nbsp;Python code | list the steps, real AI tokens and chars for the Build Ledger |
| 16 | ACTION | &nbsp;&nbsp;Call recipe function (async) · Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 17 | ACTION | &nbsp;&nbsp;Return result | return the carousel PDF |
| 18 | CONTROL | &nbsp;&nbsp;On error |  |
| 19 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If |  |
| 20 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · carousel_runs | Mark the run failed with the reason |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | End the job as FAILED after recording the error. |

## Render carousel PDF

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
