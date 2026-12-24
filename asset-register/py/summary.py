import json
import datetime


def main(input):
    """DETERMINISTIC: what the register says right now. Counts by type / status / owner, the 10 assets with most failures in
    the last 7 days, live assets idle for idle_days or more, and live assets nobody has reviewed yet."""
    idle_days = int(input.get("idle_days") or 14)
    cmap = json.loads(input.get("register_cols") or "{}")
    rev = {v: k for k, v in cmap.items() if k != "__record_id"}
    rows = [{rev.get(k, k): v for k, v in (r or {}).items()} for r in (json.loads(input.get("register_json") or "[]") or [])]
    now = datetime.datetime.now(datetime.timezone.utc)
    live = [r for r in rows if r.get("status") not in ("gone",)]
    counts = {}
    for r in rows:
        t = counts.setdefault(r.get("type") or "?", {"total": 0, "by_status": {}, "by_owner": {}})
        t["total"] += 1
        t["by_status"][r.get("status") or "?"] = t["by_status"].get(r.get("status") or "?", 0) + 1
        t["by_owner"][r.get("owner") or "?"] = t["by_owner"].get(r.get("owner") or "?", 0) + 1

    def num(v):
        try:
            return int(float(v))
        except Exception:
            return 0

    def age_days(v):
        try:
            t = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=datetime.timezone.utc)
            return (now - t).days
        except Exception:
            return None

    active = [r for r in live if r.get("status") in ("enabled", "running")]
    top = sorted([r for r in active if num(r.get("fails_7d")) > 0], key=lambda r: -num(r.get("fails_7d")))[:10]
    top_fails = [{"asset_id": r["asset_id"], "name": r.get("name"), "fails_7d": num(r.get("fails_7d")), "runs_7d": num(r.get("runs_7d"))} for r in top]
    idle = []
    for r in active:
        a = age_days(r.get("last_activity"))
        if a is None or a >= idle_days:
            idle.append({"asset_id": r["asset_id"], "name": r.get("name"), "idle_days": a})
    idle.sort(key=lambda x: -(x["idle_days"] if x["idle_days"] is not None else 10 ** 6))
    never = [r for r in live if not r.get("last_reviewed")]
    line = (f"{len(rows)} assets ({len(active)} active). " +
            ", ".join(f"{t}: {c['total']}" for t, c in sorted(counts.items())) +
            f". {len(top_fails)} failing this week, {len(idle)} idle {idle_days}+ days or never seen running, {len(never)} never reviewed.")
    return {"ok": "true", "total": str(len(rows)), "active": str(len(active)), "counts_json": json.dumps(counts),
            "top_fails_json": json.dumps(top_fails), "idle_json": json.dumps(idle[:50]), "n_idle": str(len(idle)),
            "never_reviewed": str(len(never)), "summary_line": line}
