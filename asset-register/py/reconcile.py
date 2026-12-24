import json
import datetime

COLS = ["asset_id", "type", "name", "owner", "status", "source", "last_activity", "runs_7d", "fails_7d", "cost_30d",
        "last_reviewed", "first_seen", "updated_at", "details_json"]
COMPARE = ["type", "name", "owner", "status", "last_activity", "runs_7d", "fails_7d", "cost_30d", "details_json"]
MAX_CELL = 9500   # data table text cells hold 10,000 characters


def iso(v):
    if v in (None, ""):
        return ""
    if isinstance(v, (int, float)):
        return datetime.datetime.fromtimestamp(v, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(v)


def s(v):
    return "" if v is None else str(v)


def from_box(snap):
    """Box assets (automations + MCP servers) from collect.py; the snapshot is the whole truth for source=box."""
    rows = {}
    for a in snap.get("assets") or []:
        aid = s(a.get("id"))
        if not aid:
            continue
        det = {k: v for k, v in a.items() if k not in ("id", "type", "name", "owner", "status", "last_activity",
                                                        "runs_7d", "fails_7d", "spend_30d_gbp")}
        rows[aid] = {"asset_id": aid, "type": s(a.get("type")), "name": s(a.get("name")), "owner": s(a.get("owner") or "bob"),
                     "status": s(a.get("status")), "source": "box", "last_activity": iso(a.get("last_activity")),
                     "runs_7d": s(a.get("runs_7d")), "fails_7d": s(a.get("fails_7d")),
                     "cost_30d": s(a.get("spend_30d_gbp")), "details": det}
    return rows


def from_workato(pages, prev, today):
    """Recipes from the Developer API (exclude_code). The API only gives lifetime job counts, so each row keeps a short
    daily history of them in details and runs_7d / fails_7d are the difference against the entry at least 7 days old
    (or the oldest one, flagged 'partial' until a week of history exists)."""
    rows = {}
    for p in pages:
        items = p.get("items") if isinstance(p, dict) else p
        for r in items or []:
            aid = "rcp:" + s(r.get("id"))
            ok, fail = int(r.get("job_succeeded_count") or 0), int(r.get("job_failed_count") or 0)
            old = {}
            try:
                old = json.loads((prev.get(aid) or {}).get("details_json") or "{}")
            except Exception:
                old = {}
            hist = [h for h in (old.get("history") or []) if isinstance(h, list) and len(h) == 3]
            hist = [h for h in hist if h[0] != today] + [[today, ok, fail]]
            hist = hist[-10:]
            base = None
            for h in hist:
                d = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(h[0])).days
                if d >= 7:
                    base = h
            partial = base is None
            base = base or hist[0]
            det = {"recipe_id": r.get("id"), "folder_id": r.get("folder_id"), "project_id": r.get("project_id"),
                   "lifetime_ok": ok, "lifetime_fail": fail, "lifetime_tasks": r.get("lifetime_task_count"),
                   "version_no": r.get("version_no"), "stop_cause": r.get("stop_cause"), "recipe_updated_at": r.get("updated_at"),
                   "trigger": r.get("trigger_application"), "apps": r.get("action_applications"),
                   "window": "partial" if partial else "7d", "history": hist}
            rows[aid] = {"asset_id": aid, "type": "recipe", "name": s(r.get("name")), "owner": "bob",
                         "status": "running" if r.get("running") else "stopped", "source": "workato",
                         "last_activity": s(r.get("last_run_at")), "runs_7d": s((ok + fail) - (base[1] + base[2])),
                         "fails_7d": s(fail - base[2]), "cost_30d": "", "details": det}
    return rows


def main(input):
    source = input.get("source") or "box"
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp, today = now.strftime("%Y-%m-%dT%H:%M:%SZ"), now.strftime("%Y-%m-%d")
    cmap = json.loads(input.get("register_cols") or "{}")
    rid_key = cmap.get("__record_id")
    rev = {v: k for k, v in cmap.items() if k != "__record_id"}
    prev = {}
    for rec in json.loads(input.get("register_json") or "[]") or []:
        row = {rev.get(k, k): v for k, v in (rec or {}).items()}
        row["record_id"] = (rec or {}).get(rid_key) or row.get("Record ID") or ""
        if row.get("asset_id"):
            prev[row["asset_id"]] = row
    warning = []
    if input.get("register_token"):   # QA 24 Dec: comparing against a partial register would add duplicates, so refuse
        return {"ok": "false", "error": "register has more than 1000 rows: add paging to the read before syncing again (G63)",
                "to_add": [], "to_update": []}
    try:
        if source == "box":
            snap = json.loads(input.get("snapshot_json") or "{}")
            rows = from_box(snap)
            age_h = (now.timestamp() - float(snap.get("collected_at") or 0)) / 3600
            if age_h > 48:
                return {"ok": "false", "error": f"box snapshot is {age_h:.0f} hours old", "to_add": [], "to_update": []}
        else:
            pages = []
            for k in ("page1", "page2", "page3"):
                v = json.loads(input.get(k) or "{}")
                while isinstance(v, str):   # the HTTP body pill arrives JSON-encoded twice when the step has no output schema
                    v = json.loads(v) if v.strip() else {}
                pages.append(v if isinstance(v, dict) else {"items": v})
            if len((pages[2] or {}).get("items") or []) >= 100:
                warning.append("page 3 of recipes is full: add a page step, some recipes were not listed; nothing marked gone")
                input["_no_gone"] = True
            rows = from_workato(pages, prev, today)
    except Exception as e:
        return {"ok": "false", "error": f"could not read the {source} input: {type(e).__name__}: {e}"[:300], "to_add": [], "to_update": []}

    mine = {k: v for k, v in prev.items() if v.get("source") == source}
    live_before = sum(1 for v in mine.values() if v.get("status") != "gone")
    if not rows:
        return {"ok": "false", "error": f"{source} input has no assets; nothing changed", "to_add": [], "to_update": []}
    allow_gone = (live_before == 0 or len(rows) >= 0.8 * live_before) and not input.get("_no_gone")
    if not allow_gone:
        warning.append(f"only {len(rows)} assets against {live_before} before: looks partial, nothing marked gone")

    to_add, to_update, n_same = [], [], 0
    for aid, r in rows.items():
        dj = json.dumps(r.pop("details"), separators=(",", ":"), default=str)
        r["details_json"] = dj if len(dj) <= MAX_CELL else dj[:MAX_CELL]
        old = prev.get(aid)
        if not old:
            to_add.append(dict(r, last_reviewed="", first_seen=stamp, updated_at=stamp))
        elif any(s(old.get(k)) != s(r.get(k)) for k in COMPARE):
            to_update.append(dict(r, record_id=old["record_id"], last_reviewed=s(old.get("last_reviewed")),
                                  first_seen=s(old.get("first_seen")) or stamp, updated_at=stamp))
        else:
            n_same += 1
    n_gone = 0
    if allow_gone:
        for aid, old in mine.items():
            if aid not in rows and old.get("status") != "gone":
                n_gone += 1
                to_update.append({**{k: s(old.get(k)) for k in COLS}, "record_id": old["record_id"], "status": "gone", "updated_at": stamp})
    for r in to_add + to_update:
        for k in COLS:
            r[k] = s(r.get(k))
    n_new, n_changed = len(to_add), len(to_update) - n_gone
    summary = f"{source}: {len(rows)} assets, {n_new} new, {n_changed} changed, {n_gone} gone, {n_same} unchanged"
    steps = [{"kind": "WORKFLOW", "name": "reconcile " + source, "detail": summary}]
    return {"ok": "true", "error": "", "warning": "; ".join(warning), "summary": summary,
            "n_assets": str(len(rows)), "n_new": str(n_new), "n_changed": str(n_changed), "n_gone": str(n_gone), "n_same": str(n_same),
            "to_add": to_add, "to_update": to_update, "steps_json": json.dumps(steps)}
