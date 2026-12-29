#!/usr/bin/env python3
"""Bob's client for Health | Run everything (Workato). Daily at 07:45 UTC via daily.sh (cron, bob-bg, bob-alert key health-check),
and on demand (/health).
  hc.py snapshot            -> print the snapshot JSON the recipe checks
  hc.py run [--check] [--no-alert] -> build the snapshot, POST /health-check-v1/run, print the issues and the daily line
                               (--check: exit 1 if the job failed; then bob-alert fail|ok connectors unless --no-alert)
  hc.py local               -> run the same checks locally (py/checks.py) without calling Workato or alerting
  hc.py tests [--build B]   -> run the saved qa.json tests only, print pass/fail
  hc.py issues              -> list rows in data table health_issues
The snapshot is built here because only this box has the Developer API token, the build API keys, the qa.json files and Bob's alerts.

Live recipes = expected.json (recipe ids that must be running). A recipe in Alf Builds that is running and not yet listed is added
automatically; a recipe is only removed by hand (so a stopped one is never silently dropped)."""
import datetime, glob, json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "py"))
import checks, wkapi

API = "https://apim.workato.com/<your-api-handle>/health-check-v1"
_CFG = json.load(open(os.path.join(HERE, "config.json")))
# the build folders/projects (local config, not published). 16 Dec: builds are moving from Alf Builds into one project per area
FOLDERS = _CFG.get("folder_ids") or [_CFG["folder_id"]]
EXPECTED = os.path.join(HERE, "expected.json")
WORKATO = os.path.expanduser("~/workato")
ALERTS = os.path.expanduser("~/.bob-alerts")
SELF = "Health | Run everything"   # also matched with the [CODE] TYPE | prefix (16 Dec)
# Daily checks: both their silence (G40) and what they FOUND count. name -> how to read the last run and its result
# Connector check folded in 14 Dec 2026: its probes are now the snapshot's "connectors" (connectors.py), judged by the recipe.
DAILY = {"Site Sync | Drift check": "site-sync", "Ships Health | Check": "ships-health",
         "Agent sign-in check": "agent-auth"}
# Services the recipes call out to (G16): a dead one fails every job that needs it, so check it directly
SERVICES = json.load(open(os.path.join(HERE, "config.json"))).get("services", {})   # name -> health URL (local config)
ISSUE_TABLES = {"site-sync": os.path.join(WORKATO, "site-sync", "table_created.json"),
                "ships-health": os.path.join(WORKATO, "ships-health", "table_created.json")}


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def recipes():
    out = []
    for folder in FOLDERS:
        page = 1
        while True:
            s, r = wkapi.call("GET", f"/api/recipes?folder_id={folder}&per_page=100&page={page}")
            if s != 200:
                raise SystemExit(f"recipes list failed: {s} {str(r)[:200]}")
            items = r.get("items", [])
            out += [x for x in items if x.get("folder_id") == folder]
            if len(items) < 100:
                break
            page += 1
    return out


def last_job(rid, since):
    s, r = wkapi.call("GET", f"/api/recipes/{rid}/jobs?per_page=1")
    lj = (r.get("items") or [{}])[0] if s == 200 else {}
    s, f = wkapi.call("GET", f"/api/recipes/{rid}/jobs?status=failed&per_page=20")
    failed = [j for j in (f.get("items") or [])] if s == 200 else []
    n24 = sum(1 for j in failed if j.get("started_at") and datetime.datetime.fromisoformat(j["started_at"]) > since)
    status = "failed" if lj.get("error") or lj.get("status") == "failed" or (failed and lj.get("id") == failed[0].get("id")) else (lj.get("status") or "")
    return {"status": status or ("succeeded" if lj else ""), "started_at": lj.get("started_at"), "error": lj.get("error") or ""}, n24


def account_ids(rcp):
    try:
        cfg = rcp.get("config") if isinstance(rcp.get("config"), list) else json.loads(rcp.get("config") or "[]")
    except Exception:
        cfg = []
    return {c.get("account_id") for c in cfg if isinstance(c.get("account_id"), int)}


def run_tests(only=None):
    res = []
    for q in sorted(glob.glob(os.path.join(WORKATO, "*", "qa.json"))):
        build = os.path.basename(os.path.dirname(q))
        if only and build != only:
            continue
        spec = json.load(open(q))
        if "api" not in spec or "cases" not in spec:
            continue  # other qa formats (e.g. token-optimiser) are not daily API tests
        key = open(os.path.join(os.path.dirname(q), spec["api"]["key_file"])).read().strip()
        changed = False
        for c in spec["cases"]:
            if c.get("runner") != "script" or c.get("kind") != "api" or not c.get("daily"):
                continue
            req, exp = c["request"], c["expect"]
            r = subprocess.run(["curl", "-s", "-m", "35", "-w", "\n%{http_code}", "-X", req.get("method", "POST"), spec["api"]["base"] + req["path"],
                                "-H", "Content-Type: application/json", "-H", "API-TOKEN: " + key, "-d", json.dumps(req.get("body", {}))],
                               capture_output=True, text=True)
            body, _, code = r.stdout.rpartition("\n")
            ok, why = True, []
            if str(exp.get("status", 200)) != code:
                ok = False; why.append(f"HTTP {code or 'no answer'} (expected {exp.get('status', 200)})")
            try:
                js = json.loads(body or "{}")
            except Exception:
                js = {}; ok = False; why.append("response is not JSON: " + body[:120])
            for k, v in (exp.get("json") or {}).items():
                got = js
                for part in k.split("."):
                    got = got.get(part) if isinstance(got, dict) else None
                if got != v:
                    ok = False; why.append(f"{k}={got!r} (expected {v!r})")
            last = {"at": now().isoformat(timespec="seconds"), "result": "pass" if ok else "fail", "by": "health-check", "actual": "; ".join(why) or "as expected"}
            c["last"] = last; c["history"] = ([last] + (c.get("history") or []))[:10]; changed = True
            res.append({"build": build, "case": c["id"], "ok": ok, "detail": last["actual"]})
        if changed:
            json.dump(spec, open(q, "w"), indent=1)
    return res


def alerts():
    out = []
    for f in sorted(glob.glob(os.path.join(ALERTS, "*.json"))):
        key = os.path.basename(f)[:-5]
        if key in ("health-check", "connectors", "keys"):   # connectors: judged item by item from the snapshot, not as one alert
            continue
        st = json.load(open(f))
        out.append({"key": key, "since": st.get("first_fail", ""), "message": (st.get("msg") or st.get("message") or st.get("last_msg") or "")[:300]})
    return out


def snapshot():
    t = now()
    rs = recipes()
    exp = json.load(open(EXPECTED)) if os.path.exists(EXPECTED) else {"recipes": {}}
    added = [r for r in rs if r.get("running") and str(r["id"]) not in exp["recipes"] and not r["name"].endswith(SELF)]
    for r in added:
        exp["recipes"][str(r["id"])] = {"name": r["name"], "added": t.date().isoformat()}
    if added or not os.path.exists(EXPECTED):
        json.dump(exp, open(EXPECTED, "w"), indent=1)
    since = t - datetime.timedelta(hours=24)
    by_id = {str(r["id"]): r for r in rs}
    snap_recipes = []
    for rid in exp["recipes"]:
        r = by_id.get(rid)
        if not r:
            snap_recipes.append({"id": rid, "name": exp["recipes"][rid]["name"] + " (deleted?)", "running": False, "stop_cause": "not found in the build projects"})
            continue
        lj, n24 = last_job(rid, since)
        snap_recipes.append({"id": rid, "name": r["name"], "running": bool(r.get("running")), "stop_cause": r.get("stop_cause"),
                             "stopped_at": r.get("stopped_at"), "last_job": lj, "failed_24h": n24})
    used = {}
    for rid in exp["recipes"]:
        for a in account_ids(by_id.get(rid) or {}):
            used.setdefault(a, []).append(by_id[rid]["name"])
    s, cs = wkapi.call("GET", "/api/connections")
    cs = cs if isinstance(cs, list) else cs.get("items", [])
    conns = [{"id": c["id"], "name": c["name"], "status": c.get("authorization_status"), "error": (c.get("authorization_error") or "")[:200],
              "lost_at": c.get("connection_lost_at"), "used_by": used.get(c["id"], [])} for c in cs]
    daily = [daily_check(name, kind, rs) for name, kind in DAILY.items()]
    return {"now": t.isoformat(timespec="seconds"), "expected": list(exp["recipes"]), "recipes": snap_recipes, "connections": conns,
            "tests": run_tests(), "services": services(), "connectors": connectors(), **keys(), "alerts": alerts(), "daily_checks": daily, "added_to_expected": [r["name"] for r in added]}


def connectors():
    """MCP servers, Gmail/Google tokens, TRMNL panels + Strava feed, Claude usage feed (connectors.py, under envq for TRMNL_API_KEY)."""
    r = subprocess.run([os.path.expanduser("~/.local/bin/envq"), "run", "--", "python3", os.path.join(HERE, "connectors.py"), "--json"],
                       capture_output=True, text=True, timeout=180)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return [{"name": "connector probes", "ok": False, "detail": "no result: " + (r.stderr or r.stdout)[-200:]}]


def keys():
    """Key check (14 Dec, Alf: a key that runs out gets a fallback, not just a report): keys.py probes every model/API key once,
    names the live jobs on a dead one and the first fallback that works today, and scans 24 h of logs. Keys stay on the box."""
    r = subprocess.run(["python3", os.path.join(HERE, "keys.py"), "--json"], capture_output=True, text=True, timeout=400)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"keys": [{"name": "key probes", "ok": False, "status": "error", "detail": "no result: " + (r.stderr or r.stdout)[-200:],
                          "jobs": [], "fallback": ""}], "log_hits": []}


def keys_alert(snap, dry):
    """Bob owns the switch (memory feedback-dead-key-find-fallback): board item via bob-alert key 'keys'."""
    dead = [f"{k['name']} {k['status']} (jobs: {', '.join(k['jobs'][:6]) or 'none live'}; switch to {k['fallback']})"
            for k in snap.get("keys") or [] if not k.get("ok")]
    # 28 Dec 2026: a credit or expired-key error seen in a log is a dead key in use, even when every probe passes
    # (the probe uses another key file). It used to be listed among the day's issues only; the Anthropic "credit
    # balance too low" errors of 23-26 Dec went unnoticed. v1.1: key/credit wording only (no bare "expired"), only
    # hits from the last 24 h (keys.log_hits filters by date), and never for a provider on keys.json's known-dead list.
    try:
        cfg = json.load(open(os.path.join(HERE, "keys.json")))
        dead_pats = [re.compile(p["uses"], re.I) for p in cfg["providers"].values() if p.get("known_dead") and p.get("uses")]
    except (OSError, ValueError, KeyError, re.error):
        dead_pats = []
    word = re.compile(r"credit balance|credits? (are |is )?depleted|insufficient_quota|exceeded your current quota|spend limit|"
                      r"payment required|HTTP 402|invalid[ _]api[ _]key|API key (not valid|expired)|invalid_grant|"
                      r"token has been expired or revoked", re.I)
    dead += [f"log {h['log']}: {h['line'][:140]}" for h in snap.get("log_hits") or []
             if word.search(h.get("line", "")) and not any(dp.search(h.get("line", "")) for dp in dead_pats)]
    if dry:
        print("bob-alert (dry run):", ("fail keys " + "; ".join(dead)) if dead else "ok keys")
        return
    bin_ = os.path.expanduser("~/.local/bin/bob-alert")
    if dead:
        subprocess.run([bin_, "fail", "keys", ("Key(s) dead, Bob switches the jobs: " + "; ".join(dead))[:600]])
    else:
        subprocess.run([bin_, "ok", "keys"], capture_output=True)


def connector_alert(snap, dry):
    """Alf asked for a Telegram ping when a connector drops (6 Dec): bob-alert key connectors (board item + day 1 / day 3+ ping)."""
    down = [f"{c['name']}: {c['detail']}" for c in snap.get("connectors") or [] if not c.get("ok")]
    if dry:
        print("bob-alert (dry run):", ("fail connectors " + "; ".join(down)) if down else "ok connectors")
        return
    bin_ = os.path.expanduser("~/.local/bin/bob-alert")
    if down:
        subprocess.run([bin_, "fail", "connectors", ("Connector(s) dropped: " + "; ".join(down))[:600]])
    else:
        subprocess.run([bin_, "ok", "connectors"], capture_output=True)


def services():
    out = []
    for name, url in SERVICES.items():
        r = subprocess.run(["curl", "-s", "-m", "15", "-w", "\n%{http_code}", url], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        try:
            ok = code == "200" and json.loads(body).get("ok") is True
        except Exception:
            ok = False
        out.append({"name": name, "ok": ok, "detail": f"HTTP {code or 'no answer'} {body[:150]}"})
    return out


def open_rows(table_file):
    """Open issue rows in another check's issues table (records API, G23: zip the user schema with rec[-1])."""
    tid = json.load(open(table_file))["data"]["id"]
    s, r = wkapi.call("POST", f"https://data-tables.workato.com/api/v1/tables/{tid}/query", {"limit": 200})
    if s != 200:
        return None
    names = [c["name"] for c in r["schema"][-1]]
    rows = [dict(zip(names, rec[-1])) for rec in r.get("data") or []]
    return [x for x in rows if x.get("status") == "open"]


def daily_check(name, kind, rs):
    """Last run time + what the check found (a list of problems, empty when it found nothing)."""
    if kind == "agent-auth":
        f = os.path.expanduser("~/ops/agent-auth-watch/state.json")
        if not os.path.exists(f):
            return {"name": name, "last_run": None, "found": [], "source": f}
        st = json.load(open(f))
        mt = datetime.datetime.fromtimestamp(os.path.getmtime(f), datetime.timezone.utc).isoformat(timespec="seconds")
        # Freshness only: on 9 Dec it read "logged out" for all three boxes while Bob and Whitney were answering (they sign in through
        # service env, which `claude auth status` in an ssh shell can't see). Judge its result again once that check is fixed.
        return {"name": name, "last_run": mt, "found": [], "source": f + " (freshness only)"}
    r = next((x for x in rs if x["name"] == name or x["name"].endswith("| " + name)), {})   # also after the [CODE] TYPE | rename
    rows = open_rows(ISSUE_TABLES[kind])
    found = ["could not read its issues table"] if rows is None else [x.get("issue") + (f" (since {x['since']})" if x.get("since") else "") for x in rows]
    # last_run_at on the recipe is NOT the last job for API-called recipes (10 Dec: stuck at 8 Dec while jobs ran daily), so use the newest job
    last = r.get("last_run_at")
    if r.get("id"):
        s, j = wkapi.call("GET", f"/api/recipes/{r['id']}/jobs?per_page=1")
        items = (j.get("items") or []) if s == 200 and isinstance(j, dict) else []
        if items and items[0].get("started_at"):
            last = items[0]["started_at"]
    return {"name": name, "last_run": last, "found": found, "source": f"Workato recipe {r.get('id')} + its open issues"}


def post(path, body):
    key = open(os.path.join(HERE, ".api_key")).read().strip()
    r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + path, "-H", "Content-Type: application/json", "-H", "API-TOKEN: " + key,
                        "-d", json.dumps(body)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"status": "failed", "error": "bad response: " + r.stdout[:300]}


def show(issues, line):
    for i in issues:
        print(f"- {i['issue']} (since {i['since']})  [{i['issue_key']}]  {i['evidence']}")
    print(line)


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    opt = lambda k: a[a.index(k) + 1] if k in a else None
    if cmd == "snapshot":
        print(json.dumps(snapshot(), indent=1))
    elif cmd == "local":   # no Workato call, no alert (dry run)
        snap = snapshot()
        show(*checks.evaluate(snap))
        connector_alert(snap, dry=True); keys_alert(snap, dry=True)
    elif cmd == "tests":
        for t in run_tests(opt("--build")):
            print(("PASS " if t["ok"] else "FAIL ") + f"{t['build']}/{t['case']}: {t['detail']}")
    elif cmd == "run":
        snap = snapshot()
        res = post("/run", {"snapshot_json": json.dumps(snap)})
        print("status", res.get("status"), "issues", res.get("issues_count"), res.get("error") or "")
        if snap["added_to_expected"]:
            print("now watching:", ", ".join(snap["added_to_expected"]))
        show(json.loads(res.get("issues_json") or "[]"), res.get("health_line") or "")
        connector_alert(snap, dry="--no-alert" in a); keys_alert(snap, dry="--no-alert" in a)
        if "--check" in a and res.get("status") != "done":
            sys.exit(1)
    elif cmd == "issues":
        tid = json.load(open(os.path.join(HERE, "table_created.json")))["data"]["id"]
        print(json.dumps(wkapi.call("POST", f"https://data-tables.workato.com/api/v1/tables/{tid}/query", {"limit": 200}), indent=1)[:6000])
    else:
        raise SystemExit(__doc__)
