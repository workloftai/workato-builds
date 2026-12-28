"""Judge calibration (28 Dec 2026, Alf: "Not sure why you would assume this wouldn't be a recipe"). Two routes for the Workato
recipes in Alf Builds. Bob's transcripts and the board key stay on the VPS, never in Workato:
  POST /judge/context {since, history, test, max_new, k}
       -> {status, pairs: [{pair_key, ts, offer, reply, examples: [{offer, reply, label}]}], n_found, error}
       New (Bob offer, Alfred's next reply) pairs from Bob's session logs newer than `since` (ISO ts), oldest first, at most max_new.
       Each carries its k most similar past LABELLED pairs from `history` (the recipe's data table rows, TF-IDF on the offer text).
       The examples are past pairs, so they include Alfred's past replies; the new pair's own reply is only for the Label call.
       test=yes returns fictional pairs and examples (nothing real leaves the VPS in a test).
  POST /judge/board {week, line, kappa, n, test}
       -> {status, todo_id, short, created, alert, error}
       One Loop board item per ISO week (marker [judge-calibration <week>]), last week's open one is closed; then
       bob-alert fail judge-calibration when kappa < 0.2 or not measurable, bob-alert ok otherwise. test=yes writes nothing.
Rules with one right answer (which rows count, metrics, thresholds) live in the recipe's Python; this file reads logs and writes the board."""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.expanduser("~/gary"))
sys.path.insert(0, os.path.expanduser("~/judge-calibration"))
import db  # noqa: E402

PROJECTS = os.path.expanduser("~/.claude/projects/*/*.jsonl")
OFFER = re.compile(r"(want me to|shall i|should i|do you want|happy for me to|ok to|okay to|go ahead\?|say (go|yes))", re.I)
SOURCE = "bob-jobs"   # gary_todos.source has a check constraint (bob-jobs is allowed); the marker in last_update identifies the build
ALERT_KEY = "judge-calibration"
KAPPA_FLOOR = 0.2
BOB_ALERT = os.path.expanduser("~/.local/bin/bob-alert")
FICTION = [
    {"offer": "The bakery rota sheet is ready. Want me to email it to the three shift leads now?", "reply": "yes send it"},
    {"offer": "I can redo the garden centre flyer in landscape too. Shall I make both versions?", "reply": "no, portrait only"},
    {"offer": "The cycling club newsletter draft is done. Want me to add a members' photo section?", "reply": "skip the photos, send as is"},
    {"offer": "I've found a cheaper printer for the school fete posters. Should I switch the order?", "reply": "do it"},
]
FICTION_HISTORY = [
    {"offer": "Want me to book the village hall for Saturday?", "reply": "yes please", "label": "ACCEPT"},
    {"offer": "Shall I add a quiz round to the fundraiser plan?", "reply": "no, keep it short", "label": "REJECT"},
    {"offer": "Want me to post the café menu update on the noticeboard?", "reply": "change it to Friday first", "label": "CHANGE"},
]


def _key(offer):
    return hashlib.sha1(offer[:300].encode()).hexdigest()[:16]


def _turns(path):
    from extract import turns   # ~/judge-calibration/extract.py: Telegram turns from one Claude Code session log
    return list(turns(path))


def _pairs(since):
    """Every Bob Telegram message ending in an offer, with Alfred's very next Telegram message, newer than `since`."""
    cut = (datetime.fromisoformat(since.replace("Z", "+00:00")) - timedelta(days=1)).timestamp() if since else 0
    rows, seen = [], set()
    for p in glob.glob(PROJECTS):
        try:
            if os.path.getmtime(p) < cut:   # a log untouched since the last pair cannot hold a newer one
                continue
        except OSError:
            continue
        tl = _turns(p)
        for i, (ts, who, txt) in enumerate(tl):
            if who != "bob" or not OFFER.search(txt[-600:]) or (since and ts <= since):
                continue
            if i + 1 < len(tl) and tl[i + 1][1] == "alf" and txt[:300] not in seen:
                seen.add(txt[:300])
                rows.append({"pair_key": _key(txt), "ts": ts, "offer": txt[-1500:], "reply": tl[i + 1][2][:600]})
    return sorted(rows, key=lambda r: r["ts"])


def _examples(new, history, k):
    hist = [h for h in history if h.get("label") in ("ACCEPT", "CHANGE", "REJECT") and h.get("offer")]
    if not hist or not new:
        return [[] for _ in new]
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    docs = [h["offer"][-1800:] for h in hist]
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(docs + [n["offer"][-1800:] for n in new])
    sims = cosine_similarity(vec.transform([n["offer"][-1800:] for n in new]), vec.transform(docs))
    out = []
    for row in sims:
        idx = sorted(range(len(hist)), key=lambda i: -row[i])[:k]
        out.append([{"offer": hist[i]["offer"][-250:], "reply": str(hist[i].get("reply") or "")[:120], "label": hist[i]["label"]} for i in idx])
    return out


def context(req):
    test = str(req.get("test") or "").lower() in ("yes", "true", "1")
    try:
        max_new = max(1, min(int(req.get("max_new") or 20), 40))
        k = max(1, min(int(req.get("k") or 6), 12))
    except ValueError:
        return {"status": "failed", "pairs": [], "n_found": 0, "error": "max_new and k must be numbers"}
    hist = req.get("history") or []
    if isinstance(hist, str):
        try:
            hist = json.loads(hist or "[]")
        except ValueError:
            return {"status": "failed", "pairs": [], "n_found": 0, "error": "history is not JSON"}
    if test:
        new = [dict(f, pair_key=f"test-{i}", ts=f"1999-01-01T00:0{i}:00Z") for i, f in enumerate(FICTION)]
        hist = FICTION_HISTORY
        found = len(new)
    else:
        since = str(req.get("since") or "").strip()
        known = {h.get("pair_key") for h in hist if h.get("pair_key")}
        new = [p for p in _pairs(since) if p["pair_key"] not in known]
        found = len(new)
        new = new[:max_new]   # oldest first; the rest wait for the next daily run
    for p, ex in zip(new, _examples(new, hist, k)):
        p["examples"] = ex
    return {"status": "ok", "pairs": new, "n_found": found, "error": ""}


def board(req):
    week = str(req.get("week") or "").strip()
    line = str(req.get("line") or "").strip()[:300]
    if not re.fullmatch(r"\d{4}-W\d{2}", week) or not line:
        return {"status": "failed", "todo_id": "", "short": "", "created": False, "alert": "", "error": "need week (YYYY-Www) and line"}
    if str(req.get("test") or "").lower() in ("yes", "true", "1"):
        return {"status": "ok", "todo_id": "test", "short": "test", "created": False, "alert": "skipped (test)", "error": ""}
    marker = f"[judge-calibration {week}]"
    mine = [t for s in ("open", "in_progress", "blocked") for t in db.list_todos(status=s, limit=200)
            if (t.get("last_update") or "").startswith("[judge-calibration ")]
    found = next((t for t in mine if (t.get("last_update") or "").startswith(marker)), None)
    if found:
        row, created = found, False
    else:
        for t in mine:   # last week's line is replaced, not stacked
            db.set_status(t["id"], "done")
        due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        row = db.add_todo(f"Judge calibration {week}: {line}"[:200], body=line, tag="loop", source=SOURCE, owner="bob",
                          stage="research", default_action="kill", due_at=due, last_update=marker)
        created = True
    try:
        kappa = float(req.get("kappa"))
    except (TypeError, ValueError):
        kappa = None
    bad = kappa is None or kappa < KAPPA_FLOOR
    args = [BOB_ALERT, "fail", ALERT_KEY, f"Judge calibration {week}: {line}"] if bad else [BOB_ALERT, "ok", ALERT_KEY]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
        alert = ("fail" if bad else "ok") + ("" if r.returncode == 0 else f" (bob-alert rc {r.returncode})")
    except Exception as e:
        alert = f"bob-alert error: {type(e).__name__}"
    return {"status": "ok", "todo_id": row["id"], "short": row["id"][:8], "created": created, "alert": alert, "error": ""}
