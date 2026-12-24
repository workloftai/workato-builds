import json
import re
import datetime

# Default rule settings; the asset_rules table overrides severity, enabled and params per rule (H05).
DEFAULTS = {
    "AUT-01": ("high", {}), "AUT-03": ("high", {"min_rate": 0.2, "high_rate": 0.5}), "AUT-05": ("med", {}), "AUT-06": ("high", {}),
    "AUT-09": ("med", {}), "AUT-10": ("low", {"max_mb": 50}), "AUT-12": ("high", {}), "AUT-15": ("med", {}),
    "AUT-16": ("low", {"idle_days": 30}), "AUT-19": ("high", {}),
    "MCP-01": ("low", {}), "MCP-03": ("high", {}), "MCP-04": ("high", {}), "MCP-05": ("high", {}), "MCP-09": ("high", {"min_python_sdk": "1.30.0"}),
    "RCP-01": ("high", {}), "RCP-02": ("high", {}), "RCP-03": ("med", {}), "RCP-04": ("med", {"max_steps": 50}), "RCP-06": ("med", {}),
    "RCP-07": ("med", {}), "RCP-08": ("high", {}), "RCP-12": ("med", {"min_fails": 5, "min_rate": 0.2}), "RCP-13": ("high", {}),
}


def ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def evaluate(rows, facts, rule, now):
    """Yield (asset_id, name, evidence, fix) for every asset that breaks the enabled rules. Pure: no I/O."""
    out = []

    def add(rid, a, ev, fix):
        if rid in rule:
            out.append((rid, a["asset_id"], a.get("name") or "", ev, fix))

    def p(rid, k):
        return rule[rid][1].get(k, DEFAULTS[rid][1].get(k)) if rid in rule else DEFAULTS[rid][1].get(k)

    for a in rows:
        d = a["d"]
        t, st = a.get("type"), a.get("status")
        if t == "automation" and st == "enabled":
            runs, fails = int(float(a.get("runs_7d") or 0)), int(float(a.get("fails_7d") or 0))
            if not d.get("wrapped"):
                add("AUT-01", a, "not run through cron-run: no run ledger, no spend attribution", "prefix with cron-run <name> --")
            if fails and fails / max(runs, 1) >= p("AUT-03", "min_rate"):
                add("AUT-03", a, f"{fails} of {runs} runs failed in 7 days", "read the log and fix; make sure it calls bob-alert fail on a non-zero exit")
            if d.get("frequent") and not (d.get("has_lock") or d.get("lock_in_script")):
                add("AUT-05", a, f"runs often ({d.get('schedule')}) with no flock", "wrap in flock -n so a slow run can't overlap the next")
            if d.get("calls_claude") and not (d.get("has_timeout") or d.get("timeout_in_script")):
                add("AUT-06", a, "runs claude -p with no timeout", "run it under timeout <secs>")
            if d.get("swallows_output"):
                add("AUT-09", a, "output sent to /dev/null and the script never calls bob-alert", "log to a file or alert on failure")
            if (d.get("log_mb") or 0) > p("AUT-10", "max_mb"):
                add("AUT-10", a, f"log is {d['log_mb']} MB", "add a logrotate rule with maxsize")
            if d.get("inline_secrets"):
                add("AUT-12", a, "crontab line loads a .env or sets a secret inline", "load secrets inside the script, not on the cron line")
            if d.get("fixed_date"):
                add("AUT-15", a, f"fixed-date schedule {d.get('schedule')}: fires again next year", "remove it if it was a one-off")
            if d.get("calls_claude") and not d.get("budget_capped"):
                add("AUT-19", a, "claude -p without --max-budget-usd", "add --max-budget-usd and --max-turns")
            la = a.get("last_activity")
            try:
                age = (now - datetime.datetime.fromisoformat(la.replace("Z", "+00:00"))).days if la else None
            except Exception:
                age = None
            if age is None:
                add("AUT-16", a, "never seen running (no ledger row, no log)", "give it a log or a cron-run wrapper, or remove it")
            elif age > p("AUT-16", "idle_days"):
                add("AUT-16", a, f"no activity for {age} days", "check it still does something, or remove it")
        elif t == "mcp_server":
            on = st == "enabled"
            if on and d.get("https") is False and not re.search(r"//(localhost|127\.0\.0\.1)", d.get("endpoint") or ""):
                add("MCP-05", a, f"remote server over plain http: {d.get('endpoint')}", "use https")
            if d.get("secret_in_url"):
                add("MCP-04", a, "a key or token in the server URL", "move it to a header")
            if d.get("sdk_version") and ver(d["sdk_version"]) < ver(p("MCP-09", "min_python_sdk")):
                add("MCP-09", a, f"Python mcp SDK {d['sdk_version']} is below the patched {p('MCP-09', 'min_python_sdk')}", "upgrade the mcp package")
            if on and not d.get("ours") and not d.get("calls_30d"):
                add("MCP-01", a, "third-party server switched on but not called in 30 days", "switch it off")
            if not on and d.get("ours") and not d.get("calls_30d"):
                add("MCP-01", a, "our server is switched off and unused for 30 days", "retire it or say why it stays")
        elif t == "host":
            for f in d.get("mcp_json_files") or []:
                add("MCP-03", dict(a, name=f), "project .mcp.json: claude -p loads it without asking", "remove it or check every server in it")
        elif t == "recipe" and st != "gone":
            run = st == "running"
            if not run and d.get("stop_cause"):
                add("RCP-13", a, f"stopped by the platform: {d['stop_cause']}", "find the cause, fix, restart")
            ok, bad = int(d.get("lifetime_ok") or 0), int(d.get("lifetime_fail") or 0)
            if run and bad >= p("RCP-12", "min_fails") and bad / max(ok + bad, 1) >= p("RCP-12", "min_rate"):
                add("RCP-12", a, f"{bad} of {ok + bad} lifetime jobs failed", "read the failed jobs; fix or retire")
            f = facts.get(a["asset_id"])
            if not f:
                continue
            if run and f.get("unprotected"):
                add("RCP-01", a, f"{len(f['unprotected'])} external app(s) outside Handle errors ({', '.join(f['unprotected'])})", "wrap them in Monitor / On error")
            if f.get("empty_catch"):
                add("RCP-02", a, f"{f['empty_catch']} empty On error block(s)", "log, alert or stop with error inside it")
            if f.get("bad_retry"):
                add("RCP-03", a, "; ".join(f["bad_retry"][:3]), "at most 3 retries, 1 to 10 s apart")
            if (f.get("steps") or 0) > p("RCP-04", "max_steps"):
                add("RCP-04", a, f"{f['steps']} steps", "split into functions")
            if f.get("first_if_stop"):
                add("RCP-06", a, "opens with IF then Stop job", "use a trigger condition instead")
            if f.get("ai_in_loop"):
                add("RCP-07", a, f"{f['ai_in_loop']} AI step(s) inside a loop", "batch the items into one AI call")
            if f.get("secret_hits"):
                add("RCP-08", a, f"{f['secret_hits']} token-like string(s) in the recipe code", "move them into a connection")
    return out


def rows_from(raw, cols):
    cmap = json.loads(cols or "{}")
    rid = cmap.get("__record_id")
    rev = {v: k for k, v in cmap.items() if k != "__record_id"}
    out = []
    for rec in json.loads(raw or "[]") or []:
        row = {rev.get(k, k): v for k, v in (rec or {}).items()}
        row["record_id"] = (rec or {}).get(rid) or ""
        out.append(row)
    return out


def main(input):
    """DETERMINISTIC: run every enabled rule over the register (+ recipe code facts), reconcile with open findings
    (new / still open / fixed; 'accepted' rows are left alone), and build the digest. Nothing here guesses."""
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    run_id = input.get("run_id") or stamp
    rule = {}
    for r in rows_from(input.get("rules_json"), input.get("rules_cols")):
        rid = r.get("rule_id")
        if rid in DEFAULTS and str(r.get("enabled", "true")).lower() != "false":
            try:
                params = json.loads(r.get("params_json") or "{}")
            except Exception:
                params = {}
            rule[rid] = (r.get("severity") or DEFAULTS[rid][0], params)
    if not rule:   # table empty or unreadable: run the defaults rather than nothing
        rule = {k: (v[0], {}) for k, v in DEFAULTS.items()}
    rows = []
    for a in rows_from(input.get("register_json"), input.get("register_cols")):
        try:
            a["d"] = json.loads(a.get("details_json") or "{}")
        except Exception:
            a["d"] = {}
        rows.append(a)
    facts, warn = {}, []
    for k in ("facts1", "facts2", "facts3", "facts4"):
        try:
            facts.update(json.loads(input.get(k) or "{}"))
        except Exception:
            warn.append(f"{k} unreadable")
    if str(input.get("last_page_full")) == "true":
        warn.append("recipe page 4 was full: some recipes were not code-checked")
    if input.get("register_token") or input.get("findings_token"):
        return {"ok": "false", "error": "register or findings past 1000 rows: add paging before reviewing (G63)", "to_add": [], "to_update": []}
    hits = evaluate(rows, facts, rule, now)

    old = {f["finding_key"]: f for f in rows_from(input.get("findings_json"), input.get("findings_cols")) if f.get("finding_key")}
    seen, to_add, to_update, new_high = set(), [], [], []
    for rid, aid, name, ev, fix in hits:
        key = f"{rid}|{aid}|{name}" if rid == "MCP-03" else f"{rid}|{aid}"
        if key in seen:
            continue
        seen.add(key)
        sev = rule[rid][0]
        o = old.get(key)
        if not o:
            to_add.append({"finding_key": key, "rule_id": rid, "severity": sev, "asset_id": aid, "name": name[:200], "evidence": ev[:500],
                           "fix": fix, "status": "open", "first_seen": stamp, "last_seen": stamp, "fixed_at": "", "run_id": run_id})
            if sev == "high":
                new_high.append(f"{rid} {name}: {ev}")
        elif o.get("status") != "accepted" and (o.get("status") != "open" or o.get("evidence") != ev[:500] or o.get("severity") != sev):
            to_update.append({"record_id": o["record_id"], "severity": sev, "evidence": ev[:500], "fix": fix, "status": "open",
                              "last_seen": stamp, "fixed_at": "", "run_id": run_id})
    fixed = []
    for key, o in old.items():
        if key not in seen and o.get("status") == "open":
            to_update.append({"record_id": o["record_id"], "severity": o.get("severity") or "", "evidence": o.get("evidence") or "",
                              "fix": o.get("fix") or "", "status": "fixed", "last_seen": o.get("last_seen") or "", "fixed_at": stamp, "run_id": run_id})
            fixed.append(f"{o.get('rule_id')} {o.get('name')}")
    totals = {}
    for rid, *_ in hits:
        totals[rid] = totals.get(rid, 0) + 1
    by_sev = {"high": 0, "med": 0, "low": 0}
    for key in seen:
        by_sev[rule[key.split("|")[0]][0]] = by_sev.get(rule[key.split("|")[0]][0], 0) + 1
    digest = [f"Asset review {stamp[:10]}: {len(rows)} assets, {len(facts)} recipes code-checked, {len(seen)} open findings "
              f"({by_sev['high']} high, {by_sev['med']} med, {by_sev['low']} low). {len(to_add)} new, {len(fixed)} fixed since last review."]
    if new_high:
        digest.append("New high: " + "; ".join(new_high[:8]) + (" ..." if len(new_high) > 8 else ""))
    if fixed:
        digest.append("Fixed: " + "; ".join(fixed[:8]) + (" ..." if len(fixed) > 8 else ""))
    if warn:
        digest.append("Note: " + "; ".join(warn))
    return {"ok": "true", "error": "", "warning": "; ".join(warn), "digest": "\n".join(digest),
            "n_assets": str(len(rows)), "n_coded": str(len(facts)), "n_open": str(len(seen)), "n_new": str(len(to_add)),
            "n_fixed": str(len(fixed)), "totals_json": json.dumps(dict(sorted(totals.items()))),
            "new_high_json": json.dumps(new_high), "to_add": to_add, "to_update": to_update,
            "steps_json": json.dumps([{"kind": "WORKFLOW", "name": "evaluate rules", "detail": digest[0]}])}
