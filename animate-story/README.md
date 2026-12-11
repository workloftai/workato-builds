# Animate story

A Workato recipe pipeline that turns a one-paragraph story into a short 3D animation (MP4 and GIF): AI plans the beats and writes the
scene, deterministic checks and a quality gate decide whether it ships, and a render service runs headless Blender.

Recipes (project "Animate story PoC"):
- **Animate story API**: API Platform endpoint, accepts `{story, style}` and starts the pipeline asynchronously.
- **Animate story** (callable): plan beats (AI) -> write scene (AI, against a fixed animation kit) -> deterministic pre-checks -> render
  (HTTP to the render service, wait for the result) -> quality gate -> retry with the gate's fixes, or fail honestly.
- **plan_beats**, **write_scene**, **render**, **quality_gate**, **publish**: the stages, each a callable recipe.

Files here (the render service side):
- `render-service/kit_wrapper.py`: the animation kit the AI writes against (scene preamble and tail, helpers such as planes, gates,
  checkpoints, camera moves). The AI only writes the story body; the kit owns lighting, timing and the house style.
- `render-service/checks.py`: deterministic checks on the generated scene before any render (no model): allowed calls only, timings in
  range, no overlaps.
- `render-service/gate.py`: the visual quality gate. A vision model scores a contact sheet of the render against the beat plan and returns
  a verdict, a score and up to three fixes. (Workflow AI steps can't see images, so this gate lives in the service.)

Not included: the HTTP server, tokens and the host set-up (a tailnet machine running Blender). Set `ANTHROPIC_API_KEY` for the gate.
