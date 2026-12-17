# Discovery Dojo

Practise discovery calls out loud. A recipe invents a fictional buyer, you talk to them by voice (an ElevenLabs agent), and when you hang up another recipe scores the call against your own discovery rules and sends you a scorecard.

Four recipes:
- **New prospect** (API): one AI call invents a fictional company and buyer (role, systems, three hidden pains, objections, the phrases that earn the demo). Python checks the JSON, the persona is loaded into the voice agent, and you get a three-line brief plus a link to start talking. The hidden pains are not in the brief: the buyer only reveals each one to a good open question.
- **Score call** (webhook): the voice platform posts the transcript when the call ends. Python counts what has one right answer: talk ratio, questions (open, closed, other), stacked questions, when the product was first mentioned, longest monologue. One AI call then scores each house rule (0 to 100), says which hidden pains were uncovered, quotes the best and worst moment and writes three better questions. Python drops any quote that isn't in the transcript.
- **Weekly progress** (scheduler): a plain-text trend per rule every Friday. No AI.
- **VPS call** (function): the only route to the small service that holds the voice platform key and the chat bot token, so neither is stored in Workato.

Files:
- `build_recipe.py` generates the recipe JSON (pushed with Workato's `wk` CLI).
- `setup.py` creates the data tables, seeds the rubric (house-style rules only) and creates the voice agent once.
- `py/`: the Python steps (`prospect_prep`, `prospect_finish`, `prospect_respond`, `score_prep`, `score_finish`, `weekly`).
- `vps/dojo.py`: the two VPS routes (load a persona into the agent, send a message; chat id `1` is a test chat and never sends).

Fictional prospects only: no real customer names or data go to the model or the voice platform.
Personal build, not official Workato content.
