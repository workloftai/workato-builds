"""Visual quality gate for the Animate Story render service.

AI by Workato steps can't see images, so the service grades its own stills: a vision model looks at the
contact sheet against the beat plan and the house quality bar, and returns SHIP / FIX plus the top fixes,
phrased so write_scene can apply them.

Usage (CLI test): python3 gate.py <contact_sheet.png> <beat_plan.json>
Needs ANTHROPIC_API_KEY in the environment (run via `envq run -- ...`).
"""
import sys as _cu_sys; _cu_sys.path.insert(0, "/home/workloft/anthropic-spend"); from claude_url import messages_url as _claude_messages_url, base_url as _claude_base_url  # Claude meter, 28 Dec 2026
import base64
import json
import os
import re
import sys
import urllib.request

MODEL = os.environ.get("RS_GATE_MODEL", "claude-sonnet-5")
SAMPLES = int(os.environ.get("RS_GATE_SAMPLES", "3"))   # median of N parallel reviews

QUALITY_BAR = """House quality bar (Workato explainer animations):
1. Every beat reads WITHOUT captions: each state change is visible (colour, motion, badge, object), not a thin line.
2. Everything important sits inside the frame; nothing cropped at the edges.
3. Labels face the camera and are readable; max 3 words each (exception: the one headline title + subtitle lockup at the
   top of the frame, which should be crisp, centred and never overlap the set).
4. Colour semantics: orange = problem / agent call, amber + pause badge = a legitimate item WAITING for a human
   approval, orange-red + cross = rogue, teal = resolved / OK. No orange in the happy ending.
5. "Resolved" looks resolved (tick or calm teal), never a grey X. (Exception, and correct: an actor that is
   BLOCKED or HALTED greys out / dims and carries a small ink pause or cross badge until it leaves.)
6. No clutter: old lines/objects retract before new ones start.
7. The finale contrasts with the start and ends on a calm hold.
8. Clean, bright, crisp look (light cyan backdrop, white cards); not washed out, not muddy.
9. Layout is stable: pieces never overlap or crop each other; a piece does not jump to a new place between tiles
   unless the beat plan says it moves. Ticks only appear once that item is resolved in the beat plan.
Judge each beat against ITS OWN time window: a piece that the plan removes in a later beat may still be on screen.
10. In an airport WORLD (terminal, runway, taxiways, tower with its radar sweep, and the small ground vehicles that
   circle the service road, drawn as a fixed set) the set is scenery that is always there; so are the small GREY
   background planes (pale grey livery, smaller) that may land and roll off the right edge while the story is calm
   (ambient traffic, like the hand-made's busy airport): never count them as actors. Judge the actors (white planes
   with coloured fins/wingtips, passengers, barrier, beam, badges, small status tags) against the plan.
   Passengers are deliberately TINY, in proportion to the planes (house style, as in the hand-made reference): judge
   boarding on the close-up sheet; never ask to enlarge them or add trails."""


def _call(img_b64, beat_plan_text, sheet_note):
    imgs = img_b64 if isinstance(img_b64, list) else [img_b64]
    prompt = (
        f"You are a strict creative director reviewing {sheet_note} "
        "of a short 3D explainer animation, rendered from an AI-written Blender scene.\n\n"
        f"BEAT PLAN (what the animation should show):\n{beat_plan_text}\n\n{QUALITY_BAR}\n\n"
        "Record your review with the submit_review tool. fixes = max 3 concrete instructions for the scene "
        "writer, e.g. 'Move the database card inside the safe frame (x <= 5)'. "
        "verdict SHIP only if score >= 7 and every beat is readable."
    )
    body = {
        "model": MODEL,
        "max_tokens": 1200,
        "tools": [{"name": "submit_review", "description": "Submit the review.", "input_schema": {
            "type": "object", "required": ["verdict", "score", "beats", "fixes"], "properties": {
                "verdict": {"type": "string", "enum": ["SHIP", "FIX"]},
                "score": {"type": "number"},
                "beats": {"type": "array", "items": {"type": "object", "properties": {
                    "beat": {"type": "integer"}, "readable": {"type": "boolean"}, "note": {"type": "string"}}}},
                "fixes": {"type": "array", "items": {"type": "string"}}}}}],
        "tool_choice": {"type": "tool", "name": "submit_review"},
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": im}} for im in imgs
        ] + [{"type": "text", "text": prompt}]}],
    }
    req = urllib.request.Request(
        _claude_messages_url("render-gate"), data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    out = json.loads(urllib.request.urlopen(req, timeout=120).read())
    _ledger("render.gate", out)
    review = next((c.get("input", {}) for c in out.get("content", []) if c.get("type") == "tool_use"), {})
    usage = out.get("usage", {})
    return review, usage.get("input_tokens", 0) + usage.get("output_tokens", 0)


def _normalise(res):
    """The model sometimes returns beats/fixes as a JSON string, once even '[...beats...],"fixes":[...]' inside beats."""
    res = dict(res)
    for k in ("beats", "fixes"):
        v = res.get(k)
        if isinstance(v, str):
            parsed = None
            for cand in (v, '{"%s":%s}' % (k, v)):
                try:
                    parsed = json.loads(cand)
                    break
                except Exception:
                    pass
            if isinstance(parsed, dict):
                for kk in ("beats", "fixes"):
                    if kk in parsed and not (isinstance(res.get(kk), list) and res.get(kk)):
                        res[kk] = parsed[kk]
                v = parsed.get(k, [])
            else:
                v = parsed if parsed is not None else []
        res[k] = v if isinstance(v, list) else []
    return res


def grade(contact_sheet_path, beat_plan, mode="stills", times=None, parts=None, closeups=None, loop=None):
    """Return {verdict, score, beats, fixes, tokens} for a contact sheet. beat_plan: str or list.
    mode: 'stills' (2x2 sheet of 4 frames) or 'full' (4-column sheet, ~1 tile per second).
    times: optional list of the tiles' timestamps in seconds, so the reviewer can map tiles to beats."""
    plan_text = beat_plan if isinstance(beat_plan, str) else json.dumps(beat_plan, indent=1)
    if parts:   # several smaller sheets (full-size tiles) instead of one downscaled sheet
        img_b64 = [base64.b64encode(open(p_, "rb").read()).decode() for p_ in parts]
    else:
        img_b64 = base64.b64encode(open(contact_sheet_path, "rb").read()).decode()
    if closeups:   # Phase 4: zoomed crops of key moments (boarding, checkpoint) appended as the LAST image(s)
        img_b64 = (img_b64 if isinstance(img_b64, list) else [img_b64]) + \
            [base64.b64encode(open(p_, "rb").read()).decode() for p_ in closeups]
    if mode == "full":
        note = "a contact sheet of evenly spaced frames (about one per second; left-to-right, top-to-bottom = start to end)"
    else:
        note = ("stills in a grid, read row by row (left to right, top row first = start to end); each tile is "
                "stamped with its beat (B1, B2, ...), whether it is the MIDDLE of that beat (action in progress) or its "
                "END (settled state), and its time. Judge a beat on BOTH its tiles: a motion (boarding, leaving, "
                "taxiing) shown in progress on the mid tile and finished on the end tile reads as that motion")
    if parts and len(parts) > 1:
        note += f" (sent as {len(parts)} images in order; together they are one sequence)"
    if times:
        note += " taken at " + ", ".join(f"{t:.1f}s" for t in times)
    if closeups:
        note += (". The LAST image is a CLOSE-UP sheet: full-resolution crops of the SAME animation at the stamped times "
                 "(e.g. boarding at the gate, the checkpoint), because small actors (passengers are tiny, about a tenth "
                 "of a plane, in proportion to the planes) are hard to see in the wide stills; judge those small actors "
                 "there. The close-ups are not extra beats")
    if loop and loop.get("on"):   # Phase 4: a looping animation has one extra rule (and rule 7 changes)
        plan_text += (
            "\n\nLOOP: this animation LOOPS seamlessly (the GIF repeats forever). 11. It must loop without a visible "
            "jump: the last beat returns the world to its opening state (actors leave / reset; the scenery and the "
            "title stay steady), so for rule 7 the resolved state must read before that reset, and the final tile is "
            "expected to look like the first. Measured seam (first vs last frame, mean pixel difference): "
            f"{loop.get('seam_diff')} % (seamless: {loop.get('seamless')}). If not seamless, say what differs.")
    # The reviewer is noisy (same sheet scored 5.5 / 8.4 / 7.0), so take SAMPLES parallel reviews and keep the median
    import threading
    outs = []
    def one():
        try:
            outs.append(_call(img_b64, plan_text, note))
        except Exception as e:
            outs.append(e)
    th = [threading.Thread(target=one) for _ in range(max(1, SAMPLES))]
    for t_ in th:
        t_.start()
    for t_ in th:
        t_.join()
    good = [o for o in outs if not isinstance(o, Exception)]
    if not good:  # never break a render because the gate failed
        return {"verdict": None, "score": None, "beats": [], "fixes": [], "tokens": 0,
                "error": f"gate unavailable: {outs[0] if outs else 'no result'}"}
    good = [(_normalise(r), tk) for r, tk in good]
    good.sort(key=lambda x: float(x[0].get("score") or 0))
    res, _tk = good[len(good) // 2]
    tokens = sum(tk for _r, tk in good)
    res["samples"] = [float(r.get("score") or 0) for r, _ in good]
    verdict = "SHIP" if str(res.get("verdict", "")).upper() == "SHIP" else "FIX"
    if verdict == "SHIP" and float(res.get("score") or 0) < 7:
        verdict = "FIX"
    return {"verdict": verdict, "score": res.get("score", 0), "beats": res.get("beats", []),
            "fixes": (res.get("fixes") or [])[:3], "tokens": tokens, "samples": res.get("samples")}


def job_parts(jobdir):
    """The 2x2 part sheets the service made for a stills job (gate_part*.png), sorted; [] if none."""
    import glob
    return sorted(glob.glob(os.path.join(jobdir, "gate_part*.png")))


def _job_loop(jobdir):
    try:
        return json.load(open(os.path.join(jobdir, "status.json"))).get("loop")
    except Exception:
        return None


def job_closeups(jobdir):
    p_ = os.path.join(jobdir, "closeups.png")
    return [p_] if os.path.exists(p_) else None


if __name__ == "__main__":
    # python3 gate.py <contact.png> <beat_plan> [stills|full]   (uses gate_part*.png next to the sheet when present)
    _parts = job_parts(os.path.dirname(os.path.abspath(sys.argv[1])))
    _times = None
    if _parts:
        import glob as _g
        _times = sorted((int(os.path.basename(f)[6:10]) - 1) / 25 for f in _g.glob(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "still_*.png")))
    print(json.dumps(grade(sys.argv[1], open(sys.argv[2]).read(), mode=sys.argv[3] if len(sys.argv) > 3 else "stills",
                           times=_times, parts=_parts or None,
                           closeups=job_closeups(os.path.dirname(os.path.abspath(sys.argv[1]))),
                           loop=_job_loop(os.path.dirname(os.path.abspath(sys.argv[1])))), indent=1))


def _ledger(source, out):
    """Log real API token usage for spend_watch (added 2026-12-23); never raises."""
    try:
        import sys as _s
        if "/home/workloft/walt" not in _s.path:
            _s.path.insert(0, "/home/workloft/walt")
        import api_ledger
        api_ledger.log(source, out)
    except Exception:
        pass
