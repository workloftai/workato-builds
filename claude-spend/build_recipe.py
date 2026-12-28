#!/usr/bin/env python3
"""Claude spend daily (Workato, project Alf Builds), 28 Dec 2026. Planned with the Recipe Recipe
(runs/20261228-094827-claude-spend-tracker-daily-pull-yesterda.json in ~/workato/recipe-recipe).

Every morning: yesterday's Claude API spend from our own meter, one line into the spend Google Doc, and an alert when a day
costs more than $10 or the month to date passes 80% of the $110 monthly limit. No AI calls.

  [ALF] REC | Claude spend | Daily     07:15 Europe/London every day -> Run (async)
  [ALF] LF  | Claude spend | Run       1 Python prep.py (which day; test = fiction)   2 VPS /spend/day (day + month to date + line)
                                       3 Python assess.py (thresholds, the doc line, the alert)   4 VPS /spend/doc (once per date)
                                       4b check   5 VPS /spend/alert (bob-alert fail with the reason, or ok)   5b check
                                       6 Build Ledger   7 return the line
                                       catch: E1 VPS /spend/error (bob-alert with recipe URL + job URL, WR2)   E2 stop with error
  [ALF] API | Claude spend | Run now   POST /claude-spend-v1/run {test, date} -> Run async -> 200 accepted (G47)
  [ALF] LF  | Claude spend | VPS call  POST the render service (G15)

Deliberate changes from the blueprint: no Anthropic Admin API and no Supabase join. Alfred's Anthropic account is personal, so
there are no admin keys; the figures come from our own meter instead (~/anthropic-spend: meter.py logs every call by caller,
report.py prices it from Ruby's models.yaml), which already attributes spend to callers. No data table: the meter log is the record
and the Google Doc is the report; the doc write is idempotent per date on the VPS. The doc credentials and the alert tool stay on
the VPS. Limits live in py/assess.py: no build in Alf Builds uses project or environment properties (checked 28 Dec 2026).
Test runs (test=yes) use fixed fictional figures for 1999-01-01, never write the doc and never call bob-alert.
Re-run this script, wk lint, push --dry-run, push, stop/start the recipes."""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/lib"))
_spec = importlib.util.spec_from_file_location("do_builder", os.path.expanduser("~/workato/daily-options/build_recipe.py"))
DO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DO)   # shared step helpers from Daily Three Options
_spec = importlib.util.spec_from_file_location("jc_builder", os.path.expanduser("~/workato/judge-calibration/build_recipe.py"))
JC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(JC)   # roles() (H03 comment pass)
import ledger  # noqa: E402

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Alf Builds")
VPS = ("[ALF] LF | Claude spend | VPS call", "alf_lf_claude_spend_vps_call.recipe.json")
RUN = ("[ALF] LF | Claude spend | Run", "alf_lf_claude_spend_run.recipe.json")
DAILY = ("[ALF] REC | Claude spend | Daily", "alf_rec_claude_spend_daily.recipe.json")
NOW = ("[ALF] API | Claude spend | Run now", "alf_api_claude_spend_run_now.recipe.json")
GROUP = ("[ALF] API | Claude Spend", "alf_api_claude_spend.api_group.json")
EP_NAME, EP_FILE = "Run claude spend", "run_claude_spend.api_endpoint.json"   # snake_case of the endpoint name, as wk pull names it (G30)
RUN_OUT = ["status", "date", "line", "breach", "reason", "day_usd", "month_usd", "doc_written", "error"]
IDS = json.load(open(os.path.join(HERE, "ids.json"))) if os.path.exists(os.path.join(HERE, "ids.json")) else {}

DO.HERE, DO.OUT, DO.VPS = HERE, OUT, VPS
DO.U = lambda p, alias: f"cs-{p}-{alias.replace('_', '-')}"[:36]
dp, pill, f, BR = DO.dp, DO.pill, DO.f, DO.BR
py = lambda alias, k: pill("py_eval", alias, "output", k)


def vps_recipe():
    r = DO.vps_recipe()
    r["name"] = VPS[0]
    r["description"] = ("Calls the render service on the VPS for Claude spend: /spend/day (figures from the meter), /spend/doc (the line "
                        "into the Google Doc), /spend/alert and /spend/error (bob-alert). Credentials stay on the VPS.")
    s = json.dumps(r).replace("Render service (Daily options)", "Render service (Claude spend)").replace(
        "(/options/context, /options/pick or /dojo/notify)", "(/spend/day, /spend/doc, /spend/alert or /spend/error)").replace(
        "The board key and Bob's bot token live there", "The meter log, the doc credentials and the alert tool live there")
    return json.loads(s)


def run_recipe():
    p = "run"
    prm = lambda k: "#{" + dp("workato_recipe_function", "trigger", "parameters", k) + "}"
    stop = lambda alias, what, err: DO.stop(p, alias, "=('Claude spend: " + what + ": ' + " + err + ".to_s)[0, 900]",
                                            "fail the job so the daily Health check sees it")
    prep = DO.py_step(p, "prep", "1 DETERMINISTIC: which day (the date asked for, else empty: the VPS takes yesterday in UTC, the meter clock); test = fixed fiction",
                      "prep.py", {"test": prm("test"), "date": prm("date"), "today": DO.TODAY}, ["date", "day_body_json"])
    day = DO.call_vps(p, "get_day", "/spend/day", py("prep", "day_body_json"),
                      "2 ACTION: that day and the month to date from our own meter, priced from Ruby's models.yaml (VPS)")
    asm = DO.py_step(p, "assess", "3 DETERMINISTIC: thresholds ($10 a day, 80% of $110 a month), the doc line, the alert",
                     "assess.py", {"vps_json": DO.vps_json("get_day"), "test": prm("test")},
                     ["ok", "error", "date", "line", "breach", "reason", "doc_body_json", "alert_body_json", "day_usd", "month_usd", "steps_json", "is_test"])
    a = lambda k: py("assess", k)
    doc = DO.call_vps(p, "write_doc", "/spend/doc", a("doc_body_json"),
                      "4 ACTION: the line into the spend Google Doc (VPS; once per date, a re-run never posts twice; tests skipped)")
    doc_ok = DO.py_step(p, "doc_checked", "4b DETERMINISTIC: did the doc call really succeed? (G162)", "checked.py",
                        {"vps_json": DO.vps_json("write_doc")}, ["ok", "written", "alert", "error"])
    doc_if = DO.if_eq(p, "if_doc_failed", py("doc_checked", "ok"), "no", "4c CONTROL: a failed doc write fails the job",
                      [stop("stop_doc", "doc not written", dp("py_eval", "doc_checked", "output", "error"))])
    alr = DO.call_vps(p, "send_alert", "/spend/alert", a("alert_body_json"),
                      "5 ACTION: bob-alert claude-spend fail with the reason when a threshold trips, ok otherwise (VPS; tests skipped)")
    alr_ok = DO.py_step(p, "alert_checked", "5b DETERMINISTIC: did the alert call really succeed? (G162)", "checked.py",
                        {"vps_json": DO.vps_json("send_alert")}, ["ok", "written", "alert", "error"])
    alr_if = DO.if_eq(p, "if_alert_failed", py("alert_checked", "ok"), "no", "5c CONTROL: a failed alert call fails the job",
                      [stop("stop_alert", "alert not sent", dp("py_eval", "alert_checked", "output", "error"))])
    lg = DO.if_eq(p, "if_real", a("is_test"), "no", "5d CONTROL: tests never write a Build Ledger row (the ledger has no test field)",
                  [ledger.ledger_step("claude-spend", RUN[0], a("steps_json"), DO.U(p, "ledger"), "6 ACTION: Build Ledger (async)")])
    done = DO.fn_return(p, "return_line", RUN_OUT, {"status": "ok", "date": a("date"), "line": a("line"), "breach": a("breach"),
                                                     "reason": a("reason"), "day_usd": a("day_usd"), "month_usd": a("month_usd"),
                                                     "doc_written": py("doc_checked", "written")},
                        "7 RESPONSE: return the line, the thresholds result and whether the doc was written")
    ok_if = DO.if_eq(p, "if_figures", a("ok"), "yes", "3b CONTROL: usable figures from the meter?",
                     [doc, doc_ok, doc_if, alr, alr_ok, alr_if, lg, done,
                      DO.els(p, "else-no-figures", [stop("stop_no_figures", "no figures", dp("py_eval", "assess", "output", "error"))])])
    err_msg = DO.catch_msg("catch_errors")
    body = ("={'error' => " + err_msg + ".to_s[0, 400], 'recipe_id' => '" + str(IDS.get("run", "")) + "', 'job_id' => "
            + DO.JOB[2:-1] + ", 'test' => " + dp("workato_recipe_function", "trigger", "parameters", "test") + "}.to_json")
    notify = DO.call_vps(p, "notify_failure", "/spend/error", body,
                         "E1 ACTION: notify (WR2): bob-alert claude-spend-run with the error, recipe URL and job URL (VPS route)")
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": DO.U(p, "catch"), "skip": False, "comment": "E CONTROL: on any error, notify then fail (WR2)",
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [notify, DO.stop(p, "stop_failed", "=('Claude spend failed: ' + " + err_msg + ".to_s)[0, 900]",
                                       "E2 CONTROL: then stop with error so the daily Health check sees it")]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": DO.U(p, "try"), "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "0 CONTROL: monitor the whole job (no retry: the doc write is once per date anyway)",
            "block": [prep, day, asm, ok_if, catch]}
    trig = DO.fn_trigger(p, ["test", "date"], RUN_OUT)
    trig["block"] = [tryb]
    DO.number(trig)
    return {"name": RUN[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Claude spend: yesterday's Claude API spend from our own meter (VPS), thresholds in Python ($10 a day, 80% of "
                           "$110 a month), one line into the spend Google Doc (once per date), bob-alert when a threshold trips. No AI. "
                           "Source: ~/workato/claude-spend.",
            "code": trig, "config": [DO.FN, DO.PY, ledger.FN_CONFIG]}


def daily_recipe():
    r = DO.noon_recipe()
    trig = r["code"]
    trig["uuid"] = DO.U("daily", "trigger")
    trig["comment"] = "0 CONTROL: every day at 07:15 Europe/London (timezone set explicitly, G58)"
    trig["input"]["cron_expression"] = "15 7 * * *"
    trig["block"] = [DO.call_fn("daily", "run", RUN, {"test": "no", "date": ""}, "1 ACTION: start Run in the background", sync=False)]
    DO.number(trig)
    r.update(name=DAILY[0], code=trig, description="Claude spend: every day at 07:15 London, report yesterday's spend (doc line + alert).")
    return r


def now_recipe():
    p = "now"
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    trig = BR.api_trigger("receive_request", [f("test", "Test", hint="yes = fixed fictional figures, no doc write, no alert; fail = the same, but a check fails on purpose (proves the catch)"),
                                              f("date", "Date", hint="YYYY-MM-DD; empty = yesterday (UTC)")],
                          [{"name": "ok", "http_status_code": "200",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"}
                                                       for k in ("status", "error")])}], "200 - OK")
    trig["uuid"] = DO.U(p, "trigger")
    call = DO.call_fn(p, "run", RUN, {"test": rq("test"), "date": rq("date")}, "1 ACTION: start Run in the background (G04)", sync=False)
    ret = BR.api_return(0, "200", "ok", ["status", "error"], {"status": "accepted", "error": ""}, "2 RESPONSE: accepted")
    ret.update(**{"as": "return_ok"}, uuid=DO.U(p, "return"))
    trig["block"] = [call, ret]
    DO.number(trig)
    return {"name": NOW[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Claude spend: POST /run {test, date} runs the report now (on demand and for tests, G47).",
            "code": trig, "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"}, DO.FN]}


if __name__ == "__main__":
    w = lambda n, o: json.dump(JC.roles(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(VPS[1], vps_recipe())
    w(RUN[1], run_recipe())
    w(DAILY[1], daily_recipe())
    w(NOW[1], now_recipe())
    grp = {"folder": "", "name": GROUP[0], "zip_name": GROUP[1]}
    w(GROUP[1], {"description": "Bob: Claude spend daily (meter -> doc line + alert)", "handle": "claude-spend-v1",
                 "name": GROUP[0], "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    w(EP_FILE, {"api_group_id": grp, "legacy": False, "method": "POST", "name": EP_NAME, "path": "run",
                "recipe_id": {"folder": "", "name": NOW[0], "zip_name": NOW[1]}, "validate_request": False})
    print("wrote", OUT, VPS[1], RUN[1], DAILY[1], NOW[1], EP_FILE)
