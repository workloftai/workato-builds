# Recipe router

Before our assistant agent (Bob) acts on a request, a Workato recipe decides what kind of job it is:

- **USE**: an existing recipe in our library does it; here is how to run it.
- **CHANGE**: an existing recipe is the right home but needs changing.
- **NEW**: nothing fits, so plan a new recipe first (with our Recipe Recipe).
- **NONE**: not a recipe job (a question, chat, a decision).

It exists because the agent once built a tool as loose scripts when it should have been a recipe, and nobody noticed until after it
shipped.

## How it works

| Piece | What it does |
|---|---|
| API Route (sync) | reads the recipe library, ONE Model Gateway call returns `{verdict, recipe_name, reason}`, Python checks the recipe really exists (a made-up name becomes NEW, with the reason) and attaches how to run it from the library, logs the decision |
| API Outcome | records whether the agent followed the verdict, and what it did instead if not |
| Weekly (Mondays) | last 7 days: verdict counts, follow-through, override reasons, new recipe asks; one line on the team board; an alert if follow-through drops under 80% |
| Agent hook | on every chat message: call Route (4 s total deadline), show the verdict; on any failure or an unknown verdict, fall back to the old keyword matcher |
| Reply guard | in the session and chat that got the verdict, the agent's first real reply must start with a line like `Recipe: Deck Builder` or `No recipe: question` (markdown around it is fine); that line is checked against the verdict and recorded. A denied reply is recorded, so the "did you actually reply?" safety net doesn't count it as sent |
| Build gate | for 2 hours after a NEW or CHANGE verdict, in the same session, creating a new script outside the recipe folders is blocked until a recipe plan exists (with a logged override) |

On any error the recipes alert with the recipe and job links, then stop with an error so the job shows as failed; an API caller gets
the error at once and the agent falls back to keywords.

Example (fictional): "Change the Deck Builder so every deck also gets a one-page PDF summary" gives
`CHANGE: Deck Builder. Reason: The existing deck recipe needs a one-page PDF summary added.`

## Numbers

End to end through API Platform: p50 2.6 s, p95 about 4.2 s over 10 calls, so the hook falls back to keywords for roughly one message in
ten to twenty. The router fails open: it can slow a reply down, never stop one.

## Files

`build_recipe.py` (the six recipes), `py/` (the Python steps), `vps/router.py` (board line and alerts), `bob/` (the agent-side hook,
reply guard and build gate), `rr.py` (the client). The builder reuses step helpers from other builds in our workspace; read it as a
reference. Full step view: [RECIPES.md](RECIPES.md).
