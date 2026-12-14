import datetime
import json

# Health | Run everything: fixed rules, one right answer each (H01). No model.
STALE_HOURS = 26          # a daily check that hasn't run for this long has silently stopped (G40)
FLAKY_24H = 3             # failed jobs in 24 h that count as a problem even when the last job worked
FIX = {
    "recipe:stopped": "Start it: wk recipes start <id> (stop cause in the evidence). If it was stopped on purpose, drop it from expected.json.",
    "recipe:failing": "Read the job error (wk recipes jobs <id>), fix the recipe, push, stop/start, then re-run it.",
    "conn": "Re-authorise the connection in Workato (Connections, then Connect). Every recipe listed in the evidence uses it.",
    "test": "Run the build's qa.json case by hand (hc.py tests --build <build>) and read the response.",
    "alert": "Bob owns this board alert: see the [ALERT] item for the diagnosis.",
    "service:down": "Restart it (render service: ~/workato/animate-story-poc/render-service/run.sh) and check its /health; every job that needs it fails until then.",
    "check:stale": "The daily check did not run: check its cron line and the bob-bg job log.",
    "check:found": "Another daily check found a problem: its own alert or email has the detail and the fix.",
    "connector": "Bob owns the fix (board item [ALERT connectors]). Expired Google or MCP sign-in: Bob sends Alf a fresh consent link to tap on his phone. TRMNL Strava stuck: re-auth Strava + Force Refresh on the My Activity plugin. Usage feed stale: check ~/workloft-statusline/statusline.py.",
    "key": "Bob switches every job listed to the fallback named (a provider that answered today), keeps the old one second in its chain, tests a real run, then tells Alf what moved. Topping the key up is optional, not the fix.",
    "keylog": "A job log hit a credit or expiry error in the last 24 h: Bob finds which key it used and switches it (see the key rows).",
    "recipe:flaky": "It recovered, but failed several times in 24 h: read the failed jobs (wk recipes jobs <id>) before it fails for good.",
}


def hours_since(ts, now):
    if not ts:
        return None
    t = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone.utc)
    return (now - t).total_seconds() / 3600


def evaluate(snap):
    """Pure check over a snapshot. Returns (issues, summary_line). Used by the recipe AND by hc.py locally."""
    now = datetime.datetime.fromisoformat(snap["now"].replace("Z", "+00:00"))
    issues = []

    def add(key, kind, issue, since, evidence):
        issues.append({"issue_key": key, "issue": issue, "since": str(since or "")[:16], "evidence": str(evidence)[:900], "fix": FIX[kind]})

    recipes = snap.get("recipes") or []
    expected = {str(i) for i in snap.get("expected") or []}
    for r in recipes:
        rid = str(r["id"])
        if rid in expected and not r.get("running"):
            add(f"recipe:stopped:{rid}", "recipe:stopped", f"{r['name']} is stopped", r.get("stopped_at"),
                f"recipe {rid}; stop cause: {r.get('stop_cause') or 'none given'}")
        lj = r.get("last_job") or {}
        if rid in expected and lj.get("status") == "failed":
            add(f"recipe:failing:{rid}", "recipe:failing", f"{r['name']}: its last job failed", lj.get("started_at"),
                f"recipe {rid}; {r.get('failed_24h', 0)} failed in 24h; error: {(lj.get('error') or '').strip()[:400]}")
        elif rid in expected and int(r.get("failed_24h") or 0) >= FLAKY_24H:
            add(f"recipe:flaky:{rid}", "recipe:flaky", f"{r['name']}: {r['failed_24h']} failed jobs in 24 h (last one worked)", "",
                f"recipe {rid}")
    for c in snap.get("connections") or []:
        if c.get("used_by") and c.get("status") != "success":
            add(f"conn:{c['id']}", "conn", f"Connection '{c['name']}' is {c.get('status') or 'not connected'}", c.get("lost_at"),
                f"used by: {', '.join(c['used_by'][:8])}; {c.get('error') or ''}")
    for t in snap.get("tests") or []:
        if not t.get("ok"):
            add(f"test:{t['build']}:{t['case']}", "test", f"Saved test failed: {t['build']} / {t['case']}", snap["now"], t.get("detail", ""))
    for sv in snap.get("services") or []:
        if not sv.get("ok"):
            add(f"service:down:{sv['name']}", "service:down", f"{sv['name']} is down", snap["now"], sv.get("detail", ""))
    for c in snap.get("connectors") or []:   # Bob's connectors and feeds (MCP sign-ins, Google tokens, TRMNL, usage feed), 14 Dec
        if not c.get("ok"):
            add(f"connector:{c['name']}", "connector", f"Connector down: {c['name']}", snap["now"], c.get("detail", ""))
    for k in snap.get("keys") or []:   # model/API keys: out of credit, expired, missing (14 Dec)
        if not k.get("ok"):
            add(f"key:{k['name']}", "key", f"{k['name']} key is {k.get('status')}: switch to {k.get('fallback') or 'none working'}", snap["now"],
                f"{k.get('detail', '')}; jobs on it: {', '.join(k.get('jobs') or []) or 'none live'}")
    for h in snap.get("log_hits") or []:
        add(f"keylog:{h['log']}", "keylog", f"Key error in {h['log']} (last 24 h)", snap["now"], h.get("line", ""))
    for a in snap.get("alerts") or []:
        add(f"alert:{a['key']}", "alert", f"Open alert: {a['key']}", a.get("since"), a.get("message", ""))
    for ch in snap.get("daily_checks") or []:
        h = hours_since(ch.get("last_run"), now)
        if h is None or h > STALE_HOURS:
            add(f"check:stale:{ch['name']}", "check:stale", f"Daily check '{ch['name']}' has not run for {'ever' if h is None else str(round(h)) + ' h'}",
                ch.get("last_run"), ch.get("source", ""))
        for prob in ch.get("found") or []:   # one issue per problem, so a second problem in the same check still counts as new
            add(f"check:found:{ch['name']}:{prob[:60]}", "check:found", f"{ch['name']}: {prob}"[:300], ch.get("last_run"), ch.get("source", ""))

    live = sum(1 for r in recipes if str(r["id"]) in expected)
    running = sum(1 for r in recipes if str(r["id"]) in expected and r.get("running"))
    conns = [c for c in snap.get("connections") or [] if c.get("used_by")]
    tests = snap.get("tests") or []
    cons = snap.get("connectors") or []
    line = (f"Health {snap['now'][:10]}: {running}/{live} live recipes running, "
            f"{sum(1 for c in conns if c.get('status') == 'success')}/{len(conns)} connections OK, "
            f"{sum(1 for t in tests if t.get('ok'))}/{len(tests)} saved tests passed, "
            f"{sum(1 for x in snap.get('services') or [] if x.get('ok'))}/{len(snap.get('services') or [])} services up, "
            f"{sum(1 for c in cons if c.get('ok'))}/{len(cons)} connectors OK, "
            f"{sum(1 for k in snap.get('keys') or [] if k.get('ok'))}/{len(snap.get('keys') or [])} API keys OK, "
            f"{len(snap.get('alerts') or [])} open alerts, "
            f"{sum(1 for c in snap.get('daily_checks') or [] if not c.get('found'))}/{len(snap.get('daily_checks') or [])} daily checks clean"
            + (f". {len(issues)} issue(s)" if issues else ". All green"))
    return issues, line


def main(input):
    """DETERMINISTIC recipe step (no model, H01): evaluate the snapshot, diff with open rows in health_issues, email text."""
    empty = {"new_issues": [], "resolved": [], "issues_count": 0, "issues_json": "[]", "has_new": "false", "subject": "",
             "email_body": "", "health_line": "", "as_of": "", "steps_json": "[]"}
    try:
        snap = json.loads(input.get("snapshot_json") or "{}")
        snap["now"]
    except Exception:
        return dict(empty, ok="false", error="snapshot_json is not valid JSON or has no now")
    issues, line = evaluate(snap)
    cols = json.loads(input.get("cols_json") or "{}")
    rows = json.loads(input.get("records_json") or "[]")

    def val(rec, k):
        return rec.get(cols.get(k, k)) if isinstance(rec, dict) and cols.get(k, k) in rec else (rec or {}).get(k)

    open_keys = {}
    for rec in rows:
        if str(val(rec, "status") or "") == "open":
            open_keys[str(val(rec, "issue_key") or "")] = rec.get(cols.get("__record_id", "")) or rec.get("Record ID") or ""
    now_keys = {i["issue_key"] for i in issues}
    as_of = snap["now"][:10]
    new = [dict(i, first_seen=as_of) for i in issues if i["issue_key"] not in open_keys]
    resolved = [{"record_id": rid, "issue_key": k} for k, rid in open_keys.items() if k not in now_keys and rid]
    body = ""
    if issues:
        body = ("Something in the Workato lab needs a look:\n\n" +
                "\n".join(f"- {'NEW: ' if i['issue_key'] not in open_keys else ''}{i['issue']} (since {i['since']}). {i['evidence']}\n  Fix: {i['fix']}"
                          for i in issues) +
                f"\n\n{len(new)} new since the last check, {len(resolved)} cleared.\n\n{line}")
    chars_in = len(input.get("snapshot_json") or "") + len(input.get("records_json") or "")
    steps = [{"n": 1, "name": "Read open issues", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
             {"n": 2, "name": "Health rules (recipes, jobs, connections, tests, connectors, API keys, alerts, daily checks)", "role": "WORKFLOW",
              "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": chars_in, "chars_out": len(body) + len(line)},
             {"n": 3, "name": "Add new issues, resolve cleared ones, store the daily line", "role": "ACTION", "ai_prompt_tokens": 0,
              "ai_completion_tokens": 0}]
    if new:
        steps.append({"n": 4, "name": "Email Alf", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0})
    return {"ok": "true", "error": "", "new_issues": new, "resolved": resolved, "issues_count": len(issues),
            "issues_json": json.dumps(issues), "has_new": "true" if new else "false",
            "subject": f"Workato lab health: {len(issues)} problem(s) ({len(new)} new)", "email_body": body,
            "health_line": line, "as_of": as_of, "steps_json": json.dumps(steps)}
