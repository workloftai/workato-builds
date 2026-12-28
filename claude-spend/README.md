# Claude spend daily

One line a day on what our Claude API calls cost, and an alert before the monthly limit. It was built the day the API credit ran out
without anyone noticing.

Every morning at 07:15 (London) a Workato recipe:

1. asks the VPS for yesterday's figures from our own meter (every Claude call is logged by caller, and priced from the model price list
   the router already keeps),
2. checks two limits in Python: a day over $10, or the month to date over 80% of the $110 monthly limit,
3. appends one line to a Google Doc, for example
   `1999-01-01: $3.21 metered over 120 calls (0.45M tokens, 40% from cache). Top: demo-agent $2.50, demo-batch $0.71. Month to date: $12.34 of $110.`
   (fictional figures, from the test mode),
4. raises an alert (a Bob-owned board item that escalates to Alfred) when a limit trips, and clears it when it doesn't.

No AI calls. The doc write happens at most once per date, so a re-run never posts twice. If the job fails, the catch block raises an
alert with the recipe and job links, then stops with an error.

## Why not the provider's usage API

The account is a personal one, which has no admin keys, so the usage and cost reports aren't available. Our own meter sees every call
and already knows which agent made it, which the provider's reports wouldn't tell us anyway.

## Recipes

| Recipe | What it does |
|---|---|
| REC Daily | 07:15 Europe/London, starts Run |
| LF Run | figures from the VPS, limits in Python, doc line, alert; on error, alert then fail |
| LF VPS call | the one HTTP connection to the VPS (the meter log, doc credentials and alert tool stay there) |
| API Run now | `POST /run {"test": "yes"}` runs on fictional figures: no doc write, no alert |

Full step view: [RECIPES.md](RECIPES.md). VPS side: `vps/spend.py`. The builder reuses step helpers from other builds in our
workspace, so read it as a reference rather than running it as is.
