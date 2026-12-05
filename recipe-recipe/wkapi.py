"""Tiny Workato developer-API helper; token from the WORKATO_API_TOKEN env var (never printed)."""
import json, os, urllib.request, urllib.error
TOKEN = os.environ["WORKATO_API_TOKEN"]   # a Workato API client token (developer API)
BASE = os.environ.get("WORKATO_BASE_URL", "https://www.workato.com").rstrip("/")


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
