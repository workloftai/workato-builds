# Diagram Builder: a brief in, a checked diagram out

A Workato recipe set that turns a short brief into one simple diagram in house style, and only lets it through when an
independent visual check scores it 4/5 or more on every point.

![The first diagram it made: how we use automation with AI](example.png)

## How it works

| Step | Role | What happens |
|---|---|---|
| Start (API) | Formula | Validate the brief, make a run id, record the run, start Run in the background, answer `accepted` |
| 1 | Formula | Check brand and format, trim the brief, build ONE model request |
| 2 | AI | ONE Model Gateway call drafts the words only: title, 3 to 6 stages (label, caption, icon), an optional band, up to 3 outcome chips |
| 3 | Formula | Python enforces the rules: word caps (captions 4 to 8 words), 3 to 6 stages, a fixed icon set, British spelling, no dashes, no number or number word the brief does not contain, no caption repeating its label |
| 4 | Action | The VPS draws it (HTML to PNG with Playwright) and sends it to the Graphics check recipe |
| 5 | Formula | Passed only if the check says PASS and every score is 4 or more; otherwise `needs_review` with the check's fixes |
| Result (API) | Action | Read the run's state: running, passed, needs_review, refused or failed, the PNG link and the scores |

The model never chooses colours, sizes or layout. Code does, so every diagram looks like the house style.

One redraft: when a draft comes back `needs_review`, the client (`dg.py make`) starts one redraft with the check's own fixes.
A redraft of a redraft is refused, and a person looks at it instead.

## Run it

```
python3 dg.py make --brief "How a village bakery handles a custom cake order. Simple." --audience "LinkedIn readers" --out cake.png
python3 dg.py make --test --brief "..."   # the whole pipeline, no Build Ledger row
python3 dg.py make --fail --brief "..."   # forced failure: proves the catch and alert path without paging anyone
```

## What we changed from the plan, and why

- **Portrait by default (1080x1350).** The first layout was 16:9 with five columns. The Graphics check scored it 3 out of 5 for
  reading on a phone, twice. The same content as a portrait stack scored 5. Landscape stays for decks.
- **The layout fills the page.** Type and spacing are fitted to the free height in the browser, so three stages get big type and six
  still fit above the logo. At five or six stages, or when the check says the text is hard to read, a compact mode drops the
  subtitle. A six-step diagram that scored 3 now passes.
- **Safe retries.** Rendering is idempotent per run (a retry never runs the check twice), alerts are idempotent per job, and a
  failed save fails the job, so a run never sits on "running".
- **Run state on the VPS, not a data table.** Our workspace is at Workato's 100 data table limit, so each run is one small JSON file
  behind start, finish and result routes.
- **Render and check in one VPS call,** so the image never passes through Workato.

## Limits

- One brand so far (Workloft). Other palettes are next.
- v1.1: a caption that repeats its label ("Request / A request comes in", as in the example above) is now rejected by Python and redrafted.

## Files

- `build_recipe.py` writes the four recipes (Start, Run, Result, VPS call). Run it, lint, push.
- `py/` the Python steps. `vps/diagram.py` the renderer and run-state routes. `dg.py` the client.
- `RECIPES.md` the recipe view, generated from the live recipes.
