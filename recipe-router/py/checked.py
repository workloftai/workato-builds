import json

# Recipe router, DETERMINISTIC: did the VPS call really succeed? (G162: a 200 with status failed must fail the job, not pass)


def _dec(v):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "{}")
            except Exception:
                return {}
    return v if isinstance(v, dict) else {}


def main(input):
    vps = _dec(input.get("vps_json"))
    res = _dec(vps.get("result_json")) if "result_json" in vps else vps
    ok = vps.get("status") == "ok" and res.get("status") == "ok"
    return {"ok": "yes" if ok else "no", "written": str(res.get("written", "")).lower(), "alert": str(res.get("alert") or ""),
            "error": "" if ok else str(res.get("error") or vps.get("error") or "empty answer")[:300]}
