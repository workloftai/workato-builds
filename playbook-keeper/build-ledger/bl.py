#!/usr/bin/env python3
"""Bob's client for the Build Ledger.
  bl.py log <build> <recipe_name> <steps_json|file> [duration_ms]   -> POST /log (202, logged async)
  bl.py summary [--days N]                                         -> per-build totals as JSON (reads data table build_ledger)
est_tokens_avoided is an ESTIMATE: characters in + out of each WORKFLOW step / 4 (what an LLM would have read and written)."""
import datetime, json, os, subprocess, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
API = "https://apim.workato.com/<your-api-handle>/build-ledger-v1"
TABLE = json.load(open(os.path.join(HERE, "table_created.json")))["data"]
COLS = {c["field_id"]: c["name"] for c in TABLE["schema"]}
INTS = ["duration_ms", "steps_total", "steps_workflow", "steps_ai", "steps_action", "ai_prompt_tokens", "ai_completion_tokens", "est_tokens_avoided"]


def log(build, recipe_name, steps, duration_ms="0"):
    key = open(os.path.join(HERE, ".api_key")).read().strip()
    steps = open(steps).read() if os.path.isfile(steps) else steps
    body = {"build": build, "recipe_name": recipe_name, "duration_ms": str(duration_ms), "steps_json": steps,
            "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    r = subprocess.run(["curl", "-s", "-m", "35", "-X", "POST", API + "/log", "-H", "Content-Type: application/json",
                        "-H", "API-TOKEN: " + key, "-d", json.dumps(body)], capture_output=True, text=True)
    return r.stdout


def rows():
    import wkapi
    base = f"https://data-tables.workato.com/api/v1/tables/{TABLE['id']}"
    out, token = [], None
    while True:
        q = {"limit": 200}
        if token:
            q["continuation_token"] = token
        s, r = wkapi.call("POST", base + "/query", q)
        if s >= 300:
            raise SystemExit(f"query failed {s}: {r}")
        # shape: schema = [[system cols], [user cols]], each record = [[system vals], [user vals]]
        sch = r.get("schema") or [[], []]
        names = [c.get("name") for c in sch[-1]]
        for rec in r.get("data", []):
            row = dict(zip(names, rec[-1]))
            row["$created_at"] = rec[0][1] if len(rec[0]) > 1 else None
            out.append(row)
        token = r.get("continuation_token")
        if not token:
            return out


def summary(days):
    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    agg = {}
    for r in rows():
        ra = str(r.get("run_at") or "")
        try:
            t = datetime.datetime.fromisoformat(ra.replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=datetime.timezone.utc)
            if t < since:
                continue
        except Exception:
            pass
        b = agg.setdefault(r.get("build") or "?", {"runs": 0, **{k: 0 for k in INTS}})
        b["runs"] += 1
        for k in INTS:
            try:
                b[k] += int(float(r.get(k) or 0))
            except Exception:
                pass
    for b in agg.values():
        b["pct_steps_deterministic"] = round(100 * b["steps_workflow"] / b["steps_total"]) if b["steps_total"] else 0
        b["est_tokens_avoided_note"] = "estimate: chars in+out of workflow steps / 4"
    return {"days": days, "builds": agg}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["log"] and len(a) >= 4:
        print(log(a[1], a[2], a[3], a[4] if len(a) > 4 else "0"))
    elif a[:1] == ["summary"]:
        d = int(a[a.index("--days") + 1]) if "--days" in a else 7
        print(json.dumps(summary(d), indent=1))
    elif a[:1] == ["rows"]:
        print(json.dumps(rows()[-5:], indent=1)[:3000])
    else:
        raise SystemExit(__doc__)
