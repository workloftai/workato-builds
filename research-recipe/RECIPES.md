# Research Recipe: the recipes

When I ask for deep research on a work topic, Bob calls this recipe first. It reads my Research playbook doc and makes one AI call, then Python builds the scope line, a paste-ready prompt for my internal work agent, the brief for Bob's public research agent, search terms for my call notes and the report outline. The house rules live in code, not in the prompt.

1 recipes, 19 steps: 2 AI, 3 formula/Python, 6 action, 8 control (2 probabilistic, 17 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /research-v1/plan` → **[RES] API | Research | Plan deep research** (request)
- `[RES] API | Research | Plan deep research` → **[CMN] RF | Build Ledger | Log run** (async)

## [RES] API | Research | Plan deep research

Research Recipe: POST /research-v1/plan {topic, audience, have, slug} reads the Research playbook doc, makes ONE Model Gateway call, and returns a guided deep-research plan for Bob: scope line, paste-ready Otto prompt, Rhea brief, Plaud terms, slug and report outline. House rules are enforced in Python. Logged to the Build Ledger.

**Starts as:** API endpoint `POST /research-v1/plan`
**Input:** topic, audience, have, slug  
**Output:** status, scope_line, otto_prompt, rhea_brief, plaud_terms, slug, report_outline, plan_json, error  
**Connections:** AI by Workato, API Platform, HTTP (Workato AI Gateway), Python, Recipe functions, google_drive (My Google Drive account)

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole job |
| 2 | FORMULA | &nbsp;&nbsp;Python code | topic present, sizes capped, fallback slug (Python, not the model) |
| 3 | CONTROL | &nbsp;&nbsp;If | CONTROL: valid request? (a formula) |
| 4 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;google_drive: export_file | Google Drive export the Research playbook doc as plain text (the doc is the rule) |
| 5 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | merge the request with the playbook text into the model input |
| 6 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Monitor (try) | Model Gateway first, AI by Workato if it fails (ai_fallback.py) |
| 7 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;HTTP request · Model Gateway /v1/chat/completions | ONE Model Gateway call plans the research (scope, Rhea questions, Otto asks, Plaud terms, risk areas) as JSON |
| 8 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;On error |  |
| 9 | AI | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;AI by Workato | FALLBACK (AI by Workato): only runs if 'ask_gateway' (Model Gateway) failed. Same chat request. |
| 10 | FORMULA | &nbsp;&nbsp;&nbsp;&nbsp;Python code | parse the plan, enforce counts (G17), build the Otto prompt and Rhea brief from fixed templates |
| 11 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | CONTROL: did the model return a usable plan? (a formula) |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (async) · [CMN] RF | Build Ledger | Log run | log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Return the plan to Bob |
| 14 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | No usable plan: say why |
| 16 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 17 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Invalid request: say why |
| 18 | CONTROL | &nbsp;&nbsp;On error |  |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return HTTP response · 200 | Any error: retried twice, then reported (never silent) |
