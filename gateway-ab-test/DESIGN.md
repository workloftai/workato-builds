# Model Gateway A/B: straight through vs recipe (started 4 Dec 2026, Alfred's ask)

Question: for the same job, is it better to send everything straight to the Model Gateway (agent style),
or to run it as a recipe that does the deterministic parts itself and calls the gateway only for judgement?
Measured on: 1. speed, 2. token spend / cost, 3. accuracy / quality.

## Job
Support-ticket triage for a fictional retailer ("Kestrel Outdoor"): category, sentiment, order_id,
refund_amount, priority, escalate, plus a draft reply. Rules in RULES.md.

## Paths
- A. Straight through: Bob POSTs the ticket + all of RULES.md to the gateway; the LLM returns all 7 fields in one call.
- B. Recipe: Bob POSTs the ticket to a Workato API Platform endpoint (like an agent calling a tool). The recipe
  extracts order_id and refund_amount with formulas, calls the gateway once for category + sentiment + reply,
  then computes priority and escalate with formulas, and returns the same 7 fields.

## Fairness controls
- Same 20 tickets for both; tickets + answer key + rules written and hashed BEFORE any run (FROZEN.sha256).
- Same gateway key (WORKATO_GW_KEY_RECIPE = the recipe's own connection key), same route (demo-by-team),
  so the same model answers both. Same params (max_tokens, reasoning_effort).
- Same wording for the judgement-field definitions in both prompts.
- 3 runs per ticket per path, interleaved A,B,A,B... Report medians (and p90).
- Speed = wall clock as seen by the caller, end to end. For B this includes API Platform + recipe job overhead.
  Gateway-only latency also logged for both.
- Tokens = gateway usage per call. Cost at list price for the model that answered. Workato task/API costs noted separately.
- Accuracy: structured fields scored exact-match vs answer_key.json (per field). Replies scored blind by a
  different model (Claude via Anthropic API, A/B order shuffled, labels hidden). Alfred spot-checks 5.
- Known bias, stated up front: deterministic fields in B are formulas, so they should be ~100% by design. That is
  the point being tested (does the LLM get them right when asked?), not a hidden advantage.
