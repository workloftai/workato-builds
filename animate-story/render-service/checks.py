"""Phase 6: DETERMINISTIC CHECKS for the Animate Story render service.

The kit's probe (kit_wrapper TAIL, `_probe_run`) samples the Blender scene graph at chosen times (no pixels): for every
story actor its projected box at 1280 px, visibility, location, current colour, text heights, plus the event log of the
story body's top-level helper calls. This module turns that into hard / soft findings and writer-ready fixes:

  overlap       two solid pieces (or two status tags) overlap at a beat's settled moment
  frame         a settled piece (or tag) is cropped by the frame edge / sits under the title
  legibility    a label / tag line is smaller than MIN_TEXT_PX at 1280 px wide
  colour        finale shows problem colours; ROGUE vs APPROVAL verbs contradict the beat plan; approval never resolved
  coverage      a story beat (not establish / finale) has no visible change inside its window
  calm          the finale still moves / something new pops in
  seam          the loop seam is not seamless (from the service's seam check)

If any HARD finding exists the service skips the (paid) vision gate and returns the fixes straight to the fix loop.
Usage (CLI): python3 checks.py <job_dir>   (uses probe_out.json, beat_plan.txt, status.json loop info)
"""
import colorsys
import json
import os
import re
import sys

MIN_TEXT_PX = 11.0          # one text line (bbox height) at 1280 px wide; ~8 px at GIF size
OVERLAP_HARD = 0.22         # intersection / smaller box
TAG_OVERLAP_HARD = 0.25
EDGE_TOL = 6.0              # px a settled piece may poke past the frame edge
MOVE_PX = 14.0              # centre displacement that counts as a visible change / motion
CALM_PX = 22.0
SOLID_STAGE = {"card", "label", "agent", "db", "person", "crowd", "shield", "plane", "tower", "barrier", "badge"}
SOLID_WORLD = {"wplane"}
PROBLEM = {"rogue": "#e8402a", "orange": "#fe5e27", "amber": "#ff9a3d"}
OK = {"teal": "#0fbdb8", "deep": "#009799", "mint": "#c4f1ef"}
NEUTRAL = {"white": "#ffffff", "ink": "#04141a", "grey": "#8fa3a8", "planegrey": "#eef3f5"}
ACCENT = {"blue": "#2457c9", "lime": "#cfe24a", "sky": "#1b96d4", "gold": "#e9a90f", "leaf": "#43b649",
          "purple": "#6a5acd", "pink": "#d6457b", "navy": "#1d3a8a"}
ROGUE_KW = ("rogue", "shadow", "unauthori", "unsanctioned", "turned away", "turn away", "turns away", "intruder",
)
APPROVAL_KW = ("approv", "sign-off", "sign off", "signs off", "human review", "manager review", "waits for",
               "waiting for", "held for approval", "needs approval")
ROGUE_VERBS = {"flag_rogue", "hold_at", "turn_away"}


# ---------------- helpers ----------------
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def colour_class(h):
    """'problem' | 'waiting' | 'ok' | 'neutral' | 'accent' | None for a #rrggbb colour (nearest house colour)."""
    if not h or not re.match(r"^#[0-9a-fA-F]{6}$", h):
        return None
    r, g, b = _rgb(h)
    best, bd = None, 9.0
    for group, pal in (("problem", PROBLEM), ("ok", OK), ("neutral", NEUTRAL), ("accent", ACCENT)):
        for name, ph in pal.items():
            pr, pg, pb = _rgb(ph)
            d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
            if d < bd:
                bd, best = d, (group, name)
    if best is None:
        return None
    group, name = best
    if group == "problem":
        return "waiting" if name == "amber" else "problem"
    # a dull / dark red (world rogue accent #9b1d10) also reads as a problem
    hh, ss, vv = colorsys.rgb_to_hsv(r, g, b)
    if (hh < 0.05 or hh > 0.97) and ss > 0.6 and vv > 0.35:
        return "problem"
    return group


def _area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _inter(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


def _centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _dist(a, b):
    ca, cb = _centre(a), _centre(b)
    return ((ca[0] - cb[0]) ** 2 + (ca[1] - cb[1]) ** 2) ** 0.5


def _is_tag(name, act):
    return act.get("kind") == "pinned" and re.search(r"_tag\d+$", name) is not None


def _is_badge(name, act):
    return act.get("kind") == "pinned" and not _is_tag(name, act)


def _beat_text(b):
    return " ".join(str(b.get(k, "")) for k in ("what_happens", "what_changes_visually")).lower()


def parse_plan(plan_text):
    try:
        plan = json.loads(plan_text) if isinstance(plan_text, str) else plan_text
        beats = [b for b in plan if isinstance(b, dict) and "time_end" in b]
        return [{"i": i + 1, "ts": float(b.get("time_start", 0)), "te": float(b["time_end"]), "text": _beat_text(b)}
                for i, b in enumerate(beats)]
    except Exception:
        return []


def probe_times(plan_text, end_s=None, loop=False):
    """Times the kit probe should sample: per beat start / mid / settled (te-0.4) / te-0.65 (motion), plus the finale
    calm window. Returned sorted, rounded to the frame grid."""
    beats = parse_plan(plan_text)
    ts = set()
    for b in beats:
        s0, e = b["ts"], b["te"]
        for t in (s0 + 0.1, (s0 + e) / 2, e - 0.4, e - 0.65):
            if t >= 0:
                ts.add(round(t * 25) / 25)
    if beats:
        f = beats[-1]
        end = end_s or f["te"]
        for t in calm_window(f, end, loop):
            ts.add(round(t * 25) / 25)
    if not ts:
        ts = {0.5, 2.0, 4.0}
    return sorted(ts)


def calm_window(final_beat, end, loop):
    """(t0, t1) of the finale's calm stretch: play-once = after settle_row's glide to the end; loop = before the kit's
    reset outro (last ~4.4 s)."""
    s0 = final_beat["ts"]
    if loop:
        t0, t1 = s0 + 0.3, end - 4.6
        if t1 - t0 < 0.8:
            t0, t1 = s0 + 0.2, max(s0 + 0.6, end - 4.45)
    else:
        t0, t1 = s0 + 1.8, end - 0.3
        if t1 - t0 < 0.6:
            t0 = max(s0, t1 - 0.6)
    return (t0, t1)


def _sample_at(probe, t):
    best = None
    for s in probe["samples"]:
        if best is None or abs(s["t"] - t) < abs(best["t"] - t):
            best = s
    return best


# ---------------- the checks ----------------
def run(probe, plan_text, seam=None):
    beats = parse_plan(plan_text)
    W, H = probe.get("size", [1280, 760])
    world = bool(probe.get("world"))
    loop = bool(probe.get("loop"))
    end = float(probe.get("end") or (beats[-1]["te"] if beats else 0))
    wact = probe.get("wact") or {}
    events = probe.get("events") or []
    solid = SOLID_WORLD if world else SOLID_STAGE
    hard, soft = [], []

    def add(lst, check, msg, fix, beat=None):
        key = (check, fix)
        if any((f["check"], f["fix"]) == key for f in lst):
            return
        lst.append({"check": check, "beat": beat, "msg": msg, "fix": fix})

    # settled moments = te - 0.4 of every beat (the reviewer's END still), compared with te - 0.65 for motion
    settled = []
    for b in beats:
        s_end, s_pre = _sample_at(probe, b["te"] - 0.4), _sample_at(probe, b["te"] - 0.65)
        if s_end is not None:
            settled.append((b, s_end, s_pre))
    if not beats:
        settled = [(None, s, None) for s in probe["samples"]]

    def moving(name, s_end, s_pre):
        if s_pre is None:
            return False
        a, p = s_end["actors"].get(name), s_pre["actors"].get(name)
        if not a or not p or not a.get("box") or not p.get("box"):
            return False
        return _dist(a["box"], p["box"]) > 3.0

    for b, s, sp in settled:
        bi = b["i"] if b else None
        acts = s["actors"]
        vis = {n: a for n, a in acts.items() if a.get("vis") and a.get("box")}
        # settled = not moving and not mid pop / shrink (own scale ~1, or the kit's 0.92 'dimmed' scale)
        still = {n: a for n, a in vis.items() if not moving(n, s, sp)
                 and (a.get("sc") is None or 0.9 <= a["sc"] <= 1.06)}
        # --- overlap between solid pieces
        sol = [(n, a) for n, a in still.items() if a["kind"] in solid and a.get("parent") is None]
        for i in range(len(sol)):
            for j in range(i + 1, len(sol)):
                (n1, a1), (n2, a2) = sol[i], sol[j]
                inter = _inter(a1["box"], a2["box"])
                small = min(_area(a1["box"]), _area(a2["box"])) or 1.0
                if inter / small > OVERLAP_HARD:
                    if world:
                        fix = (f"'{n1}' and '{n2}' overlap at {s['t']:.1f}s (beat {bi}): give them different places "
                               f"(gates GATE_A1 / GATE_A2 / the CHECKPOINT) or separate their times by 1.5 s")
                    else:
                        fix = (f"'{n1}' and '{n2}' overlap at {s['t']:.1f}s (beat {bi}): put them in different "
                               f"slots (main columns L / C / R, one piece per slot while both are visible)")
                    add(hard, "overlap", f"{n1} x {n2} {inter / small:.0%}", fix, bi)
        # --- status tags overlapping each other, or covering another piece
        tags = [(n, a) for n, a in still.items() if _is_tag(n, a)]
        for i in range(len(tags)):
            for j in range(i + 1, len(tags)):
                (n1, a1), (n2, a2) = tags[i], tags[j]
                inter = _inter(a1["box"], a2["box"])
                small = min(_area(a1["box"]), _area(a2["box"])) or 1.0
                if inter / small > TAG_OVERLAP_HARD:
                    o1, o2 = n1.rsplit("_tag", 1)[0], n2.rsplit("_tag", 1)[0]
                    add(hard, "overlap", f"tags {n1} x {n2}",
                        f"the tags of '{o1}' and '{o2}' overlap at {s['t']:.1f}s (beat {bi}): show one at a time "
                        f"(end the first with t1 before the second starts) or tag only the actor that changes", bi)
        for n1, a1 in tags:
            own = a1.get("parent")
            for n2, a2 in sol:
                if n2 == own:
                    continue
                inter = _inter(a1["box"], a2["box"])
                if inter / (_area(a1["box"]) or 1.0) > 0.35:
                    add(soft, "overlap", f"tag {n1} over {n2}",
                        f"the tag of '{own}' covers '{n2}' at {s['t']:.1f}s: shorten it (t1) or tag later", bi)
        # --- cropped by the frame edge (settled, visible, at least partly in frame)
        for n, a in still.items():
            if a["kind"] not in solid and not _is_tag(n, a):
                continue
            x0, y0, x1, y1 = a["box"]
            inside = x1 > 0 and x0 < W and y1 > 0 and y0 < H
            if not inside:
                continue
            out = max(-x0, x1 - W, -y0, y1 - H)
            bw, bh = x1 - x0, y1 - y0
            if out > EDGE_TOL and out > 0.06 * max(bw, bh):
                who = n.rsplit("_tag", 1)[0] if _is_tag(n, a) else n
                if world:
                    fix = (f"'{who}' is cut off by the frame edge at {s['t']:.1f}s (beat {bi}): finish its move "
                           f"inside the beat (by te - 0.6) or start it later so it is not half off-screen at the beat end")
                else:
                    fix = (f"'{who}' is cut off by the frame edge at {s['t']:.1f}s (beat {bi}): keep it on a grid "
                           f"slot (L / C / R columns, rows top / mid / bottom) and finish moves by te - 0.6")
                add(hard, "frame", f"{n} out {out:.0f}px", fix, bi)
        # --- under the title lockup
        tb = s.get("title_box")
        if tb and not world:
            for n, a in still.items():
                if a["kind"] in solid and _inter(a["box"], tb) / (_area(a["box"]) or 1.0) > 0.08:
                    add(hard, "frame", f"{n} under title",
                        f"'{n}' sits under the title at {s['t']:.1f}s (beat {bi}): use rows mid / bottom or the "
                        f"'top' row of the L / R columns only (never 'head')", bi)
        # --- legibility
        for n, a in still.items():
            for tx in a.get("txt") or []:
                if tx["h"] < MIN_TEXT_PX and tx["box"][2] > 0 and tx["box"][0] < W:
                    who = n.rsplit("_tag", 1)[0] if _is_tag(n, a) else n
                    words = tx["text"].replace("\n", " ")
                    add(hard, "legibility", f"{n} text {tx['h']}px",
                        f"the text '{words}' on '{who}' is too small to read ({tx['h']:.0f} px at 1280): use max "
                        f"2-3 short words (about 14 characters)", bi)

    # --- colour rules: finale shows no problem / waiting colours (resolved state reads before any loop reset)
    if beats:
        fb = beats[-1]
        c0, c1 = calm_window(fb, end, loop)
        fs = _sample_at(probe, c0 if loop else c1)
        if fs is not None:
            for n, a in fs["actors"].items():
                if not a.get("vis") or a["kind"] in ("pinned", "arrow", "runway") or wact.get(n) == "people":
                    continue
                cls = [colour_class(a.get("col")), colour_class(a.get("col2"))]
                if "problem" in cls or "waiting" in cls:
                    add(hard, "colour", f"{n} {a.get('col')}/{a.get('col2')} in finale",
                        f"'{n}' is still orange / red / amber in the finale ({fs['t']:.1f}s): resolve it before the "
                        f"last beat (done() / approve() / clear()) or let it leave (turn_away / exit_to / disappear)",
                        fb["i"])
        # ROGUE vs APPROVAL semantics from the event log
        for b in beats:
            txt = b["text"]
            is_app = any(k in txt for k in APPROVAL_KW)
            is_rog = any(k in txt for k in ROGUE_KW)
            evs = [e for e in events if e.get("t") is not None and b["ts"] - 0.05 <= e["t"] < b["te"]]
            verbs = {e["verb"] for e in evs}
            if is_app and not is_rog and verbs & ROGUE_VERBS:
                who = next((e["actor"] for e in evs if e["verb"] in ROGUE_VERBS), "?")
                add(hard, "colour", f"beat {b['i']} approval but rogue verb",
                    f"beat {b['i']} is an APPROVAL (a legitimate item waits for a human): use hold_for_approval("
                    f"{who}, t, '<reason>') then approve({who}, t), never flag_rogue / hold_at / turn_away", b["i"])
            if is_rog and not is_app and "hold_for_approval" in verbs:
                who = next((e["actor"] for e in evs if e["verb"] == "hold_for_approval"), "?")
                add(hard, "colour", f"beat {b['i']} rogue but approval verb",
                    f"beat {b['i']} is a ROGUE / blocked actor: use hold_at({who}, ...) or flag_rogue({who}, t) and "
                    f"let it leave, never hold_for_approval", b["i"])
        plan_has_approved = any(("approved" in b["text"] or "approves" in b["text"]) for b in beats)
        held = {e["actor"] for e in events if e["verb"] == "hold_for_approval"}
        apprd = {e["actor"] for e in events if e["verb"] == "approve"}
        for a_ in sorted(x for x in held - apprd if x):
            if plan_has_approved:
                add(hard, "colour", f"{a_} never approved",
                    f"'{a_}' waits for approval but approve({a_}, t, 'Approved') is missing: call it in the beat "
                    f"where the plan approves it")
        rogues = {e["actor"]: e["t"] for e in events if e["verb"] in ("flag_rogue", "hold_at") and e.get("t") is not None}
        for e in events:
            if e["verb"] in ("clear", "done", "approve") and e.get("actor") in rogues and (e.get("t") or 0) > rogues[e["actor"]]:
                add(hard, "colour", f"{e['actor']} cleared after rogue",
                    f"'{e['actor']}' is flagged rogue and later cleared / done: a rogue actor never turns teal; it "
                    f"leaves (turn_away / exit_to / disappear)")

    # --- beat coverage: every story beat (not establish, not finale) shows a visible change in its own window
    for b in beats[1:-1] if len(beats) > 2 else []:
        s0, s1 = _sample_at(probe, b["ts"] + 0.1), _sample_at(probe, b["te"] - 0.4)
        sm = _sample_at(probe, (b["ts"] + b["te"]) / 2)
        if s0 is None or s1 is None:
            continue
        changed = []
        for n, a1 in s1["actors"].items():
            for sx in (s0, sm):
                a0 = sx["actors"].get(n) if sx else None
                if a0 is None:
                    continue
                if bool(a0.get("vis")) != bool(a1.get("vis")):
                    changed.append(n); break
                if a0.get("box") and a1.get("box") and _dist(a0["box"], a1["box"]) > MOVE_PX:
                    changed.append(n); break
                if colour_class(a0.get("col")) != colour_class(a1.get("col")) or \
                        colour_class(a0.get("col2")) != colour_class(a1.get("col2")):
                    changed.append(n); break
        evs = [e for e in events if e.get("t") is not None and b["ts"] - 0.05 <= e["t"] < b["te"] - 0.3]
        if not changed and not evs:
            add(hard, "coverage", f"beat {b['i']} static",
                f"beat {b['i']} ({b['ts']:g}-{b['te']:g}s) shows no visible change: add the calls that make "
                f"'{b['text'][:70]}' happen between {b['ts'] + 0.2:g}s and {b['te'] - 0.6:g}s", b["i"])
        elif not changed:
            add(soft, "coverage", f"beat {b['i']} events but no measured change",
                f"beat {b['i']}: its calls do not change anything visible before {b['te'] - 0.4:g}s", b["i"])

    # --- finale calm
    if beats:
        fb = beats[-1]
        c0, c1 = calm_window(fb, end, loop)
        if c1 - c0 >= 0.5:
            sa, sb = _sample_at(probe, c0), _sample_at(probe, c1)
            if sa is not None and sb is not None and sa is not sb:
                for n, a1 in sb["actors"].items():
                    a0 = sa["actors"].get(n)
                    if a0 is None or a1["kind"] == "pinned" or wact.get(n) == "people":
                        continue
                    if not a0.get("vis") and a1.get("vis"):
                        add(hard, "calm", f"{n} pops in during finale",
                            f"'{n}' appears during the calm finale ({c0:.1f}-{c1:.1f}s): nothing new in the last beat",
                            fb["i"])
                    elif a0.get("vis") and a1.get("vis") and a0.get("box") and a1.get("box") \
                            and _dist(a0["box"], a1["box"]) > CALM_PX:
                        add(hard, "calm", f"{n} moves during finale",
                            f"'{n}' is still moving in the calm finale ({c0:.1f}-{c1:.1f}s): finish every move before "
                            f"the last beat" + ("" if not world else " (no depart() in a looping finale)"), fb["i"])

    # --- loop seam
    if seam is not None and seam.get("on") and seam.get("seamless") is False:
        add(hard, "seam", f"seam {seam.get('seam_diff')}%",
            "the loop does not close: the last frame differs from the first; leave the last 4.5 s to the kit's reset "
            "(no calls after the finale starts, no actor left on stage)")

    # --- soft: stage balance (pieces left vs right of centre at the settled moments)
    if not world and settled:
        worst = 0
        for b, s, _sp in settled:
            xs = [_centre(a["box"])[0] for n, a in s["actors"].items()
                  if a.get("vis") and a.get("box") and a["kind"] in solid and a.get("parent") is None]
            if len(xs) >= 3:
                left = sum(1 for x in xs if x < W * 0.4); right = sum(1 for x in xs if x > W * 0.6)
                worst = max(worst, abs(left - right))
        if worst >= 3:
            add(soft, "balance", f"columns unbalanced by {worst}",
                "balance the columns: spread the side pieces over L and R (not all on one side)")

    fixes = [f["fix"] for f in hard][:4]
    return {"passed": not hard, "hard": hard, "soft": soft, "fixes": fixes,
            "counts": {"hard": len(hard), "soft": len(soft), "samples": len(probe.get("samples", [])),
                       "events": len(events)}}


if __name__ == "__main__":
    jd = sys.argv[1]
    probe = json.load(open(os.path.join(jd, "probe_out.json")))
    plan = open(os.path.join(jd, "beat_plan.txt")).read() if os.path.exists(os.path.join(jd, "beat_plan.txt")) else "[]"
    try:
        seam = json.load(open(os.path.join(jd, "status.json"))).get("loop")
    except Exception:
        seam = None
    print(json.dumps(run(probe, plan, seam), indent=1))
