# Gateway A/B test, recipe path: the recipes

Path B of the experiment: the recipe extracts IDs and amounts and applies the rules in Python, and asks the Model Gateway only for category, sentiment and the reply.

1 recipes, 3 steps: 1 AI, 1 formula/Python, 1 action, 0 control (1 probabilistic, 2 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /triage-ab-test-v1/triage` → **[MG] API | Ticket triage AB test (recipe path)** (request)

## [MG] API | Ticket triage AB test (recipe path)

Gateway A/B test, path B. API Platform POST /triage. The Model Gateway does judgement only (category, sentiment, reply); a Python step does the deterministic fields (order_id, refund_amount, priority, escalate).

**Starts as:** API endpoint `POST /triage-ab-test-v1/triage`
**Input:** ticket_id, subject, body, customer_name, customer_tier  
**Output:** status, category, sentiment, order_id, refund_amount, priority, escalate, reply, model, prompt_tokens, completion_tokens, reasoning_tokens, gateway_latency_ms, parse_ok  
**Connections:** API Platform, HTTP (Workato AI Gateway), Python

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | AI | HTTP request · Model Gateway /v1/chat/completions | ask the Model Gateway (route demo-by-team) for category, sentiment and the draft reply |
| 2 | FORMULA | Python code | regex order_id + refund_amount, apply priority/escalate rules, read token usage |
| 3 | ACTION | Return HTTP response · 200 | Return all 7 triage fields + usage to the caller |
