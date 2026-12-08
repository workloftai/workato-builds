#!/usr/bin/env python3
"""Call the Recipe Recipe (Workato) and print the blueprint. Saves every run to runs/.
Usage: recipe-recipe "job in plain English" [--systems "Zendesk, Slack"] [--volume "200/day"] [--notes "..."] [--json]"""
import argparse, datetime, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.realpath(__file__))
API = os.environ["WORKATO_APIM_BASE"].rstrip("/") + "/recipe-recipe-v1/plan"
ap = argparse.ArgumentParser(); ap.add_argument("job"); ap.add_argument("--systems", default=""); ap.add_argument("--volume", default="")
ap.add_argument("--notes", default=""); ap.add_argument("--json", action="store_true"); a = ap.parse_args()
body = {"job": a.job, "systems": a.systems, "volume": a.volume, "notes": a.notes}
t0 = time.time()
KEY = open(os.path.join(HERE, ".api_key")).read().strip()
BASE = API.rsplit("/", 1)[0]


def post(url, payload, timeout=35):
    return subprocess.run(["curl", "-s", "-m", str(timeout), "-X", "POST", url, "-H", "Content-Type: application/json",
                           "-H", "API-TOKEN: " + KEY, "-d", json.dumps(payload)], capture_output=True, text=True)


# 8 Dec 2026 (Optimiser #2): async first. /start returns a run id at once, the worker plans off the 30 s API limit,
# /result is polled. Falls back to the sync /plan if the async path fails. Same output either way.
r, mode = None, "async"
try:
    st = json.loads(post(BASE + "/start", body).stdout or "{}")
except Exception:
    st = {}
rid = st.get("run_id")
while rid and time.time() - t0 < 240:
    time.sleep(3)
    try:
        rr = json.loads(post(BASE + "/result", {"run_id": rid}).stdout or "{}")
    except Exception:
        continue
    if rr.get("status") == "done" and rr.get("response_json"):
        class _R: pass
        r = _R(); r.stdout = rr["response_json"]; r.stderr = ""
        break
    if rr.get("status") == "failed":
        print(f"(async run {rid} failed: {rr.get('error', '')[:200]}; falling back to sync /plan)", file=sys.stderr)
        break
if r is None:
    mode = "sync"
    for attempt in (1, 2):   # API Platform cuts sync jobs at 30 s; retry once on a timeout or 5xx
        r = post(API, body)
        if r.stdout.strip().startswith("{") and '"blueprint_md"' in r.stdout:
            break
secs = time.time() - t0
try:
    res = json.loads(r.stdout)
except Exception:
    raise SystemExit(f"Recipe Recipe call failed after {secs:.1f}s: {r.stdout[:500]} {r.stderr[:300]}")
os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
slug = re.sub(r"[^a-z0-9]+", "-", a.job.lower())[:40].strip("-")
path = os.path.join(HERE, "runs", datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + slug + ".json")
json.dump({"request": body, "response": res, "wall_s": round(secs, 2), "mode": mode, "run_id": rid}, open(path, "w"), indent=1)
if a.json:
    print(json.dumps(res, indent=1))
else:
    print(res.get("blueprint_md") or res)
    print(f"\n---\n{secs:.1f}s ({mode}), {res.get('rule_count')} rules matched, model {res.get('model')}, "
          f"{res.get('prompt_tokens')} in / {res.get('completion_tokens')} out tokens. Saved {path}")
