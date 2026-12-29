#!/usr/bin/env python3
"""Judge calibration (Workato, project Alf Builds), 28 Dec 2026. Planned with the Recipe Recipe
(runs/20261228-093011-judge-calibration-weekly-fetch-new-pairs.json in ~/workato/recipe-recipe, 6 steps).
Alf (Telegram, 28 Dec, after the Ship "An AI judge trained on our real calls still said yes" was built as VPS scripts):
"Not sure why you would assume this wouldn't be a recipe. Concerning". The test from ~/judge-calibration, made a recipe.

The question it answers every week: can a judge predict Alfred's yes or no to Bob's offers from the offer alone? It labels his real
replies (one AI call that sees the reply), has a judge predict each blind (a second AI call that never sees it), stores both, and
measures agreement, kappa and how many of his nos the judge caught, so an always-yes judge can't hide.

One data table, judge_calibration: one row per (offer, reply) pair (338 backfilled by backfill.py, run_id backfill-2026-12-28).

  [ALF] REC | Judge calibration | Daily     07:00 Europe/London every day -> Run (async)
  [ALF] LF  | Judge calibration | Run       1 read judge_calibration   2 Python history.py (newest ts, labelled history, run id)
                                            3 VPS /judge/context (new pairs from Bob's logs + 6 similar past cases each)
                                            4 Python prep_label.py   IF new: 5 Label function   6 Python prep_judge.py (blindness check)
                                            IF any to judge: 7 Judge function   8 Python rows.py   9 foreach add row
                                            10 read again   11 Python metrics.py (last 60 judged: agreement, kappa, catch rates)
                                            12 VPS /judge/board (every run; the VPS keeps one line per ISO week, skips tests)
                                            12b/12c a failed board call fails the job   13 Build Ledger   14 return the line
                                            catch: E1 VPS /judge/alert (bob-alert with recipe URL + job URL, WR2)   E2 stop with error
  [ALF] LF  | Judge calibration | Label     ONE Model Gateway call: label each reply ACCEPT / CHANGE / REJECT / OTHER (sees the reply)
  [ALF] LF  | Judge calibration | Judge     ONE Model Gateway call: predict ACCEPT / NOT from the offer + past cases (never the reply)
  [ALF] API | Judge calibration | Run now   POST /judge-calibration-v1/run {test} -> Run async -> 200 accepted (G47)
  [ALF] LF  | Judge calibration | VPS call  POST the render service (G15: the one rest connection that reaches the VPS)

Deliberate changes from the blueprint: two AI functions instead of one call (the blueprint itself flagged that one call cannot be
blind: the labeller must see the reply and the judge must not), each job still makes one call per function (H02). Runs daily, at most
20 new pairs a run, so every AI request stays inside the 10,000-token cap (WA4); the board keeps one line a week (VPS idempotency).
Similar past cases are picked on the VPS (TF-IDF), because the logs live there. Test runs (test=yes) use fictional pairs from the VPS,
are stored with is_test=yes and their own run_id, are measured on their own, and never reach the board.
Re-run this script, wk lint, push --dry-run, push, stop/start the recipes."""
import copy
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/lib"))
_spec = importlib.util.spec_from_file_location("do_builder", os.path.expanduser("~/workato/daily-options/build_recipe.py"))
DO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DO)   # shared step helpers from Daily Three Options (same shapes, already proven)
_spec = importlib.util.spec_from_file_location("br_builder", os.path.expanduser("~/workato/bob-regress/build_recipe.py"))
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)   # py_step with array outputs + foreach (G32)
import ledger  # noqa: E402

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Alf Builds")
TABLE = {"zip_name": "judge_calibration.workato_db_table.json", "name": "judge_calibration", "folder": ""}
DO_TABLE = {"zip_name": "daily_options.workato_db_table.json", "name": "daily_options", "folder": ""}   # 28 Dec: option-order test rows
VPS = ("[ALF] LF | Judge calibration | VPS call", "alf_lf_judge_calibration_vps_call.recipe.json")
LABEL = ("[ALF] LF | Judge calibration | Label", "alf_lf_judge_calibration_label.recipe.json")
JUDGE = ("[ALF] LF | Judge calibration | Judge", "alf_lf_judge_calibration_judge.recipe.json")
RUN = ("[ALF] LF | Judge calibration | Run", "alf_lf_judge_calibration_run.recipe.json")
DAILY = ("[ALF] REC | Judge calibration | Daily", "alf_rec_judge_calibration_daily.recipe.json")
NOW = ("[ALF] API | Judge calibration | Run now", "alf_api_judge_calibration_run_now.recipe.json")
GROUP = ("[ALF] API | Judge Calibration", "alf_api_judge_calibration.api_group.json")
EP_NAME, EP_FILE = "Run judge calibration", "run_judge_calibration.api_endpoint.json"   # the file name wk pull gives it (G-new)
AI_OUT = ["status", "result_json", "error", "prompt_tokens", "completion_tokens"]
RUN_OUT = ["status", "line", "kappa", "n", "n_new", "n_found", "run_id", "error"]

for mod in (DO, H):   # point the shared helpers at this build
    mod.HERE, mod.OUT = HERE, OUT
DO.TABLE, DO.VPS = TABLE, VPS
DO.U = lambda p, alias: f"jc-{p}-{alias.replace('_', '-')}"[:36]
H.uid = DO.U
dp, pill, f, BR = DO.dp, DO.pill, DO.f, DO.BR
py = lambda alias, k: pill("py_eval", alias, "output", k)
fnres = lambda alias, k: pill("workato_recipe_function", alias, "result", k)
IDS = json.load(open(os.path.join(HERE, "ids.json"))) if os.path.exists(os.path.join(HERE, "ids.json")) else {}
GW = {"account_id": DO.GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}


# ---------------------------------------------------------------- [ALF] LF | Judge calibration | VPS call
def vps_recipe():
    r = DO.vps_recipe()
    r["name"] = VPS[0]
    r["description"] = ("Calls the render service on the VPS for Judge calibration: /judge/context (new offer/reply pairs from Bob's logs "
                        "and similar past cases), /judge/board (the weekly line on the Loop board). Logs and keys stay on the VPS.")
    s = json.dumps(r).replace("Render service (Daily options)", "Render service (Judge calibration)").replace(
        "(/options/context, /options/pick or /dojo/notify)", "(/judge/context or /judge/board)").replace(
        "The board key and Bob's bot token live there", "Bob's logs and the board key live there")
    return json.loads(s)


# ---------------------------------------------------------------- [ALF] LF | Judge calibration | Label / Judge
def ai_recipe(which):
    name, p = (LABEL, "lab") if which == "label" else (JUDGE, "jud")
    what = ("label each of Alfred's replies ACCEPT / CHANGE / REJECT / OTHER (the only call that sees his reply)" if which == "label"
            else "predict ACCEPT or NOT for each offer from the offer and similar past cases only (never sees the reply)")
    gw = copy.deepcopy(json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json"))))
    gw.update(**{"as": "ask_gateway"}, uuid=DO.U(p, "ask-gateway"), comment=f"1 JUDGEMENT ONLY: Model Gateway, ONE call: {what}")
    gw["input"]["request"]["body"] = "=" + dp("workato_recipe_function", "trigger", "parameters", "request_json")   # built in Python
    gw["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"   # G01
    gw["input"]["request_name"] = f"Judge calibration {which} (Model Gateway)"
    gw["input"]["response"] = {"output_type": "json"}   # G02
    parse = DO.py_step(p, "parse", f"2 DETERMINISTIC: read the JSON answer, count tokens for the Build Ledger", f"parse_{which}.py",
                       {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json"},
                       ["ok", "result_json", "error", "prompt_tokens", "completion_tokens"])
    o = lambda k: py("parse", k)
    ok = DO.fn_return(p, "return_ok", AI_OUT, {"status": "ok", "result_json": o("result_json"), "prompt_tokens": o("prompt_tokens"),
                                               "completion_tokens": o("completion_tokens")}, "3 Return the parsed answer")
    bad = DO.fn_return(p, "return_unreadable", AI_OUT, {"status": "failed", "error": o("error")}, "3 Return why it could not be read")
    trig = DO.fn_trigger(p, ["request_json"], AI_OUT)
    trig["block"] = [gw, parse, DO.if_eq(p, "if_readable", o("ok"), "yes", "2b CONTROL: usable answer?", [ok, DO.els(p, "else-bad", [bad])])]
    DO.number(trig)
    return {"name": name[0], "private": True, "concurrency": 2, "version": 1, "code": trig,
            "description": f"Judge calibration: ONE Model Gateway call to {what}. The request is built by Run's Python; this returns JSON.",
            "config": [DO.FN, DO.PY, GW]}


# ---------------------------------------------------------------- [ALF] LF | Judge calibration | Run
def run_recipe():
    p = "run"
    test = "#{" + dp("workato_recipe_function", "trigger", "parameters", "test") + "}"
    rows_in = lambda alias: "=" + dp("workato_db_table", alias, "records") + ".to_json"
    cols = json.dumps(DO.cols())
    rd = DO.read_table(p, "read_rows", "1 ACTION: read judge_calibration (every pair so far)")
    hist = DO.py_step(p, "history", "2 DETERMINISTIC: newest pair we have, the pairs we know, the labelled history for examples, the run id",
                      "history.py", {"rows_json": rows_in("read_rows"), "cols_json": cols, "test": test, "job_id": DO.JOB},
                      ["run_id", "since", "n_rows", "n_history", "context_body_json"])
    ctx = DO.call_vps(p, "get_pairs", "/judge/context", py("history", "context_body_json"),
                      "3 ACTION: new offer/reply pairs from Bob's logs, each with 6 similar past cases (VPS; test = fiction)")
    pl = DO.py_step(p, "prep_label", "4 DETERMINISTIC: the new pairs, and the ONE Label request (the only step that sees the replies)",
                    "prep_label.py", {"vps_json": DO.vps_json("get_pairs"), "test": test},
                    ["ok", "has_new", "n_new", "n_found", "error", "pairs_json", "label_request_json"])
    lab = DO.call_fn(p, "label", LABEL, {"request_json": py("prep_label", "label_request_json")},
                     "5 ACTION: Label function (one Model Gateway call)", result=AI_OUT)
    pj = DO.py_step(p, "prep_judge", "6 DETERMINISTIC: keep the labels; the ONE Judge request from offers + past cases; blindness check",
                    "prep_judge.py", {"pairs_json": py("prep_label", "pairs_json"), "labels_json": fnres("label", "result_json")},
                    ["ok", "has_judge", "n_judge", "error", "labelled_json", "judge_request_json"])
    jud = DO.call_fn(p, "judge", JUDGE, {"request_json": py("prep_judge", "judge_request_json")},
                     "7 ACTION: Judge function (one Model Gateway call, never sees the replies)", result=AI_OUT)
    stop = lambda alias, what, err: DO.stop(p, alias, "=('Judge calibration: " + what + ": ' + " + err + ".to_s)[0, 900]",
                                            "Fail the job so the daily Health check sees it")
    jud_if = DO.if_eq(p, "if_judge", py("prep_judge", "has_judge"), "yes", "6c CONTROL: anything left to judge (OTHER is never judged)?",
                      [jud, DO.if_eq(p, "if_judged", fnres("judge", "status"), "failed", "7b CONTROL: an unreadable Judge answer fails the job",
                                     [stop("stop_judge", "judge failed", dp("workato_recipe_function", "judge", "result", "error"))])])
    keys = ["pair_key", "ts", "offer", "reply", "label", "label_why", "pred", "p_accept", "judge_why", "run_id", "is_test"]
    rws = H.py_step(p, "rows", "8 DETERMINISTIC: one row per pair: label + blind prediction", "rows.py",
                    {"labelled_json": py("prep_judge", "labelled_json"), "preds_json": fnres("judge", "result_json"), "test": test,
                     "run_id": py("history", "run_id")}, ["n_rows", "n_missing_pred"], arrays=[("rows", keys)])
    vals = {k: H.cur("each_row", k) for k in keys}
    vals.update(created=DO.NOW_TS, job_id=DO.JOB)
    add = H.foreach(p, "each_row", "#{" + dp("py_eval", "rows", "output", "rows") + "}", "9 CONTROL: each new pair",
                    [DO.add_record(p, "add_pair", vals, "9 ACTION: add the pair row")])
    pj_if = DO.if_eq(p, "if_prep_judge", py("prep_judge", "ok"), "yes", "6b CONTROL: labels usable and the judge request is blind?",
                     [jud_if, rws, add, DO.els(p, "else-prep-judge", [stop("stop_prep_judge", "not judged", dp("py_eval", "prep_judge", "output", "error"))])])
    lab_if = DO.if_eq(p, "if_labelled", fnres("label", "status"), "ok", "5b CONTROL: Label answer usable?",
                      [pj, pj_if, DO.els(p, "else-label", [stop("stop_label", "label failed", dp("workato_recipe_function", "label", "result", "error"))])])
    new_if = DO.if_eq(p, "if_new", py("prep_label", "has_new"), "yes", "4c CONTROL: any new pairs since the last run?", [lab, lab_if])
    rd2 = DO.read_table(p, "read_again", "10 ACTION: read judge_calibration again (with today's rows)")
    rdo = DO.read_table(p, "read_options", "10b ACTION: read daily_options (the option-order test rows from Judge pick)", table=DO_TABLE)
    met = DO.py_step(p, "metrics", "11 DETERMINISTIC: last 60 judged pairs: agreement, kappa, nos caught, yeses caught, how often it said yes",
                     "metrics.py", {"rows_json": rows_in("read_again"), "cols_json": cols,
                                    "do_rows_json": rows_in("read_options"), "do_cols_json": json.dumps(DO.cols(DO_TABLE)), "test": test, "run_id": py("history", "run_id"),
                                    "today": DO.TODAY, "label_pt": fnres("label", "prompt_tokens"), "label_ct": fnres("label", "completion_tokens"),
                                    "judge_pt": fnres("judge", "prompt_tokens"), "judge_ct": fnres("judge", "completion_tokens")},
                     ["line", "kappa", "kappa_low", "kappa_high", "probe", "n", "agree", "caught_not", "caught_accept", "said_yes", "week", "board_body_json", "steps_json", "is_test"])
    m = lambda k: py("metrics", k)
    post = DO.call_vps(p, "post_line", "/judge/board", m("board_body_json"),
                       "12 ACTION: the line to the Loop board on every run; the VPS keeps one line per ISO week (first run of the week "
                       "wins, so a failed Monday catches up on Tuesday) and skips tests")
    posted = DO.py_step(p, "posted", "12b DETERMINISTIC: did the board call really succeed?", "posted.py",
                        {"vps_json": DO.vps_json("post_line")}, ["ok", "short", "alert", "error"])
    posted_if = DO.if_eq(p, "if_posted", py("posted", "ok"), "no", "12c CONTROL: a failed board call fails the job (G162)",
                         [stop("stop_board", "board line not written", dp("py_eval", "posted", "output", "error"))])
    lg = DO.if_eq(p, "if_real", m("is_test"), "no", "12d CONTROL: tests never write a Build Ledger row (the ledger has no test field)",
                  [ledger.ledger_step("judge-calibration", RUN[0], m("steps_json"), DO.U(p, "ledger"), "13 ACTION: Build Ledger (async)")])
    done = DO.fn_return(p, "return_line", RUN_OUT, {"status": "ok", "line": m("line"), "kappa": m("kappa"), "n": m("n"),
                                                     "n_new": py("prep_label", "n_new"), "n_found": py("prep_label", "n_found"),
                                                     "run_id": py("history", "run_id")}, "14 RESPONSE: return the line, the kappa and the counts to the caller")
    ok_if = DO.if_eq(p, "if_pairs", py("prep_label", "ok"), "yes", "4b CONTROL: the VPS answered",
                     [new_if, rd2, rdo, met, post, posted, posted_if, lg, done,
                      DO.els(p, "else-no-pairs", [stop("stop_no_pairs", "no pairs", dp("py_eval", "prep_label", "output", "error"))])])
    err_msg = DO.catch_msg("catch_errors")
    notify_body = ("={'error' => " + err_msg + ".to_s[0, 400], 'recipe_id' => '" + str(IDS.get("run", "")) + "', 'job_id' => "
                   + DO.JOB[2:-1] + ", 'test' => " + dp("workato_recipe_function", "trigger", "parameters", "test") + "}.to_json")   # DO.JOB is the job_id pill in #{...} form; the formula needs the bare _dp
    notify = DO.call_vps(p, "notify_failure", "/judge/alert", notify_body,
                         "E1 ACTION: notify (WR2): bob-alert judge-calibration-run with the error, recipe URL and job URL (VPS route)")
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": DO.U(p, "catch"), "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "comment": "E CONTROL: on any error, notify then fail (WR2)",
             "block": [notify, DO.stop(p, "stop_failed", "=('Judge calibration failed: ' + " + err_msg + ".to_s)[0, 900]",
                                       "E2 CONTROL: then stop with error so the daily Health check sees it")]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": DO.U(p, "try"), "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "Monitor the whole job (no retry: a retry would add rows twice)",
            "block": [rd, hist, ctx, pl, ok_if, catch]}
    trig = DO.fn_trigger(p, ["test"], RUN_OUT)
    trig["block"] = [tryb]
    DO.number(trig)
    return {"name": RUN[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Judge calibration: new offer/reply pairs from Bob's logs (VPS); Label call (sees the reply); Judge call (blind, "
                           "offer + past cases only); one row per pair in judge_calibration; agreement, kappa and catch rates over the "
                           "last 60; the line to the Loop board every run (one per ISO week, kept by the VPS); on error, alert then fail. Source: ~/workato/judge-calibration.",
            "code": trig, "config": [DO.FN, DO.PY, DO.DB, ledger.FN_CONFIG]}


# ---------------------------------------------------------------- [ALF] REC | Judge calibration | Daily
def daily_recipe():
    r = DO.noon_recipe()
    trig = r["code"]
    trig["uuid"] = DO.U("daily", "trigger")
    trig["comment"] = "Every day at 07:00 Europe/London (timezone set explicitly, G58)"
    trig["input"]["cron_expression"] = "0 7 * * *"
    trig["block"] = [DO.call_fn("daily", "run", RUN, {"test": "no"}, "1 ACTION: start Run in the background (two AI calls can pass 30 s)",
                                sync=False)]
    DO.number(trig)
    r.update(name=DAILY[0], code=trig,
             description="Judge calibration: every day at 07:00 London, run the test on new pairs (one board line per week).")
    return r


# ---------------------------------------------------------------- [ALF] API | Judge calibration | Run now
def now_recipe():
    r = DO.now_recipe()
    s = json.dumps(r).replace(DO.PROPOSE[0], RUN[0]).replace(DO.PROPOSE[1], RUN[1]).replace(
        "yes = nothing sent, nothing on the board (chat 1, run date 1999-01-01)",
        "yes = fictional pairs, stored as is_test=yes, never on the board; fail = a check fails on purpose (proves the catch)").replace(
        "1 ACTION: start Propose in the background (the AI call can pass 30 s, G04)",
        "1 ACTION: start Run in the background (two AI calls can pass 30 s, G04)").replace('"do-now-', '"jc-now-')
    r = json.loads(s)
    r.update(name=NOW[0], description="Judge calibration: POST /run {test} runs the test now (on demand and for tests, G47).")
    return r


ROLE_OF = {"stop": "CONTROL", "try": "CONTROL", "catch": "CONTROL", "if": "CONTROL", "foreach": "CONTROL"}
NROLE = __import__("re").compile(r"^(\d+[a-z]?|E\d?) [A-Z][A-Z ]*[A-Z]: ")


def roles(recipe):
    """H03: every step comment starts 'N ROLE:'. Steps the shared helpers left without one get their number and a role here."""
    def walk(c):
        for b in c.get("block") or []:
            cm = (b.get("comment") or "").strip()
            if b.get("keyword") != "else" and not NROLE.match(cm):
                kw, name = b.get("keyword"), b.get("name") or ""
                role = ROLE_OF.get(kw) or ("RESPONSE" if name in ("return_result", "return_response") else
                                           "DETERMINISTIC" if b.get("provider") == "py_eval" else
                                           "JUDGEMENT ONLY" if b.get("provider") == "open_ai_utility" else "ACTION")
                cm = __import__("re").sub(r"^\d+[a-z]? ", "", cm)   # drop a bare leading number ('3 Return ...')
                keep = len(cm) > 1 and cm[:2].isupper()   # an acronym or all-caps word stays as it is
                b["comment"] = f"{b.get('number', 0)} {role}: " + ((cm if keep else cm[0].lower() + cm[1:]) if cm else (b.get("as") or kw).replace("_", " "))
            walk(b)
    walk(recipe["code"])
    return recipe


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(roles(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(VPS[1], vps_recipe())
    w(LABEL[1], AIF.wrap(ai_recipe("label")))
    w(JUDGE[1], AIF.wrap(ai_recipe("judge")))
    w(RUN[1], run_recipe())
    w(DAILY[1], daily_recipe())
    w(NOW[1], now_recipe())
    grp = {"folder": "", "name": GROUP[0], "zip_name": GROUP[1]}
    w(GROUP[1], {"description": "Bob: Judge calibration (can a judge predict Alf's yes or no?)", "handle": "judge-calibration-v1",
                 "name": GROUP[0], "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    w(EP_FILE, {"api_group_id": grp, "legacy": False, "method": "POST", "name": EP_NAME, "path": "run",
                "recipe_id": {"folder": "", "name": NOW[0], "zip_name": NOW[1]}, "validate_request": False})
    print("wrote", OUT, VPS[1], LABEL[1], JUDGE[1], RUN[1], DAILY[1], NOW[1], EP_FILE)
