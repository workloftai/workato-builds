# Research Recipe

When I ask for deep research on a work topic, our agent (Bob) calls this recipe first. It turns one question into a plan for two research tracks that run side by side: one inside my company's systems, one on public sources.

`POST /research-v1/plan` takes the topic (exactly as I asked it), the audience, what we already have and an optional project slug. About 10 seconds later it returns:

- a scope line: what the research IS and what it is NOT (so nothing creeps in that I didn't ask about)
- a paste-ready prompt for my internal work agent (Slack, Gong, Highspot, Confluence, Google Docs)
- the brief for Bob's public research agent
- search terms for my recorded call notes
- the project slug and a fixed six-part report outline

**Research | Plan deep research** (sync API):
1. WORKFLOW: Python checks the request, caps sizes and makes a fallback slug.
2. ACTION: Google Drive exports my Research playbook doc as text. The doc is the rulebook, so editing it changes the next plan.
3. WORKFLOW: Python builds the model input from the request and the playbook.
4. AI: one Model Gateway call returns the plan as JSON (scope, questions, asks, search terms, risk areas).
5. WORKFLOW: Python enforces the counts, strips numbering and dashes, and builds the internal prompt and the public brief from fixed templates. The house rules live here, not in the prompt: which systems to search, source and date for every item, approved or confidential, what not to say, public sources only.
6. ACTION: log the job to the Build Ledger.
7. Return the plan. Invalid input, an unusable plan or any error returns 200 with status failed and the reason.

Honest notes: first tests took about 10 seconds and 2,600 tokens a run. The first run numbered its own items twice and invented an account name in the search terms, so Python now strips numbering and the prompt limits search terms to words from the request.

- `build_recipe.py`: the builder.
- `prompts.py`: the system prompt (no apostrophes or newlines; it sits in a Ruby single-quoted string).
- `py/validate.py`, `py/assemble.py`: the Python steps.
- `rr.py`: the client (`plan "<topic>" --audience --have --slug`).
- `RECIPES.md`: every step, generated from the live recipe JSON.

Personal builds, not official Workato content. Workspace IDs, API hosts, the playbook doc ID, connection folders and keys are left out; set your own.
