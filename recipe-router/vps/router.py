"""Recipe router (28 Dec 2026). Routes for the Workato recipes in Alf Builds; the board key and the alert tool stay on the VPS.
  POST /router/board {week, line, alert: fail|ok, test} -> {status, todo_id, short, created, alert, error}
       At most one Loop board item per ISO week. The marker [recipe-router <week>] leads the body (db.update_todo never rewrites
       it): the first successful call of the week creates the line and closes older weeks' open ones; later calls find it in any
       status and change nothing. Then bob-alert fail|ok recipe-router (follow-through under 80%), and ok recipe-router-run.
  POST /router/error {error, recipe_id, job_id, test} -> {status, alert, error}
       A router recipe's catch block (WR2): bob-alert fail recipe-router-run with the error, the recipe URL and the job URL.
       test=yes|fail only records the call in ~/workato/recipe-router/forced_fail.log (never pages Alfred).
test=yes on /router/board writes nothing."""
import json
import os
import re
import subprocess
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.expanduser("~/gary"))
import db  # noqa: E402

SOURCE = "bob-jobs"   # gary_todos.source has a check constraint (G163)
KEY, RUN_KEY = "recipe-router", "recipe-router-run"
BOB_ALERT = os.path.expanduser("~/.local/bin/bob-alert")
APP = "https://app.workato.com"
FORCED_LOG = os.path.expanduser("~/workato/recipe-router/forced_fail.log")


def _test(req):
    return str(req.get("test") or "").strip().lower() in ("yes", "true", "1", "fail")


def _alert(args):
    try:
        return subprocess.run([BOB_ALERT] + args, capture_output=True, text=True, timeout=60).returncode
    except Exception:
        return -1


def board(req):
    week, line = str(req.get("week") or "").strip(), str(req.get("line") or "").strip()[:300]
    if not re.fullmatch(r"\d{4}-W\d{2}", week) or not line:
        return {"status": "failed", "todo_id": "", "short": "", "created": False, "alert": "", "error": "need week (YYYY-Www) and line"}
    if _test(req):
        return {"status": "ok", "todo_id": "test", "short": "test", "created": False, "alert": "skipped (test)", "error": ""}
    marker = f"[recipe-router {week}]"
    q = lambda col: json.loads(db._req("/gary_todos?select=id,status,body,last_update&" + col + "=like."
                                       + urllib.parse.quote(marker + "*") + "&limit=5") or b"[]")
    found = q("body") or q("last_update")
    if found:
        row, created = found[0], False
    else:
        for s in ("open", "in_progress", "blocked"):
            for t in db.list_todos(status=s, limit=200):
                if (t.get("body") or "").startswith("[recipe-router ") or (t.get("last_update") or "").startswith("[recipe-router "):
                    db.set_status(t["id"], "done")
        due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        row = db.add_todo(f"Recipe router {week}: {line}"[:200], body=f"{marker} {line}", tag="loop", source=SOURCE, owner="bob",
                          stage="research", default_action="kill", due_at=due, last_update=marker)
        created = True
    bad = str(req.get("alert") or "").lower() == "fail"
    rc = _alert(["fail", KEY, f"Recipe router {week}: follow-through under 80%. {line}"] if bad else ["ok", KEY])
    _alert(["ok", RUN_KEY])
    return {"status": "ok", "todo_id": row["id"], "short": row["id"][:8], "created": created,
            "alert": ("fail" if bad else "ok") + ("" if rc == 0 else f" (bob-alert rc {rc})"), "error": ""}


def error(req):
    if _test(req):
        with open(FORCED_LOG, "a") as fh:
            fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "route": "/router/error", "req": req}) + "\n")
        return {"status": "ok", "alert": "recorded (test)", "error": ""}
    err = re.sub(r"\s+", " ", str(req.get("error") or "unknown error")).strip()[:400]
    rid, jid = str(req.get("recipe_id") or "").strip(), str(req.get("job_id") or "").strip()
    if not re.fullmatch(r"\d{4,12}", rid):
        return {"status": "failed", "alert": "", "error": "need recipe_id (digits)"}
    recipe_url = f"{APP}/recipes/{rid}"
    job_url = f"{recipe_url}/job/{jid}" if re.fullmatch(r"[A-Za-z0-9-]{6,60}", jid) else recipe_url + "#jobs"
    rc = _alert(["fail", RUN_KEY, f"Recipe router job failed: {err} | recipe {recipe_url} | job {job_url}"])
    return {"status": "ok" if rc == 0 else "failed", "alert": "fail", "error": "" if rc == 0 else f"bob-alert rc {rc}"}
