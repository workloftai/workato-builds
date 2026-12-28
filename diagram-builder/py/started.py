import json

# Diagram Builder, Start step 3, DETERMINISTIC: did the VPS record the run? (refused = a redraft of a redraft, or an unknown parent)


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
    r = _dec(vps.get("result_json")) if "result_json" in vps else vps
    st = r.get("status")
    if vps.get("status") == "failed" or st not in ("ok", "refused"):
        return {"ok": "no", "status": "failed", "error": "VPS did not record the run: " + str(r.get("error") or vps.get("error") or "no answer")[:300]}
    return {"ok": "yes" if st == "ok" else "no", "status": "accepted" if st == "ok" else "refused", "error": str(r.get("error") or "")}
