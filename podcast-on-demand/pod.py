#!/usr/bin/env python3
"""Bob's client for Podcast on demand (Workato, Alf Builds). Every podcast is a Workato job (run row + Build Ledger + email).
  pod.py start "<title>" <source.txt> [--focus "..."] [--format deep_dive|brief|critique|debate] [--email someone@x]
      -> POST /podcast/start, prints run_id (202)
  pod.py wait <run_id> [--timeout 2400]
      -> polls POST /podcast/result every 20 s, prints status + mp3_url, downloads the MP3 to out/<run_id>.mp3
  pod.py result <run_id>   -> one poll, raw JSON
Source docs: public facts only (they go into a personal Google account). Engine: Gemini Notebook only."""
import argparse, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.realpath(__file__))
API = "https://apim.workato.com/<your-api-handle>/podcast-v1/podcast"


def post(path, body):
    key = open(os.path.join(HERE, ".api_key")).read().strip()
    r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + path, "-H", "Content-Type: application/json",
                        "-H", "API-TOKEN: " + key, "-d", json.dumps(body)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        raise SystemExit(f"API error on {path}: {r.stdout[:400]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["start", "wait", "result"])
    ap.add_argument("a")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--focus", default="")
    ap.add_argument("--format", default="deep_dive")
    ap.add_argument("--email", default="")
    ap.add_argument("--timeout", type=int, default=2400)
    x = ap.parse_args()
    if x.cmd == "start":
        src = open(x.b).read() if x.b and os.path.isfile(x.b) else (x.b or "")
        if not src.strip():
            raise SystemExit("source text is empty")
        r = post("/start", {"title": x.a, "source_text": src, "focus": x.focus, "format": x.format, "email_to": x.email})
        print(json.dumps(r))
        return
    if x.cmd == "result":
        print(json.dumps(post("/result", {"run_id": x.a}), indent=1))
        return
    t0 = time.time()
    while True:
        r = post("/result", {"run_id": x.a})
        st = r.get("status")
        if st in ("done", "failed", "not_found") or time.time() - t0 > x.timeout:
            break
        time.sleep(20)
    print(json.dumps(r, indent=1))
    if st == "done" and r.get("mp3_url"):
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        out = os.path.join(HERE, "out", f"{x.a}.mp3")
        subprocess.run(["curl", "-sL", "-A", "Mozilla/5.0", "-o", out, r["mp3_url"]], check=False)
        print("MP3:", out, os.path.getsize(out) if os.path.exists(out) else 0, "bytes")
    elif st != "done":
        sys.exit(1)


if __name__ == "__main__":
    main()
