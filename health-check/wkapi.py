"""Tiny Workato developer-API helper; token read from wk-dev/profiles.env (never printed)."""
import json, os, urllib.request, urllib.error
ENV = dict(l.strip().split("=", 1) for l in open(os.path.expanduser("~/workato/wk-dev/profiles.env")) if "=" in l)
TOKEN, BASE = ENV["TOKEN"], (ENV.get("BASE_URL") or "https://www.workato.com").rstrip("/")


def call(method, url, body=None):
    url = url if url.startswith("http") else BASE + url
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read()
            return r.status, (json.loads(t) if t else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:800]
