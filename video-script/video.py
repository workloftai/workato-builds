#!/usr/bin/env python3
"""Bob's client for the staged Video script recipe (Workato, Alf Builds). Each call waits for the stage and prints its output.
  video.py start <context.json> <plaud.txt>          -> stage script (prints run_id, script, questions)
  video.py next <run_id> revise <notes.txt|"notes">  -> stage revise
  video.py next <run_id> post <transcript.txt>       -> stage post
  video.py next <run_id> proof <transcript.txt>      -> stage proof (spelling/grammar fixes + questions for Alfred)
  video.py result <run_id>
Runs saved to runs/<run_id>.json."""
import json, os, subprocess, sys, time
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


cmd, t0 = sys.argv[1], time.time()
if cmd == "start":
    ctx = json.load(open(sys.argv[2]))
    r = post("/start", {"context_json": json.dumps(ctx, ensure_ascii=False), "input_text": text(sys.argv[3])[:14000], "topic": ctx.get("topic", "")})
    wait(r["run_id"], t0)
elif cmd == "next":
    r = post("/next", {"run_id": sys.argv[2], "stage": sys.argv[3], "input_text": text(sys.argv[4])[:14000]})
    if r.get("status") != "running":
        raise SystemExit(f"Not started: {r}")
    wait(sys.argv[2], t0)
elif cmd == "result":
    print(json.dumps(post("/result", {"run_id": sys.argv[2]}), indent=1, ensure_ascii=False))
