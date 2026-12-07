# Playbook Keeper and Build Ledger

Two Workato builds that make a personal lab report on itself.

**Playbook Keeper | Find playbook**: any recipe calls it first with a line of text. It reads a registry data table, matches keywords with a formula, and makes one Model Gateway call only when the keywords don't settle it. If a playbook matches, it exports that Google Doc as plain text and returns it, so the calling recipe can put the rules in its own prompt.

**Build Ledger | Log run**: every recipe calls it once at the end of a job. It writes one row: each step tagged WORKFLOW (formula or Python), AI or ACTION, the measured AI tokens from the gateway, and an estimate of the tokens the workflow steps avoided (characters in and out divided by four, labelled as an estimate).

- `find-playbook/`: the builder script (`build_recipe.py`), the Python steps (`py/`), the prompt, and a small client (`pk.py`).
- `build-ledger/`: the builder script, the Python step, and `bl.py` (`log`, `summary --days N`, `rows`).
- `RECIPES.md`: every recipe, trigger and step, generated from the live recipe JSON.

The agent-side half (a Claude Code hook that injects the matching playbook into the agent's context) is in https://github.com/workloftai/ships/tree/main/code/playbook-keeper.

Personal builds, not official Workato content. Workspace IDs, API handles and keys are left out; set your own.
