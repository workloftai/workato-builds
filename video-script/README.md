# Video script (staged)

A recipe that stops to ask a human between stages, for scripting product demo videos.

- `POST /video/start {context_json, input_text}`: stage **script** (demo notes in; script, fact check and questions out)
- `POST /video/next {run_id, stage: revise|post, input_text}`: **revise** with the human's notes (every version kept), or **post** (final transcript in, LinkedIn post copy out)
- `POST /video/result {run_id}`: status `needs_input` / `done` / `running` / `failed`, plus the output and what to ask the human next

One data table row (`video_runs`) holds the state. Each stage is one **Model Gateway** call built by Python from that state
(`py/prepare.py`), then **Python** checks (`py/check.py`):
- every on-screen label in the script must be in the list of real UI labels (the model marks them `[[like this]]`)
- no money on dashboard beats, no trailer-style lines, no em dashes
- script length against the target time at 150 words a minute, beat timings in order
- every number in the post must be in the transcript, max 3 hashtags, no "link in the comments"

`video.py` is the client; `example-context.json` shows the context shape (a fictional company).
