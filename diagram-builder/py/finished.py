import json

# Diagram Builder, Run step 6b, DETERMINISTIC: did /diagram/finish store the outcome? If not, the job fails (the catch then marks the
# run failed and alerts), so Result never sits on "running" and dg.py never waits for nothing.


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
    if vps.get("status") == "failed" or r.get("status") != "ok":
        return {"ok": "no", "error": "outcome not stored: " + str(r.get("error") or vps.get("error") or "no answer")[:300]}
    return {"ok": "yes", "error": ""}
