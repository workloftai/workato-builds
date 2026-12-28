import json

# Diagram Builder, Result step 2, DETERMINISTIC: the run's state from the VPS, field by field.
FIELDS = ["run_id", "status", "error", "png_url", "verdict", "min_score", "scores_json", "fixes_json", "summary", "spec_json", "redraft_of"]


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
    if vps.get("status") == "failed":
        return dict({k: "" for k in FIELDS}, status="failed", error="VPS unreachable: " + str(vps.get("error") or "")[:300])
    return {k: str(r.get(k) or "") for k in FIELDS}
