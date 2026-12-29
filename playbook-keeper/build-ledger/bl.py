#!/usr/bin/env python3
"""Bob's client for the Build Ledger.
  bl.py log <build> <recipe_name> <steps_json|file> [duration_ms]   -> POST /log (202, logged async)
  bl.py summary [--days N]                                         -> per-build totals as JSON (reads data table build_ledger)
  bl.py review <build> <round> <tokens> <blocking_findings> [note] -> log one independent-check round (role REVIEW, own column
                                                                     review_tokens) and apply the stop rule: prints CONTINUE, DONE
                                                                     or STOP (exit 3) when blocking findings did not fall since the
                                                                     previous round of the same build (from VGV, 28 Dec 2026)
est_tokens_avoided is an ESTIMATE: characters in + out of each WORKFLOW step / 4 (what an LLM would have read and written)."""
import datetime, json, os, subprocess, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
API = "https://apim.workato.com/<your-api-handle>/build-ledger-v1"
TABLE = json.load(open(os.path.join(HERE, "table_created.json")))["data"]
COLS = {c["field_id"]: c["name"] for c in TABLE["schema"]}
INTS = ["duration_ms", "steps_total", "steps_workflow", "steps_ai", "steps_action", "ai_prompt_tokens", "ai_completion_tokens", "est_tokens_avoided",
        "review_tokens"]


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


def is_review(r):
    return str(r.get("recipe_name") or "").startswith("Independent check round")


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
        if is_review(r):   # independent-check rounds: tokens counted, never a run or steps (28 Dec check LOW)
            b["review_tokens"] += int(float(r.get("review_tokens") or 0))
            continue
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


def review(build, rnd, tokens, blocking, note=""):
    """One independent-check round. Stop rule (VGV: review rounds flatlined at 16-20 findings and used ~10M of 17.2M tokens):
    if this round's blocking findings are not below the previous round's for the same build (last 14 days), STOP and escalate
    (bob-alert or ask Alfred) instead of running another round. 0 blocking = DONE."""
    rnd, tokens, blocking = int(rnd), int(tokens), int(blocking)
    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=14)
    prev = None
    for r in rows():
        if r.get("build") != build:
            continue
        try:
            st = json.loads(r.get("steps_json") or "[]")
            t = datetime.datetime.fromisoformat(str(r.get("run_at") or "").replace("Z", "+00:00"))
            t = t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
        except Exception:
            continue
        for x in st if isinstance(st, list) else []:
            # M7: compare with the LATEST round rnd-1 of this build (a new cycle restarts at round 1, so older cycles' rounds
            # never leak in)
            if (isinstance(x, dict) and str(x.get("role", "")).upper() == "REVIEW" and t >= since
                    and int(x.get("round") or 0) == rnd - 1 and (prev is None or t > prev[2])):
                prev = (rnd - 1, int(x.get("blocking") or 0), t)
    steps = [{"n": 1, "name": f"Independent check round {rnd}" + (f": {note}" if note else ""), "role": "REVIEW",
              "round": rnd, "tokens": tokens, "blocking": blocking}]
    logged = log(build, f"Independent check round {rnd}", json.dumps(steps))
    if blocking == 0:
        verdict = "DONE: no blocking findings"
    elif prev is not None and blocking >= prev[1]:
        verdict = (f"STOP: blocking findings did not fall (round {prev[0]}: {prev[1]}, round {rnd}: {blocking}). "
                   f"Escalate: bob-alert fail check-loop-{build}, or ask Alfred, instead of another round.")
    else:
        verdict = (f"CONTINUE: findings are falling ({prev[1]} -> {blocking})" if prev
                   else "CONTINUE: first round" if rnd == 1 else f"CONTINUE: no previous round found (round {rnd - 1})")
    return verdict, logged


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["log"] and len(a) >= 4:
        print(log(a[1], a[2], a[3], a[4] if len(a) > 4 else "0"))
    elif a[:1] == ["summary"]:
        d = int(a[a.index("--days") + 1]) if "--days" in a else 7
        print(json.dumps(summary(d), indent=1))
    elif a[:1] == ["review"] and len(a) >= 5:
        v, logged = review(a[1], a[2], a[3], a[4], a[5] if len(a) > 5 else "")
        print(v, "|", logged)
        sys.exit(3 if v.startswith("STOP") else 0)
    elif a[:1] == ["rows"]:
        print(json.dumps(rows()[-5:], indent=1)[:3000])
    else:
        raise SystemExit(__doc__)
