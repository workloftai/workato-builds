"""Claude spend daily (28 Dec 2026). Routes for the Workato recipes in Alf Builds. The meter log, the prices, the Google Doc
credentials and the alert tool stay on the VPS, never in Workato. No Anthropic Admin API: Alfred's account is personal (no admin
keys), so the numbers come from our own meter (~/anthropic-spend: meter.py logs every call by caller, report.py prices it from
Ruby's models.yaml).
  POST /spend/day {date?, test}   -> {status, date, day: {...}, month: {...}, line, error}
       date defaults to yesterday (UTC, the meter's clock). test=yes returns fixed fictional numbers for 1999-01-01.
  POST /spend/doc {date, text, test} -> {status, written, error}
       Appends one paragraph to the spend Google Doc, at most once per date (~/anthropic-spend/doc_sent.json: a pending marker
       is saved before the append and confirmed after it; a pending date left by a crash is checked against the doc before any
       retry), so a re-run never posts twice. test=yes writes nothing.
  POST /spend/alert {status: fail|ok, text, test} -> {status, alert, error}
       bob-alert fail|ok claude-spend (Bob-owned board item + Alfred escalation). A call here also means the run got to its end,
       so it clears the job-failure alert (bob-alert ok claude-spend-run). test=yes does nothing.
  POST /spend/error {error, recipe_id, job_id, test} -> {status, alert, error}
       The Run recipe's catch block (WR2): bob-alert fail claude-spend-run with the error, the recipe URL and the job URL.
       test=yes|fail (forced-fail tests) only records the call in ~/anthropic-spend/forced_fail.log."""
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
FORCED_LOG = os.path.join(SPEND, "forced_fail.log")
FICTION_DAY = {"period": TEST_DATE, "calls_no_model": 0, "usd": 3.21, "calls": 120, "tokens": 450000, "cache_read_share": 0.4,
               "by_caller": {"demo-agent": {"usd": 2.5, "calls": 80}, "demo-batch": {"usd": 0.71, "calls": 40}},
               "by_model": {"claude-demo-model": 3.21}, "unpriced_models": []}
FICTION_MONTH = dict(FICTION_DAY, period=TEST_DATE[:7], usd=12.34, calls=900, tokens=3200000)


def _test(req):
    return str(req.get("test") or "").strip().lower() in ("yes", "true", "1", "fail")   # fail = forced-fail test


def _sent():
    """{date: sent|pending}. A list (the first format) means every date in it was sent."""
    try:
        v = json.load(open(SENT))
    except (OSError, ValueError):
        return {}
    return {d: "sent" for d in v} if isinstance(v, list) else v


def _save(v):
    tmp = SENT + ".tmp"
    json.dump(v, open(tmp, "w"))
    os.replace(tmp, SENT)   # atomic: the marker is either the old or the new file, never half written


def _in_doc(d):
    """Is there already a line for date d in the doc? (only asked after a crash left a pending marker)"""
    import doc_append
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    did = open(os.path.join(SPEND, "doc_id.txt")).read().strip()
    docs = build("docs", "v1", credentials=Credentials.from_authorized_user_file(
        os.path.expanduser("~/.config/bob-gmail/token-workspace.json")), cache_discovery=False)
    body = docs.documents().get(documentId=did).execute()["body"]["content"]
    text = "".join(e.get("textRun", {}).get("content", "") for c in body for e in c.get("paragraph", {}).get("elements", []))
    return any(l.startswith(f"{d}: $") for l in text.splitlines())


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
    dsum, msum = report.summary(d), report.summary(d[:7])
    dsum["calls_no_model"] = sum(1 for r in report.rows(d) if not r.get("model"))   # no model name = cannot be priced
    msum["calls_no_model"] = sum(1 for r in report.rows(d[:7]) if not r.get("model"))
    return {"status": "ok", "date": d, "day": dsum, "month": msum, "line": report.line(d), "error": ""}


def doc(req):
    d, text = str(req.get("date") or "").strip(), str(req.get("text") or "").strip()[:1500]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) or not text:
        return {"status": "failed", "written": False, "error": "need date (YYYY-MM-DD) and text"}
    if _test(req) or d == TEST_DATE:
        return {"status": "ok", "written": False, "error": ""}
    sent = _sent()
    if sent.get(d) == "sent":
        return {"status": "ok", "written": False, "error": ""}   # already in the doc: a re-run never posts twice
    if sent.get(d) == "pending" and _in_doc(d):   # a crash after the append: confirm, don't post again
        sent[d] = "sent"
        _save(sent)
        return {"status": "ok", "written": False, "error": ""}
    sent[d] = "pending"
    _save(sent)   # 1 pending marker first
    import doc_append   # ~/anthropic-spend/doc_append.py (Google Docs API, Bob's workspace token)
    doc_append.append(text)   # 2 append
    sent[d] = "sent"
    _save(sent)   # 3 confirm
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
    if _test(req):   # forced-fail tests: record, never page Alfred
        with open(FORCED_LOG, "a") as fh:
            fh.write(json.dumps({"at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "route": "/spend/error", "req": req}) + "\n")
        return {"status": "ok", "alert": "recorded (test)", "error": ""}
    err = re.sub(r"\s+", " ", str(req.get("error") or "unknown error")).strip()[:400]
    rid, jid = str(req.get("recipe_id") or "").strip(), str(req.get("job_id") or "").strip()
    if not re.fullmatch(r"\d{4,12}", rid):
        return {"status": "failed", "alert": "", "error": "need recipe_id (digits)"}
    recipe_url = f"{APP}/recipes/{rid}"
    job_url = f"{recipe_url}/job/{jid}" if re.fullmatch(r"[A-Za-z0-9-]{6,60}", jid) else recipe_url + "#jobs"
    rc = _bob_alert(["fail", RUN_KEY, f"Claude spend job failed: {err} | recipe {recipe_url} | job {job_url}"])
    return {"status": "ok" if rc == 0 else "failed", "alert": "fail", "error": "" if rc == 0 else f"bob-alert rc {rc}"}
