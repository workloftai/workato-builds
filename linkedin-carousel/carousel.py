#!/usr/bin/env python3
"""Make a LinkedIn carousel through the Workato recipe (your Workato project): POST /carousel, poll /carousel/result, download the PDF.
Usage: carousel.py <source file> "<topic>" [--handle "Alfred Churchill"] [--out file.pdf]"""
import argparse, json, os, subprocess, time, urllib.request
HERE = os.path.dirname(os.path.realpath(__file__))
API = os.environ["WORKATO_APIM_BASE"].rstrip("/") + "/linkedin-carousel-v1"
KEY = open(os.path.join(HERE, ".api_key")).read().strip()
ap = argparse.ArgumentParser(); ap.add_argument("source"); ap.add_argument("topic")
ap.add_argument("--handle", default="Alfred Churchill"); ap.add_argument("--out", default=""); a = ap.parse_args()


def post(path, body):
    r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + path, "-H", "Content-Type: application/json",
                        "-H", "API-TOKEN: " + KEY, "-d", json.dumps(body)], capture_output=True, text=True)
    return json.loads(r.stdout)


t0 = time.time()
start = post("/carousel", {"topic": a.topic, "source_text": open(a.source).read(), "handle": a.handle})
rid = start.get("run_id")
print("started", rid, start.get("status"))
res = {}
for _ in range(40):
    time.sleep(5)
    res = post("/carousel/result", {"run_id": rid})
    if res.get("status") in ("done", "failed"):
        break
print(json.dumps(res, indent=1))
if res.get("status") == "done":
    out = a.out or os.path.join(HERE, "out", f"carousel-{rid}.pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    urllib.request.urlretrieve(res["pdf_url"], out)
    print(f"PDF {out} ({time.time() - t0:.0f}s end to end)")
