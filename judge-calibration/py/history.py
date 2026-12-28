import json

# Judge calibration, Run step 2, DETERMINISTIC: from the data table, what is the newest pair we have, which pairs do we know, and the
# trimmed labelled history the VPS uses to pick similar past cases (examples). Test runs use fiction on the VPS, so no history is sent.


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
    rows = [r for r in _rows(input.get("rows_json"), input.get("cols_json")) if (r.get("is_test") or "no") != "yes"]
    since = max([r.get("ts") or "" for r in rows] or [""])
    hist = [{"pair_key": r.get("pair_key") or "", "offer": (r.get("offer") or "")[-400:], "reply": (r.get("reply") or "")[:150],
             "label": r.get("label") or ""} for r in rows if r.get("label") in ("ACCEPT", "CHANGE", "REJECT")]
    body = {"test": "yes" if test else "no", "since": "" if test else since, "max_new": 20, "k": 6,
            "history": [] if test else hist, "known": [] if test else [r.get("pair_key") for r in rows if r.get("pair_key")]}
    run_id = ("test-" if test else "run-") + str(input.get("job_id") or "")[:40]
    return {"run_id": run_id, "since": since, "n_rows": str(len(rows)), "n_history": str(len(hist)), "context_body_json": json.dumps(body)}
