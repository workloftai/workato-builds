import json
from datetime import datetime, timedelta, timezone

# Recipe router, Weekly step 3, DETERMINISTIC: the last 7 days. Requests, verdict counts, how often Bob followed the verdict (joined on
# correlation_id with the outcomes table), the override reasons, and NEW verdicts (new recipes to plan). Test rows (source test) are
# left out of real reports; a test report looks only at test rows. Alert when follow-through is under 80% on at least 5 outcomes.
FLOOR, MIN_OUTCOMES = 0.8, 5


def _rows(rows_json, cols_json):
    try:
        rows = json.loads(rows_json or "[]") or []
        cols = json.loads(cols_json or "{}") or {}
    except Exception:
        return []
    back = {v: k for k, v in cols.items()}
    return [{back.get(k, k): v for k, v in (r or {}).items()} for r in rows if isinstance(r, dict)]


def main(input):
    test = str(input.get("test") or "").strip().lower() in ("yes", "true", "1", "fail")
    if str(input.get("test") or "").strip().lower() == "fail":   # forced-fail test: proves the catch block runs
        return {"ok": "no", "error": "forced failure (test=fail)", "line": "", "board_body_json": "", "steps_json": "[]", "is_test": "yes"}
    now = datetime.fromisoformat(str(input.get("now") or "").replace("Z", "+00:00"))
    since = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
    keep = (lambda r: r.get("source") == "test") if test else (lambda r: r.get("source") != "test")
    routes = [r for r in _rows(input.get("routes_json"), input.get("routes_cols")) if keep(r) and (r.get("ts") or "") >= since]
    outs = {r.get("correlation_id"): r for r in _rows(input.get("outcomes_json"), input.get("outcomes_cols")) if keep(r)}
    capped = len(json.loads(input.get("routes_json") or "[]")) >= 1000
    counts = {v: sum(1 for r in routes if r.get("verdict") == v) for v in ("USE", "CHANGE", "NEW", "NONE")}
    judged = [(r, outs[r["correlation_id"]]) for r in routes if r.get("correlation_id") in outs]
    followed = sum(1 for _, o in judged if o.get("followed") == "yes")
    rate = followed / len(judged) if judged else None
    overrides = [o.get("override_reason") or "" for _, o in judged if o.get("followed") != "yes"][:3]
    new = [r.get("text", "")[:60] for r in routes if r.get("verdict") == "NEW"][:3]
    line = (f"{len(routes)} requests routed: {counts['USE']} use, {counts['CHANGE']} change, {counts['NEW']} new, {counts['NONE']} none. "
            + (f"Followed {followed} of {len(judged)} ({rate:.0%})." if judged else "No outcomes recorded yet.")
            + (f" Overrides: {'; '.join(overrides)}." if overrides else "")
            + (f" New recipe asks: {'; '.join(new)}." if new else "")
            + (" (table read capped at 1000 rows)" if capped else ""))
    alert = "fail" if (rate is not None and len(judged) >= MIN_OUTCOMES and rate < FLOOR) else "ok"
    iso = now.isocalendar()
    board = {"week": f"{iso[0]}-W{iso[1]:02d}", "line": line[:290], "alert": alert, "test": "yes" if test else "no"}
    steps = [{"n": 1, "name": "Read routing + outcomes", "role": "ACTION"}, {"n": 2, "name": "Weekly summary (Python)", "role": "WORKFLOW"},
             {"n": 3, "name": "Board line + follow-through alert (VPS)", "role": "ACTION"}]
    return {"ok": "yes", "error": "", "line": line, "board_body_json": json.dumps(board), "steps_json": json.dumps(steps),
            "is_test": "yes" if test else "no"}
