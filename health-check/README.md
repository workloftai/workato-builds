# Health: run everything

One call checks that the whole Workato lab still works. A local script (`hc.py`) takes a snapshot and the Workato recipe
**Health | Run everything** judges it with fixed rules (no AI), keeps a table of open issues and emails only when something new breaks.

What the snapshot covers:
- every live recipe: is it running, and did its last job work (plus 3+ failures in 24 h even if it recovered)
- every Workato connection those recipes use: still signed in
- each build's saved tests (`qa.json`, cases marked `"daily": true`), e.g. a result endpoint asked for a run that doesn't exist must answer `not_found`
- open watchdog alerts
- the other daily checks: did they run in the last 26 h, and what did they find

Files: `build_recipe.py` (generates the recipe JSON), `py/checks.py` (the rules; the recipe's Python step and the local run share it),
`hc.py` (snapshot, run, local, tests), `wkapi.py` (tiny Developer API helper). Personal build, not official Workato content.
