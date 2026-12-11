# Animate story: the recipes

A one-paragraph story in, a short 3D animation out. AI plans the beats and writes the scene against a fixed animation kit; deterministic checks and a visual quality gate decide whether it ships, a render service runs headless Blender, and failed renders retry with the gate's fixes or fail honestly.

6 recipes, 85 steps: 4 AI, 0 formula/Python, 53 action, 28 control (4 probabilistic, 81 deterministic).

_Generated from the recipe JSON by `tools/docgen.py`._

## How the recipes connect

- `POST /animate-story-api-v1/animate` → **Animate story API** (request)
- `Animate story API` → **Animate story** (async)
- `Animate story` → **plan_beats** (waits)
- `Animate story` → **write_scene** (waits)
- `Animate story` → **render** (waits)
- `Animate story` → **quality_gate** (waits)
- `Animate story` → **write_scene** (waits)
- `Animate story` → **render** (waits)
- `Animate story` → **quality_gate** (waits)

## Animate story API

API Platform endpoint: POST story/style → accepts (202) and calls the Animate story recipe function. Token auth via the Animate story API collection.

**Starts as:** API endpoint `POST /animate-story-api-v1/animate`
**Input:** story, style, target_deck_url  
**Output:** status, message  
**Connections:** API Platform, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | Call recipe function (async) · Animate story |  |
| 2 | ACTION | Return HTTP response · 202 |  |

## Animate story

Callable recipe that creates an animation job and runs plan, write, stills render and quality gate, ending at awaiting_approval.

**Starts as:** Recipe function `called by other recipes`
**Input:** story, style, target_deck_url  
**Output:** job_id, status, stills_url, gate_verdict, gate_notes, fix_rounds, message, gate_score, best_round, scene_script  
**Connections:** Data tables, Recipe functions, Variables

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | Monitor (try) | Monitor the whole pipeline; on any error mark the job failed. |
| 2 | ACTION | &nbsp;&nbsp;Data table: add row · animation_jobs | Create the animation_jobs row (table 183885): job_id=job_context job_id, story/style/target_deck_url from trigger, status=new, fix_rounds=0, tokens_used=0, gpu_minutes=0, created_at/updated_at=now (UTC ISO-8601, own text columns). All later update steps target this row's Record ID. |
| 3 | ACTION | &nbsp;&nbsp;Variables: declare_variable | Job state: fix_rounds, tokens_used, gpu_minutes, stills_url, gate_verdict, gate_notes, last_scene (one declare step so update_variables can set several at once). Phase 3: best_score/best_round/best_scene/best_stills_url/best_verdict/best_notes keep the best-scoring round. |
| 4 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · plan_beats | Plan beats: calls child function plan_beats with story and style from the trigger parameters. Returns beat_plan (the normalized beats array as valid JSON text), tokens_used, status and error_message. beat_plan is written to the job row in step 12 and passed to write_scene and quality_gate; tokens_used is added to the tokens_used variable in step 11 and written to the job row in step 12. |
| 5 | ACTION | &nbsp;&nbsp;Variables: update_variables | Accumulate plan_beats tokens into tokens_used. |
| 6 | ACTION | &nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: beat_plan, status=planned, fix_rounds, tokens_used, gpu_minutes, updated_at=now. |
| 7 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · write_scene | Call write_scene function (mock) with the beat plan. |
| 8 | ACTION | &nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: scene_script, status=scene_written, fix_rounds, tokens_used=tokens var + write_scene tokens, gpu_minutes, updated_at=now. |
| 9 | ACTION | &nbsp;&nbsp;Call recipe function (waits) · render | Call render function (mock) in stills mode. |
| 10 | CONTROL | &nbsp;&nbsp;If | Phase 6: if the round-0 render failed, retry through the fix loop (was: stop). |
| 11 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | Phase 6: round 0 did not render: mark render_retry (the fix loop rewrites the scene with the error). |
| 12 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Phase 6 RELIABILITY: round 0 render failed: no stop; its error becomes the REQUIRED CHANGE and the fix loop retries. |
| 13 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 14 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: stills_url, status=stills_ready, fix_rounds, tokens_used=tokens var + write_scene tokens, gpu_minutes=gpu var + render gpu_minutes, updated_at=now. |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · quality_gate | Call quality_gate function (mock) on the stills. |
| 16 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | After the first write/render/gate cycle: add write_scene + quality_gate tokens to tokens_used, add render gpu_minutes, store stills_url, gate_verdict and gate_notes (fixes as JSON). |
| 17 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | Phase 3 best-round (first round): this round's gate score beats the best so far -> remember this round. |
| 18 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Remember this round as the best: score, round, scene, stills, verdict, fixes. |
| 19 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: status=gate_checked, gate_verdict, gate_notes, stills_url, fix_rounds, tokens_used, gpu_minutes, updated_at=now (routed below). |
| 20 | CONTROL | &nbsp;&nbsp;If | Enter fix loop only if the first gate verdict is FIX and fewer than 2 fix rounds have run (fix_rounds cast to integer via .to_i). |
| 21 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Repeat | Fix loop: repeat while verdict=FIX and fix_rounds<2 (fix_rounds cast to integer via .to_i). |
| 22 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Increment fix_rounds for this fix round. |
| 23 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | Start of FIX round: animation_jobs status=gate_fix, fix_rounds=incremented var (+1 from step 22), tokens_used, gpu_minutes, updated_at=now. |
| 24 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · write_scene | Re-run write_scene (mock) with beat_plan and the gate fixes. |
| 25 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: scene_script (revised), status=scene_written, fix_rounds, tokens_used=tokens var + write_scene tokens, gpu_minutes, updated_at=now. |
| 26 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · render | Re-render stills (mock) from the revised scene script. |
| 27 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | Phase 6: a failed fix-round render is recoverable: the loop continues with the error as the fix (max 2 rounds). |
| 28 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Phase 6 RELIABILITY: a fix-round render failed: the error becomes the next round's REQUIRED CHANGE (no RENDER_FAILED end). |
| 29 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 30 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: stills_url (re-render), status=stills_ready, fix_rounds, tokens_used=tokens var + write_scene tokens, gpu_minutes=gpu var + render gpu_minutes, updated_at=now. |
| 31 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Call recipe function (waits) · quality_gate | Re-run quality_gate (mock) on the new stills. |
| 32 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Accumulate tokens (write_scene + quality_gate) and gpu_minutes; store latest stills_url, gate_verdict, gate_notes. |
| 33 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | Phase 3 best-round (fix round): this round's gate score beats the best so far -> remember this round. |
| 34 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Remember this round as the best: score, round, scene, stills, verdict, fixes. |
| 35 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | animation_jobs: status=gate_checked, gate_verdict, gate_notes, stills_url, fix_rounds, tokens_used, gpu_minutes, updated_at=now (loop/route decides next status). |
| 36 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Repeat while |  |
| 37 | ACTION | &nbsp;&nbsp;Variables: update_variables | Phase 3: use the BEST-scoring round (not the last one) for the verdict, notes, stills and scene. |
| 38 | CONTROL | &nbsp;&nbsp;If | Final verdict routing: SHIP -> gate_ship then awaiting_approval; otherwise (still FIX after 2 rounds) -> failed. |
| 39 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | SHIP: animation_jobs status=gate_ship plus final stills_url, gate_verdict, gate_notes, fix_rounds, tokens_used, gpu_minutes, updated_at=now. |
| 40 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | SHIP: animation_jobs status=awaiting_approval, fix_rounds, tokens_used, gpu_minutes, updated_at=now. |
| 41 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Stop here: return awaiting_approval with stills_url and gate results. |
| 42 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 43 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;If | Phase 6: at least one round rendered (best_score >= 0): return the best round, status failed (below the bar). |
| 44 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | Still FIX after 2 rounds: animation_jobs status=failed, gate_verdict, gate_notes, fix_rounds, tokens_used, gpu_minutes, updated_at=now. |
| 45 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Return result | Return failed status after exhausting 2 fix rounds. |
| 46 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Else |  |
| 47 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | Phase 6: no round rendered: mark the job failed. |
| 48 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Phase 6: nothing rendered after the retries: END THE JOB AS FAILED (status failed, not successful). |
| 49 | CONTROL | &nbsp;&nbsp;On error |  |
| 50 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;If | Guard: only mark the row failed if the create-row step (3) succeeded and a Record ID exists; otherwise skip the update. |
| 51 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Data table: update row · animation_jobs | Error handler: animation_jobs status=failed, gate_notes=error message, fix_rounds, tokens_used, gpu_minutes, updated_at=now. |
| 52 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Stop job (with error) | Phase 6: an unexpected error ends the job as FAILED (after marking the record). |

## plan_beats

Use AI by Workato to turn a story and style into a 5-7 beat plan.

**Starts as:** Recipe function `called by other recipes`
**Input:** story, style, archetype  
**Output:** beat_plan, tokens_used, status, error_message  
**Connections:** AI by Workato, Recipe functions, Variables, json_parser

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | AI | AI by Workato | Generate a 5-7 beat plan from story + style using house rules. Connector decision: AI by Workato (platform, no connection) + built-in Analyze text — only released AI by Workato action accepting a free-form instruction. |
| 2 | ACTION | Variables: declare_variable | Normalize the AI answer to JSON text: if it is already a hash/array, serialize with .to_json; if it is a string, trim and strip markdown code fences. |
| 3 | CONTROL | Monitor (try) | Catch malformed JSON from the AI and return a clean error instead of failing the job. |
| 4 | ACTION | &nbsp;&nbsp;json_parser: parse_json_v2 | Validate JSON and normalize shape: an object (e.g. {"beats": [...]}) is parsed as-is, a bare array is wrapped as {"beats": [...]}, so beats is always the beat array before the 5-7 count check. Malformed JSON fails here and is caught by the error handler. |
| 5 | CONTROL | &nbsp;&nbsp;On error |  |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | AI output was not valid JSON: return error to caller. |
| 7 | CONTROL | If | Validate: AI answer must parse as a JSON array with 5-7 beats; otherwise return an error. |
| 8 | ACTION | &nbsp;&nbsp;Return result | Beat count outside 5-7: return error to caller. |
| 9 | ACTION | Return result | Valid plan: return the normalized beats array serialized as JSON text, plus AI usage. |

## write_scene

Use AI by Workato to write a Blender bpy script body from a beat plan, optionally applying fixes or a revise comment.

**Starts as:** Recipe function `called by other recipes`
**Input:** beat_plan, fixes, previous_scene  
**Output:** scene_script, tokens_used  
**Connections:** AI by Workato, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | AI | AI by Workato | Generate the Blender bpy scene script body from the beat plan using the render-kit API (F, hexrgb, mat, box, cyl, plane, text3d, pop, unpop, key, empty, set_length, cyc, default_lights, camera); appends fixes as required changes when provided. Connector decision: AI by Workato platform connector + built-in operation (Analyze text) — no generic prompt action exists; Analyze text accepts free-form instructions and needs no connection. |
| 2 | ACTION | Return result | Return the generated scene_script and tokens_used to the caller. |

## render

Mock render via HTTP connector returning fake media URLs and GPU minutes.

**Starts as:** Recipe function `called by other recipes`
**Input:** scene_script, mode, job_id, beat_plan, gate_policy  
**Output:** status, stills_url, final_mp4_url, final_gif_url, gpu_minutes, gate_verdict, gate_score, gate_fixes, error_message  
**Connections:** HTTP (Render service), Recipe functions, Scheduler, Variables

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | ACTION | HTTP request · POST /render | Phase 6: submit the render and WAIT for it (body wait=true + 'Wait for response'): the service holds the request until the render (and its checks / gate) is final and returns the full status, so no polling runs. Retries disabled to avoid duplicate renders. |
| 2 | ACTION | Variables: declare_variable | Phase 6: render_status = the status the waiting POST returned (normally final: done / failed / offline). |
| 3 | ACTION | Variables: declare_variable | Poll deadline as epoch seconds: now + 1800 s (30 min) for mode=full, now + 180 s (3 min) for mode=stills. |
| 4 | CONTROL | If | Phase 6 fallback: only poll (with backoff) if the waiting POST came back before the render was final. |
| 5 | CONTROL | &nbsp;&nbsp;Repeat | Poll the render service every 15 seconds until status is done/failed/offline or the mode-specific deadline passes. |
| 6 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Scheduler: wait_for_interval | Phase 6: fallback poll every 30 s (Workato resumes waits at ~1 min granularity anyway). |
| 7 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;HTTP request · GET /render/#{_dp('{"pill_type":"output","provider":"rest","line":"make_request_v2_6d7d","path":["response", "render_id"]}')} | Check render progress: GET /render/{render_id} (render_id from step 4; relative to the 'Render service' connection base URL). Response: status (queued/validating/rendering/encoding/done/failed/offline), stills[], mp4, gif, contact_sheet, gpu_minutes, frames, gate{verdict,score,fixes[],error}, error. Connection decision: HTTP (rest) + built-in Send request — user-specified 'Render service' connection. |
| 8 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Variables: update_variables | Store the latest polled status (step 7 response 'status') in render_status so the loop condition can stop on done/failed/offline. |
| 9 | CONTROL | &nbsp;&nbsp;&nbsp;&nbsp;Repeat while |  |
| 10 | CONTROL | If | Render completed successfully (render_status = done). |
| 11 | ACTION | &nbsp;&nbsp;Return result | Return status=done with stills_url = contact_sheet, final_mp4_url = mp4, final_gif_url = gif, gpu_minutes, gate_verdict = gate.verdict, gate_score = gate.score, gate_fixes = gate.fixes joined with "; " (from step 7's last poll). Null gate and null mp4/gif (stills mode) return empty values without erroring. |
| 12 | CONTROL | &nbsp;&nbsp;Else if | Render failed or the service is offline. |
| 13 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Return status=failed with error_message = step 7 response 'error', falling back to 'Render <status>' (e.g. 'Render offline') when error is empty. |
| 14 | CONTROL | &nbsp;&nbsp;Else | Polling deadline reached without a terminal status (30 min for full, 3 min for stills): treat as failed. |
| 15 | ACTION | &nbsp;&nbsp;&nbsp;&nbsp;Return result | Return status=failed with a timeout error_message. |

## quality_gate

Strict AI creative director review of stills against the beat plan.

**Starts as:** Recipe function `called by other recipes`
**Input:** stills_url, beat_plan, gate_verdict, gate_fixes  
**Output:** verdict, fixes, tokens_used  
**Connections:** AI by Workato, Recipe functions

| # | Tag | Step | What it does |
|---|---|---|---|
| 1 | CONTROL | If | Short-circuit: if a precomputed gate_verdict is supplied, return it directly and skip the AI creative director call. |
| 2 | ACTION | &nbsp;&nbsp;Return result | Return the supplied gate verdict and fixes (split on "; ", top 3) with tokens_used = 0; no AI call made. |
| 3 | AI | AI by Workato | Strict creative director review of the stills (referenced by stills_url) against the beat plan; asks for a SHIP/FIX verdict and top 3 fixes. Connector decision: AI by Workato (platform) + built-in Analyze text — Analyze image requires file contents and the HTTP connection to download stills_url was skipped. |
| 4 | AI | AI by Workato: parse_text_v2 | Parse the review into a structured verdict (SHIP/FIX) and top 3 fixes. |
| 5 | ACTION | Return result | Return normalized verdict (SHIP/FIX, defaults to FIX if unparseable), top 3 fixes, and usage count. |

## Data tables

- **animation_jobs**: job_id, story, style, target_deck_url, status, beat_plan, scene_script, stills_url, final_mp4_url, final_gif_url, gate_verdict, gate_notes, revise_comment, fix_rounds, tokens_used, gpu_minutes, created_at, updated_at
