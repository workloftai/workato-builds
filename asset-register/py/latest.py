import json


def rows_from(raw, cols):
    cmap = json.loads(cols or "{}")
    rev = {v: k for k, v in cmap.items() if k != "__record_id"}
    return [{rev.get(k, k): v for k, v in (r or {}).items()} for r in (json.loads(raw or "[]") or [])]


def main(input):
    """DETERMINISTIC: the most recent review row, and the high findings first seen in that run (for Bob's board items)."""
    reviews = sorted(rows_from(input.get("reviews_json"), input.get("reviews_cols")), key=lambda r: str(r.get("reviewed_at") or ""))
    if not reviews:
        return {"run_id": "", "reviewed_at": "", "digest": "no review yet", "n_open": "0", "n_new": "0", "n_fixed": "0", "new_high_json": "[]"}
    last = reviews[-1]
    new_high = [{"key": f.get("finding_key"), "rule": f.get("rule_id"), "name": f.get("name"), "evidence": f.get("evidence"), "fix": f.get("fix")}
                for f in rows_from(input.get("findings_json"), input.get("findings_cols"))
                if f.get("run_id") == last.get("run_id") and f.get("severity") == "high" and f.get("first_seen") == f.get("last_seen")
                and f.get("status") == "open"]
    return {"run_id": last.get("run_id") or "", "reviewed_at": last.get("reviewed_at") or "", "digest": last.get("digest") or "",
            "n_open": last.get("n_open") or "0", "n_new": last.get("n_new") or "0", "n_fixed": last.get("n_fixed") or "0",
            "new_high_json": json.dumps(new_high)}
