import json

# Diagram Builder, Run step 6, DETERMINISTIC: read the VPS answer (render + Graphics check) and route it (H01): passed only when the
# check says PASS (every score 4 or more); FIX -> needs_review with the check's fixes (Bob may start ONE redraft with them).
# A VPS failure (render or check did not happen) is ok=no, which fails the job (the catch alerts).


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
    out = {"ok": "no", "status": "failed", "png_url": "", "verdict": "", "min_score": "", "scores_json": "[]", "fixes_json": "[]",
           "summary": "", "error": "", "steps_json": "[]", "finish_json": ""}
    if vps.get("status") == "failed" or r.get("status") != "ok":
        out["error"] = "render or graphics check failed: " + str(r.get("error") or vps.get("error") or "no answer")[:400]
        return out   # ok=no: the job fails and the catch records it and alerts
    try:
        low = min(int(v) for f in json.loads(r.get("scores_json") or "[]") for v in (f.get("scores") or {}).values())
    except Exception:
        low = None
    passed = r.get("verdict") == "PASS" and low is not None and low >= 4   # the check's own verdict AND every score >= 4
    out.update(ok="yes", status="passed" if passed else "needs_review", png_url=str(r.get("png_url") or ""),
               verdict=str(r.get("verdict") or ""), min_score=str(low if low is not None else r.get("min_score") or ""),
               scores_json=str(r.get("scores_json") or "[]"), fixes_json=str(r.get("fixes_json") or "[]"), summary=str(r.get("summary") or ""))
    pt, ct = int(input.get("prompt_tokens") or 0), int(input.get("completion_tokens") or 0)
    ln = lambda k: len(str(input.get(k) or ""))
    out["steps_json"] = json.dumps([   # chars_in / chars_out on WORKFLOW steps: what the Python read and wrote (Build Ledger 'avoided' tokens)
        {"n": 1, "name": "Check the brief, pick the format, build the request (Python)", "role": "WORKFLOW",
         "chars_in": ln("brief"), "chars_out": ln("request_json")},
        {"n": 2, "name": "Draft the diagram content (Model Gateway)", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
        {"n": 3, "name": "Enforce word caps, spelling, numbers (Python)", "role": "WORKFLOW",
         "chars_in": int(input.get("raw_chars") or 0), "chars_out": ln("spec_json")},
        {"n": 4, "name": "Render PNG + Graphics check (VPS + recipe)", "role": "ACTION"},
        {"n": 5, "name": "Route: pass only at 4/5 or more (Python)", "role": "WORKFLOW", "chars_in": ln("vps_json"), "chars_out": 0}])
    out["finish_json"] = json.dumps({"run_id": str(input.get("run_id") or ""), "status": out["status"], "error": "",
                                     "spec_json": str(input.get("spec_json") or ""), "png_url": out["png_url"], "verdict": out["verdict"],
                                     "min_score": out["min_score"], "scores_json": out["scores_json"], "fixes_json": out["fixes_json"],
                                     "summary": out["summary"], "job_id": str(input.get("job_id") or "")})
    return out
