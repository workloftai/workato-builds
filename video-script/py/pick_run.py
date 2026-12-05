import json


def main(input):
    """DETERMINISTIC: find the video_runs row for run_id (get_records ignores the column filter, G05); column ids -> names."""
    cols = json.loads(input.get("cols_json") or "{}")   # column id -> name (includes the hidden Record ID column)
    try:
        rows = json.loads(input.get("records_json") or "[]")
    except Exception:
        rows = []
    if isinstance(rows, dict):
        rows = rows.get("records") or []
    names = ["record_id", "status", "run_id", "stage", "topic", "script_md", "post_text", "questions", "checks", "error",
             "versions_json", "function_job_id"]
    out = {k: "" for k in names}
    want = str(input.get("run_id") or "").strip()
    hit = None
    for r in rows:
        n = {cols.get(k, k): v for k, v in (r or {}).items()}
        if str(n.get("run_id") or "").strip() == want:
            hit = n
    if not hit:
        out.update(status="not_found", run_id=want)
        return out
    for k in names:
        v = hit.get(k)
        out[k] = "" if v is None else str(v)
    try:
        out["versions_json"] = str(len(json.loads(out["versions_json"] or "[]")))   # just the count for the API caller
    except Exception:
        out["versions_json"] = "0"
    out["status"] = out["status"] or "running"
    return out
