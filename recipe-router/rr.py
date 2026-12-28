#!/usr/bin/env python3
"""Bob's client for the Recipe router (Workato, Alf Builds). Used by ~/workato/recipe-library/hook.py and the reply guard.
  rr.py route "<text>" [--source test]      the verdict (JSON), with the round-trip time
  rr.py outcome <correlation_id> yes|no ["<override reason>"] [--source test]
  rr.py report [--test|--fail]              run the weekly report now (async)"""
import json, os, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("RECIPE_ROUTER_URL", "https://apim.workato.com/<your-api-handle>/recipe-router-v1")


def call(path, payload, timeout=4.0):
    key = open(os.path.join(HERE, ".api_key")).read().strip()
    req = urllib.request.Request(f"{BASE}/{path}", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "API-TOKEN": key})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


if __name__ == "__main__":
    a = sys.argv[1:]
    src = a[a.index("--source") + 1] if "--source" in a else "bob"
    if a[:1] == ["route"] and len(a) > 1:
        t = time.time()
        out = call("route", {"text": a[1], "source": src, "correlation_id": f"cli-{int(t * 1000)}"}, timeout=30)
        print(json.dumps(dict(out, ms=int((time.time() - t) * 1000))))
    elif a[:1] == ["outcome"] and len(a) > 2:
        print(json.dumps(call("outcome", {"correlation_id": a[1], "followed": a[2], "override_reason": a[3] if len(a) > 3 and not a[3].startswith("--") else "",
                                          "source": src}, timeout=30)))
    elif a[:1] == ["report"]:
        print(json.dumps(call("report", {"test": "fail" if "--fail" in a else "yes" if "--test" in a else "no"}, timeout=30)))
    else:
        sys.exit(__doc__)
