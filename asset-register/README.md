# Asset register, weekly review and practice radar

One Workato data table with a row for every asset we run: recipes, cron automations and MCP servers (388 rows on 24 Dec 2026).
Scheduled recipes keep it current, a Monday review checks it against best practice, and a weekly radar says which assets a new
release or security advisory affects. Write-up: https://workloft.ai/ships/own-stack-asset-register-2026-12-24.html

What runs:
- **Register (6 recipes, no AI).** A scheduled recipe refreshes every recipe daily from the Workato Developer API (with
  `exclude_code`, which took a page from 4 MB to 170 KB). A small collector posts cron jobs and MCP servers to an API recipe,
  which hands the snapshot to an async function. The sync refuses to write past 1,000 rows rather than risk duplicates.
- **Weekly review (4 recipes, no AI).** Monday 07:00 London: reads the register, fetches every recipe's code into Python, runs the
  automatic checks and keeps `asset_findings` current (new / still open / fixed / accepted). Rule on/off, severity and thresholds
  live in the `asset_rules` table; each run saves a row in `asset_reviews`.
- **Practice radar (1 recipe, 1 AI call).** Items collected weekly (MCP spec and SDK releases, GitHub advisories, Claude Code
  releases, the Workato changelog) go to ONE Model Gateway call that scores each 0 to 3 against live assets. Python keeps only items
  we sent and asset ids that exist, so the model cannot invent either. Capped at 20 items to stay inside the 30 s API limit; 12-week dedupe.

Gotchas we hit: data table text cells cap at 10,000 characters, and an HTTP body can arrive JSON-encoded twice by the time it reaches
a Python step.

Files: `build_recipe.py` (register recipes), `build_review.py` (review recipes), `build_radar.py` (radar recipe), `py/` (the
Python steps: `reconcile.py`, `summary.py`, `facts.py`, `review.py`, `latest.py`, `radar_prepare.py`, `radar_finish.py`).
`RECIPES.md` is generated from the live recipe JSON. Personal build, not official Workato content.
