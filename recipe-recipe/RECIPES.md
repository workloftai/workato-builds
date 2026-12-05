# The Recipe Recipe: the recipes

A recipe that plans recipes. Guidance rows from a data table, Python picks what applies, one AI call designs the blueprint, Python checks the plan.

1 recipes, 5 steps: 1 AI, 2 formula/Python, 2 action, 0 control.

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /recipe-recipe-v1/plan` → **Recipe Recipe** (request)

## Recipe Recipe

Bob runs this before building any Workato recipe. POST /plan {job, systems, volume, notes} returns a blueprint: trigger, steps tagged FORMULA or AI, error handling, config, cost, open questions. Guidance lives in data table recipe_guidance (one row per rule). Model Gateway does the design judgement only; Python enforces the house rules.

**Starts as:** API endpoint `POST /recipe-recipe-v1/plan`
**Input:** job, systems, volume, notes  
**Output:** status, parse_ok, blueprint_md, blueprint_json, checks, rule_count, model, prompt_tokens, completion_tokens, reasoning_tokens, gateway_latency_ms  
**Connections:** API Platform, Data tables, HTTP (Workato AI Gateway), Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Data table: read rows · recipe_guidance | read data table recipe_guidance (one row per best practice or gotcha). Add rows there, not here. |
| 2 | FORMULA | Python code | pick the rules that apply, read the job for rule-like signals, suggest a trigger |
| 3 | AI | HTTP request · Model Gateway /v1/chat/completions | Model Gateway designs the blueprint (steps tagged FORMULA / AI), JSON out |
| 4 | FORMULA | Python code | enforce the house rules on the blueprint, estimate cost, render markdown |
| 5 | ACTION | Return HTTP response · 200 | Return the blueprint to the caller (Bob) |

## Data tables

- **recipe_guidance**: rule_id, area, kind, rule, why, keywords, source, active
