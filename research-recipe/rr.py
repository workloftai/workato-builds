#!/usr/bin/env python3
"""Bob's client for the Research Recipe. rr.py plan "<topic>" [--audience A] [--have H] [--slug S] [--json]
Prints the scope line, the paste-ready Otto prompt, the Rhea brief and the Plaud terms. Saves the run to runs/."""
import argparse, datetime, json, os, subprocess
HERE = os.path.dirname(os.path.realpath(__file__))
API = "https://<your-api-platform-host>/research-v1"
KEY = open(os.path.join(HERE, ".api_key")).read().strip()


def plan(topic, audience="", have="", slug=""):
    body = {"topic": topic, "audience": audience, "have": have, "slug": slug}
    for _ in range(2):
        r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + "/plan", "-H", "Content-Type: application/json",
                            "-H", "API-TOKEN: " + KEY, "-d", json.dumps(body)], capture_output=True, text=True)
        try:
            out = json.loads(r.stdout)
            break
        except Exception:
            out = {"status": "error", "error": "bad response: " + r.stdout[:400]}
    os.makedirs(os.path.join(HERE, "runs"), exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    json.dump({"request": body, "response": out}, open(os.path.join(HERE, "runs", f"{stamp}-{(out.get('slug') or 'run')}.json"), "w"), indent=1)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan"]); ap.add_argument("topic")
    ap.add_argument("--audience", default=""); ap.add_argument("--have", default=""); ap.add_argument("--slug", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    o = plan(a.topic, a.audience, a.have, a.slug)
    if a.json or o.get("status") != "ok":
        print(json.dumps(o, indent=1, ensure_ascii=False)); raise SystemExit(0 if o.get("status") == "ok" else 1)
    print("SCOPE:", o["scope_line"]); print("SLUG:", o["slug"]); print("PLAUD:", o["plaud_terms"])
    print("OUTLINE:", o["report_outline"]); print("\n--- OTTO PROMPT ---\n" + o["otto_prompt"]); print("\n--- RHEA BRIEF ---\n" + o["rhea_brief"])
