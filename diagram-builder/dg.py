#!/usr/bin/env python3
"""Bob's client for Diagram Builder (Workato, Alf Builds), 28 Dec 2026.
  dg.py make --brief "<what it must say>" [--audience "..."] [--format portrait|landscape] [--test|--fail] [--out file.png]
        Start -> wait for Result -> if needs_review, ONE redraft with the Graphics check's fixes -> wait -> save the PNG.
        Exit 0 when the final draft passed (every check 4/5 or more), 2 when it still needs review, 1 on error.
  dg.py start --brief "..." [--audience ...] [--format ...] [--redraft-of <run_id> --redraft-notes "..."] [--test|--fail]
  dg.py result <run_id>
Runs saved to runs/. Only a passed diagram goes to Alf (Graphics check rule, 21 Dec)."""
import argparse, datetime, json, os, subprocess, sys, time, urllib.request
HERE = os.path.dirname(os.path.realpath(__file__))
BASE = "https://apim.workato.com/<your-api-handle>/diagram-builder-v1"
KEY = open(os.path.join(HERE, ".api_key")).read().strip()


def post(path, payload):
    r = subprocess.run(["curl", "-s", "-m", "40", "-X", "POST", f"{BASE}/{path}", "-H", "Content-Type: application/json",
                        "-H", "API-TOKEN: " + KEY, "-d", json.dumps(payload)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        return {"status": "failed", "error": "unreadable answer: " + r.stdout[:200]}


def start(a, redraft_of="", notes=""):
    body = {"brief": a.brief, "audience": a.audience or "", "brand": "workloft", "format": a.format or "",
            "redraft_of": redraft_of, "redraft_notes": notes, "test": "fail" if a.fail else "yes" if a.test else "no"}
    return post("start", body)


def wait(run_id, limit=240):
    t0 = time.time()
    while time.time() - t0 < limit:
        r = post("result", {"run_id": run_id})
        if r.get("status") not in ("running", "", None):
            return r
        time.sleep(6)
    return {"status": "timeout", "run_id": run_id, "error": f"no result after {limit} s"}


def save(rec):
    os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
    json.dump(rec, open(os.path.join(HERE, "runs", f"{datetime.datetime.now():%Y%m%d-%H%M%S}.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["make", "start", "result"]); ap.add_argument("run_id", nargs="?")
    ap.add_argument("--brief"); ap.add_argument("--audience"); ap.add_argument("--format")
    ap.add_argument("--redraft-of", default=""); ap.add_argument("--redraft-notes", default="")
    ap.add_argument("--test", action="store_true"); ap.add_argument("--fail", action="store_true"); ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "result":
        print(json.dumps(post("result", {"run_id": a.run_id}), indent=1)); sys.exit(0)
    if not a.brief:
        sys.exit("--brief is required")
    if a.cmd == "start":
        print(json.dumps(start(a, a.redraft_of, a.redraft_notes), indent=1)); sys.exit(0)
    s = start(a)
    print("start:", s)
    if s.get("status") != "accepted":
        save({"brief": a.brief, "start": s}); sys.exit(1)
    r = wait(s["run_id"])
    print("draft 1:", r.get("status"), r.get("min_score"), r.get("error", "")[:200])
    rounds = [r]
    if r.get("status") == "needs_review" and not a.fail:
        fixes = r.get("fixes_json") or ""
        notes = "; ".join(json.loads(fixes)) if fixes.startswith("[") and fixes != "[]" else (r.get("error") or r.get("summary") or "")
        s2 = start(a, s["run_id"], notes[:800])
        print("redraft:", s2)
        if s2.get("status") == "accepted":
            r = wait(s2["run_id"]); rounds.append(r)
            print("draft 2:", r.get("status"), r.get("min_score"), r.get("error", "")[:200])
    save({"brief": a.brief, "audience": a.audience, "rounds": rounds})
    if r.get("png_url") and a.out:
        urllib.request.urlretrieve(r["png_url"], a.out); print("saved", a.out)
    print(json.dumps({k: r.get(k) for k in ("run_id", "status", "png_url", "verdict", "min_score", "scores_json")}, indent=1))
    sys.exit(0 if r.get("status") == "passed" else 2 if r.get("status") == "needs_review" else 1)
