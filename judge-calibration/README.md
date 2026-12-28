# Judge calibration

Can an AI judge predict a person's yes or no from the offer alone? This build measures it every day on real decisions, so a judge
that just says "yes" to everything can't hide behind a decent-looking agreement score.

The setup it runs on: an assistant agent (Bob) often ends a message with an offer ("Want me to email the rota to the shift leads now?")
and the person answers. Every new offer/reply pair gets:

1. **Label** (one Model Gateway call, the only step that sees the reply): ACCEPT, CHANGE, REJECT or OTHER (not an answer).
2. **Judge** (one Model Gateway call, never sees the reply): predicts ACCEPT or NOT from the offer plus the 6 most similar past
   offers and what the person actually said to them. The prep step checks the pair being judged is not in its own request.
3. **Metrics** (Python, no AI): over the last 60 judged pairs, agreement, Cohen's kappa (agreement corrected for chance) and how many
   of the person's nos and yeses the judge caught. CHANGE and REJECT count as NOT; OTHER is left out.

Every run sends one line to the team board, and the board keeps one per week (the first successful run of the week), for example
`judge agreed 53% on the last 60 calls, caught 3 of 31 nos and 29 of 29 yeses, said yes 95%, kappa 0.09`.
An alert is raised when kappa can't be measured, or when a job fails (with the recipe and job links). There is no kappa floor yet:
nothing is decided by this judge, and kappa about 0.1 is the known baseline, so a floor would alert every week. The line still
shows kappa and the yes-rate, so an always-yes judge stays visible. A floor comes back once a judge is used for decisions.

## Recipes (Workato, one project)

| Recipe | What it does |
|---|---|
| REC Daily | 07:00 Europe/London, starts Run |
| LF Run | read the table, ask the VPS for new pairs + similar past cases, Label, Judge, store, measure, send the board line; on any error, alert then fail |
| LF Label | one Model Gateway call: label the replies |
| LF Judge | one Model Gateway call: blind predictions |
| LF VPS call | the one HTTP connection to the VPS (the logs and the board key stay there) |
| API Run now | `POST /run {"test": "yes"}` runs it on fictional pairs (stored as is_test, never on the board) |

Full step-by-step view: [RECIPES.md](RECIPES.md). The VPS side is `vps/judge_cal.py` (reads the agent's session logs, picks similar
past cases with TF-IDF, writes the board line).

## Why two AI calls

The house rule is one AI call per job. Blind judging can't be one call: the labeller has to read the reply and the judge must not.
So each call is its own recipe function, and each job still makes one call.

## Background

Written up as a Workloft Ship: [An AI judge trained on our real calls still said yes](https://workloft.ai/ships/ai-judge-real-calls-2026-12-28.html).
The builder reuses step helpers from two other builds in our workspace, so it won't run as is; read it as a reference.
