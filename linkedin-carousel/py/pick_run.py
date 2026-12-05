import json


def main(input):
    """DETERMINISTIC: return the carousel_runs row for run_id (column ids -> names); status not_found when absent."""
    cols = json.loads(input.get("cols_json") or "{}")   # column id -> name
    try:
        rows = json.loads(input.get("records_json") or "[]")
    except Exception:
        rows = []
    if isinstance(rows, dict):
        rows = rows.get("records") or []
    names = ["status", "run_id", "topic", "pdf_url", "html_url", "pages", "checks", "error", "function_job_id"]
    out = {k: "" for k in names}
    want = str(input.get("run_id") or "").strip()
    hits = [r for r in rows if isinstance(r, dict) and str(r.get(next((k for k, v in cols.items() if v == "run_id"), "run_id")) or "").strip() == want]
    if not hits:
        out.update(status="not_found", run_id=want)
        return out
    for k, v in hits[-1].items():
        n = cols.get(k, k)
        if n in out:
            out[n] = "" if v is None else str(v)
    out["status"] = out["status"] or "running"
    return out
