# Podcast on demand

Every topic-explainer podcast our agent makes for me is now a Workato job.

The agent writes a plain-English source doc and calls `POST /podcast/start` (title, focus, format, source text). The recipe saves a run row, starts the worker in the background and returns a run id straight away, because an episode takes minutes and Workato's API calls time out at 30 seconds.

**Podcast on demand | Make episode** (the worker):
1. ACTION: start a Gemini Notebook episode on our own render service.
2. Long-poll until it is ready (each call waits up to 110 seconds, with a 30-minute deadline).
3. Save the run row (done with the MP3 link, or failed with the reason).
4. ACTION: email me the link, or the reason it failed.
5. ACTION: log the job to the Build Ledger (which steps were workflow, which were actions).

`POST /podcast/result` returns the status and the MP3 link. The agent polls it and sends me the episode.

Honest note: Gemini Notebook makes the audio, driven by an unofficial CLI on our own server. Workato orchestrates, stores the run, emails and logs. There are no AI calls inside Workato. First real job: 3 minutes 3 seconds end to end, 6 steps (2 workflow, 4 action), an 84-second episode.

- `build_recipe.py`: the builder (worker, start API, result API).
- `py/pick_run.py`: the Python step the result API uses.
- `pod.py`: the client (`start`, `wait`).
- `RECIPES.md`: every recipe, trigger and step, generated from the live recipe JSON.

Personal builds, not official Workato content. Workspace IDs, API handles, connection folders, keys and the render service address are left out; set your own.
