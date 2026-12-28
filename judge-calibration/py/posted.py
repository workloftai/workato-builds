import json

# Judge calibration, Run step 12b, DETERMINISTIC: did the board line really land? (a failed write must fail the job, not pass silently)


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
    return {"ok": "yes" if ok else "no", "short": str(res.get("short") or ""), "alert": str(res.get("alert") or ""),
            "error": "" if ok else str(res.get("error") or vps.get("error") or "empty answer")[:300]}
