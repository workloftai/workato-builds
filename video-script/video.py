#!/usr/bin/env python3
"""Bob's client for the staged Video script recipe (Workato, Alf Builds). Each call waits for the stage and prints its output.
  video.py start <context.json> <plaud.txt> [--facts-ok "why"]  -> FACT CHECK gate (factcheck.py), then stage script
      context mode "presentation" + deck_id: each image-only slide is looked up in the Asset Library first (al.py deck)
  video.py next <run_id> revise <notes.txt|"notes">  -> stage revise
  video.py next <run_id> post <transcript.txt>       -> stage post
  video.py next <run_id> proof <transcript.txt>      -> stage proof (spelling/grammar fixes + questions for Alfred)
  video.py result <run_id>
Runs saved to runs/<run_id>.json."""
import json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.realpath(__file__))
API = "https://apim.workato.com/<your-api-handle>/video-script-v1/video"
KEY = open(os.path.join(HERE, ".api_key")).read().strip()


def post(path, body):
    r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + path, "-H", "Content-Type: application/json",
                        "-H", "API-TOKEN: " + KEY, "-d", json.dumps(body)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        raise SystemExit(f"API error on {path}: {r.stdout[:400]}")


def text(arg):
    return open(arg).read() if os.path.isfile(arg) else arg


def wait(rid, t0):
    res = {}
    for _ in range(80):
        time.sleep(5)
        res = post("/result", {"run_id": rid})
        if res.get("status") in ("needs_input", "done", "failed"):
            break
    os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
    json.dump(res, open(os.path.join(HERE, "runs", f"{rid}.json"), "w"), indent=1, ensure_ascii=False)
    print(f"run_id {rid}  status {res.get('status')}  stage {res.get('stage')}  versions {res.get('versions_json')}  ({time.time() - t0:.0f}s)\n")
    print(res.get("post_text") if res.get("stage") in ("post", "proof") else res.get("script_md"))
    print("\nCHECKS:\n" + (res.get("checks") or "") + ("\nERROR: " + res["error"] if res.get("error") else ""))
    print("\nASK ALFRED:\n" + (res.get("questions") or ""))


def with_assets(ctx, body):
    """Presentation mode + deck_id (9 Dec 2026): a slide that is only a picture tells the recipe nothing, so look each slide's
    graphic up in the Asset Library (al.py deck: image hash -> asset row, no AI) and put its exact on-screen text, claims and
    talk-track hint at the TOP of the input. Then trim per-slide on-screen text (not the graphics) to stay under 14,000 chars."""
    if ctx.get("mode") != "presentation" or not ctx.get("deck_id"):
        return body
    try:
        r = subprocess.run(["python3", os.path.expanduser("~/workato/asset-library/al.py"), "deck", ctx["deck_id"], "--json"],
                           capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        print("WARNING: asset library lookup timed out after 300 s; carrying on without graphic context"); return body
    try:
        hits = [h for h in json.loads(r.stdout or "[]") if h.get("match")]
    except Exception:
        print("asset library lookup failed:", (r.stderr or r.stdout)[-300:]); return body
    if not hits:
        return body
    lines = ["GRAPHICS ON THE SLIDES (from the Asset Library: what the picture actually shows; talk about THESE, not just the notes):"]
    CAP = 4000   # the slides always come first: graphic context gets at most 4,000 of the 14,000 chars (9 Dec QA)
    per = max(300, (CAP - len(lines[0])) // len(hits) - 2)
    trimmed = False
    for h in hits:
        m = h["match"]
        line = (f"SLIDE {h['slide']} graphic '{m['title']}': on screen: " + m["on_screen_text"].replace("\n", " | ")[:900]
                + (" | claims: " + m["claims"].replace("\n", "; ")[:600] if m.get("claims") else "")
                + (" | how we talked about it before: " + m["talk_track_hint"][:400] if m.get("talk_track_hint") else ""))
        if len(line) > per:
            line, trimmed = line[:per - 1] + "…", True
        lines.append(line)
        print(f"asset library: slide {h['slide']} -> {m['asset_key']} (distance {m['distance']})")
    head = "\n".join(lines)[:CAP] + "\n\n"
    if trimmed:
        print(f"WARNING: graphic context trimmed to fit {CAP} chars ({len(hits)} graphics)")
    room = 14000 - len(head)
    if len(body) > room:   # trim each slide's on-screen line first, then hard-cut, and say so
        body2 = re.sub(r"(ON SCREEN: )([^\n]{%d})[^\n]*" % 250, r"\1\2…", body)
        print(f"WARNING: slide text trimmed from {len(body)} to {min(len(body2), room)} chars to fit 14,000"
              + (" (hard cut: the end of the deck is missing)" if len(body2) > room else ""))
        body = body2[:room]
    return head + body


cmd, t0 = sys.argv[1], time.time()
if cmd == "start":
    ctx = json.load(open(sys.argv[2]))
    # 15 Dec 2026 (Alf): research-phase FACT CHECK gate. Every claim sourced, dated, true for the send window. See factcheck.py.
    from factcheck import check as fact_check
    ferrs = fact_check(ctx)
    if ferrs and "--facts-ok" not in sys.argv:
        sys.exit("FACT CHECK failed, script not started:\n - " + "\n - ".join(ferrs) + "\nFix the context, or override: --facts-ok \"<reason>\"")
    if ferrs:
        print("FACT CHECK overridden (" + sys.argv[sys.argv.index("--facts-ok") + 1] + "):\n - " + "\n - ".join(ferrs))
    body = with_assets(ctx, text(sys.argv[3]))
    cj = json.dumps(ctx, ensure_ascii=False)
    if len(cj) > 8500:   # 14 Dec 2026: the run row's text column cuts longer contexts, and later stages lose them
        sys.exit(f"context is {len(cj)} chars; keep it under 8,500 (trim wording_rules / impact) so later stages can read it")
    r = post("/start", {"context_json": cj, "input_text": body[:14000], "topic": ctx.get("topic", "")})
    wait(r["run_id"], t0)
elif cmd == "next":
    r = post("/next", {"run_id": sys.argv[2], "stage": sys.argv[3], "input_text": text(sys.argv[4])[:14000]})
    if r.get("status") != "running":
        raise SystemExit(f"Not started: {r}")
    wait(sys.argv[2], t0)
elif cmd == "result":
    print(json.dumps(post("/result", {"run_id": sys.argv[2]}), indent=1, ensure_ascii=False))
