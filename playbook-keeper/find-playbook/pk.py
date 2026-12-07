#!/usr/bin/env python3
"""Bob's client for Playbook Keeper. pk.py find "<text>" -> prints the JSON response."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.realpath(__file__))
API = "https://apim.workato.com/<your-api-handle>/playbook-keeper-v1"
KEY = open(os.path.join(HERE, ".api_key")).read().strip()


def find(text):
    r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + "/find", "-H", "Content-Type: application/json",
                        "-H", "API-TOKEN: " + KEY, "-d", json.dumps({"text": text})], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"status": "error", "error": "bad response: " + r.stdout[:400]}


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "find":
        raise SystemExit(__doc__)
    print(json.dumps(find(" ".join(sys.argv[2:])), indent=1, ensure_ascii=False))
