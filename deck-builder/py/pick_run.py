import json


def main(input):
    """DETERMINISTIC: find the deck_runs row for run_id (get_records ignores the column filter, G05); column ids -> names."""
    cols = json.loads(input.get("cols_json") or "{}")
    try:
        rows = json.loads(input.get("records_json") or "[]")
    except Exception:
        rows = []
    if isinstance(rows, dict):
        rows = rows.get("records") or []
    names = ["record_id", "status", "run_id", "title", "slide_count", "slides_1", "slides_2", "slides_3", "slides_4", "error", "created_at", "finished_at", "function_job_id"]
    out = {k: "" for k in names}
    want = str(input.get("run_id") or "").strip()
    hit = None
    for r in rows:
        n = {cols.get(k, k): v for k, v in (r or {}).items()}
        if str(n.get("run_id") or "").strip() == want:
            hit = n
    if not hit:
        out.update(status="not_found", run_id=want)
        out["slides_json"] = "".join(out.pop(k) for k in ("slides_1", "slides_2", "slides_3", "slides_4"))
        return out
    for k in names:
        v = hit.get(k)
        out[k] = "" if v is None else str(v)
    out["status"] = out["status"] or "running"
    out["slides_json"] = "".join(out.pop(k) for k in ("slides_1", "slides_2", "slides_3", "slides_4"))
    return out
