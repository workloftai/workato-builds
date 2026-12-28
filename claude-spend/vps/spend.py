"""Claude spend daily (28 Dec 2026). Routes for the Workato recipes in Alf Builds. The meter log, the prices, the Google Doc
credentials and the alert tool stay on the VPS, never in Workato. No Anthropic Admin API: Alfred's account is personal (no admin
keys), so the numbers come from our own meter (~/anthropic-spend: meter.py logs every call by caller, report.py prices it from
Ruby's models.yaml).
  POST /spend/day {date?, test}   -> {status, date, day: {...}, month: {...}, line, error}
       date defaults to yesterday (UTC, the meter's clock). test=yes returns fixed fictional numbers for 1999-01-01.
  POST /spend/doc {date, text, test} -> {status, written, error}
       Appends one paragraph to the spend Google Doc, at most once per date (sent dates in ~/anthropic-spend/doc_sent.json),
       so a re-run never posts twice. test=yes writes nothing.
  POST /spend/alert {status: fail|ok, text, test} -> {status, alert, error}
       bob-alert fail|ok claude-spend (Bob-owned board item + Alfred escalation). A call here also means the run got to its end,
       so it clears the job-failure alert (bob-alert ok claude-spend-run). test=yes does nothing.
  POST /spend/error {error, recipe_id, job_id} -> {status, alert, error}
       The Run recipe's catch block (WR2): bob-alert fail claude-spend-run with the error, the recipe URL and the job URL."""
import datetime
import json
import os
import re
import subprocess
import sys

SPEND = os.path.expanduser("~/anthropic-spend")
sys.path.insert(0, SPEND)
BOB_ALERT = os.path.expanduser("~/.local/bin/bob-alert")
SENT = os.path.join(SPEND, "doc_sent.json")
KEY, RUN_KEY = "claude-spend", "claude-spend-run"
APP = "https://app.workato.com"
TEST_DATE = "1999-01-01"
FICTION_DAY = {"period": TEST_DATE, "usd": 3.21, "calls": 120, "tokens": 450000, "cache_read_share": 0.4,
               "by_caller": {"demo-agent": {"usd": 2.5, "calls": 80}, "demo-batch": {"usd": 0.71, "calls": 40}},
               "by_model": {"claude-demo-model": 3.21}, "unpriced_models": []}
FICTION_MONTH = dict(FICTION_DAY, period=TEST_DATE[:7], usd=12.34, calls=900, tokens=3200000)


def _test(req):
    return str(req.get("test") or "").strip().lower() in ("yes", "true", "1")


def _bob_alert(args):
    r = subprocess.run([BOB_ALERT] + args, capture_output=True, text=True, timeout=60)
    return r.returncode


def day(req):
    if _test(req):
        return {"status": "ok", "date": TEST_DATE, "day": FICTION_DAY, "month": FICTION_MONTH, "error": "",
                "line": f"{TEST_DATE}: $3.21 metered over 120 calls (0.45M tokens, 40% from cache). Top: demo-agent $2.50, demo-batch $0.71."}
    import report   # ~/anthropic-spend/report.py
    d = str(req.get("date") or "").strip()
    if not d:
        d = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)).isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        return {"status": "failed", "date": d, "day": {}, "month": {}, "line": "", "error": "date must be YYYY-MM-DD"}
    return {"status": "ok", "date": d, "day": report.summary(d), "month": report.summary(d[:7]), "line": report.line(d), "error": ""}


def doc(req):
    d, text = str(req.get("date") or "").strip(), str(req.get("text") or "").strip()[:1500]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) or not text:
        return {"status": "failed", "written": False, "error": "need date (YYYY-MM-DD) and text"}
    if _test(req) or d == TEST_DATE:
        return {"status": "ok", "written": False, "error": ""}
    try:
        sent = json.load(open(SENT))
    except (OSError, ValueError):
        sent = []
    if d in sent:
        return {"status": "ok", "written": False, "error": ""}   # already in the doc: a re-run never posts twice
    import doc_append   # ~/anthropic-spend/doc_append.py (Google Docs API, Bob's workspace token)
    doc_append.append(text)
    json.dump(sorted(set(sent) | {d}), open(SENT, "w"))
    return {"status": "ok", "written": True, "error": ""}


def alert(req):
    st, text = str(req.get("status") or "").strip().lower(), re.sub(r"\s+", " ", str(req.get("text") or "")).strip()[:400]
    if st not in ("fail", "ok"):
        return {"status": "failed", "alert": "", "error": "status must be fail or ok"}
    if _test(req):
        return {"status": "ok", "alert": "skipped (test)", "error": ""}
    rc = _bob_alert(["fail", KEY, text or "Claude spend threshold crossed"] if st == "fail" else ["ok", KEY])
    _bob_alert(["ok", RUN_KEY])   # the run reached its end
    return {"status": "ok" if rc == 0 else "failed", "alert": st, "error": "" if rc == 0 else f"bob-alert rc {rc}"}


def error(req):
    err = re.sub(r"\s+", " ", str(req.get("error") or "unknown error")).strip()[:400]
    rid, jid = str(req.get("recipe_id") or "").strip(), str(req.get("job_id") or "").strip()
    if not re.fullmatch(r"\d{4,12}", rid):
        return {"status": "failed", "alert": "", "error": "need recipe_id (digits)"}
    recipe_url = f"{APP}/recipes/{rid}"
    job_url = f"{recipe_url}/job/{jid}" if re.fullmatch(r"[A-Za-z0-9-]{6,60}", jid) else recipe_url + "#jobs"
    rc = _bob_alert(["fail", RUN_KEY, f"Claude spend job failed: {err} | recipe {recipe_url} | job {job_url}"])
    return {"status": "ok" if rc == 0 else "failed", "alert": "fail", "error": "" if rc == 0 else f"bob-alert rc {rc}"}
