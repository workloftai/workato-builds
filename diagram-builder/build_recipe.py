#!/usr/bin/env python3
"""Diagram Builder (Workato, project Alf Builds), 28 Dec 2026. Planned with the Recipe Recipe
(runs/20261228-104146-diagram-recipe-turn-a-short-brief-topic.json in ~/workato/recipe-recipe, 7 steps, 1 AI call).
Alf (Telegram, 28 Dec): "Do me a workloft beautiful diagram overview of how we use automation with AI for better, quicker, cheaper
output with audit-ready logs. Should be simple." The Recipe Router said NEW (no diagram recipe), so this is the recipe; his diagram
is its first output.

  [ALF] API | Diagram builder | Start     POST /diagram-builder-v1/start {brief, audience, brand, format, redraft_of, redraft_notes, test}
                                          1 Python start.py (validate, run id)   2 VPS /diagram/start (records it; refuses a redraft
                                          of a redraft)   3 Python started.py   IF ok: 4 Run (async)   5 200 {status accepted, run_id}
  [ALF] LF  | Diagram builder | Run       1 Python prep.py (brief, brand, format; the ONE request)
                                          IF ok: 2 ONE Model Gateway call (title, stages, band, chips, thread as JSON)
                                                 3 Python enforce.py (word caps, icons, British spelling, no dashes, no invented numbers)
                                                 IF ok: 4 VPS /diagram/render (HTML -> PNG with playwright, then the Graphics check recipe)
                                                        5 Python result.py (passed only if PASS and every score >= 4)
                                                        IF render failed: stop (-> catch)   6 VPS /diagram/finish
                                                        6b a store that failed fails the job   7 Build Ledger
                                                        8 return
                                                 ELSE: VPS /diagram/finish needs_review (the rule breaks, for a redraft)
                                          ELSE: VPS /diagram/finish refused
                                          catch: E1 VPS /diagram/error (bob-alert with recipe + job URL, marks the run failed)  E2 stop
  [ALF] API | Diagram builder | Result    POST /diagram-builder-v1/result {run_id} -> the run's state (VPS /diagram/result)
  [ALF] LF  | Diagram builder | VPS call  POST the render service (G15: the one rest connection that reaches the VPS)

Deliberate changes from the blueprint:
- No data table: Workato's data tables are at the 100-table cap (POST /api/data_tables -> 400 limit_reached, 28 Dec), so the run
  state lives on the VPS (~/workato/diagram-builder/state, one JSON per run) behind /diagram/start, /finish, /result.
- Render and Graphics check in ONE VPS call (the VPS posts the PNG to the Graphics check recipe's API with gc.py), so the Run keeps
  one rest connection to the VPS (G15) and the PNG never travels through Workato.
- Rules sit in the Python steps (house pattern: no project properties in Alf Builds). Brand: Workloft only for now.
- Format: portrait 1080x1350 by default (the Graphics check scored a 16:9 five-column layout 3 on phone reading); landscape
  1600x900 when the audience is a deck or a screen.
- One redraft: the check's fixes go back in as redraft_notes on a new Start with redraft_of; a redraft of a redraft is refused.
Test runs (test=yes) run the whole pipeline on a fictional brief but write no Build Ledger row; test=fail makes the VPS render fail on
purpose inside the monitor (proves the catch; /diagram/error only logs it, never pages Alfred).
Re-run this script, wk lint, push --dry-run, push, stop/start the recipes."""
import copy
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/lib"))
_spec = importlib.util.spec_from_file_location("do_builder", os.path.expanduser("~/workato/daily-options/build_recipe.py"))
DO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DO)   # shared step helpers from Daily Three Options (same shapes, already proven)
import ledger  # noqa: E402

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Alf Builds")
VPS = ("[ALF] LF | Diagram builder | VPS call", "alf_lf_diagram_builder_vps_call.recipe.json")
RUN = ("[ALF] LF | Diagram builder | Run", "alf_lf_diagram_builder_run.recipe.json")
START = ("[ALF] API | Diagram builder | Start", "alf_api_diagram_builder_start.recipe.json")
RESULT = ("[ALF] API | Diagram builder | Result", "alf_api_diagram_builder_result.recipe.json")
GROUP = ("[ALF] API | Diagram Builder", "alf_api_diagram_builder.api_group.json")
PARAMS = ["run_id", "brief", "audience", "brand", "format", "redraft_notes", "test"]
START_IN = ["brief", "audience", "brand", "format", "redraft_of", "redraft_notes", "test"]
START_OUT = ["status", "run_id", "error"]
RES_OUT = ["run_id", "status", "error", "png_url", "verdict", "min_score", "scores_json", "fixes_json", "summary", "spec_json", "redraft_of"]
RUN_OUT = ["status", "run_id", "png_url", "verdict", "min_score", "error"]

DO.HERE, DO.OUT, DO.VPS = HERE, OUT, VPS
DO.U = lambda p, alias: f"dg-{p}-{alias.replace('_', '-')}"[:36]
dp, pill, f, BR = DO.dp, DO.pill, DO.f, DO.BR
py = lambda alias, k: pill("py_eval", alias, "output", k)
IDS = json.load(open(os.path.join(HERE, "ids.json"))) if os.path.exists(os.path.join(HERE, "ids.json")) else {}
GW = {"account_id": DO.GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}
API_APP = {"account_id": None, "keyword": "application", "provider": "workato_api_platform"}


def prm(k):
    return "#{" + dp("workato_recipe_function", "trigger", "parameters", k) + "}"


# ---------------------------------------------------------------- [ALF] LF | Diagram builder | VPS call
def vps_recipe():
    r = DO.vps_recipe()
    r["name"] = VPS[0]
    r["description"] = ("Calls the render service on the VPS for Diagram Builder: /diagram/start, /diagram/render (PNG + Graphics check), "
                        "/diagram/finish, /diagram/result, /diagram/error. The renderer and the run state live there.")
    s = json.dumps(r).replace("Render service (Daily options)", "Render service (Diagram builder)").replace(
        "(/options/context, /options/pick or /dojo/notify)", "(/diagram/start, /render, /finish, /result or /error)").replace(
        "The board key and Bob's bot token live there", "The renderer, the PNGs and the run state live there")
    return json.loads(s)


# ---------------------------------------------------------------- [ALF] LF | Diagram builder | Run
def run_recipe():
    p = "run"
    pr = DO.py_step(p, "prep", "1 DETERMINISTIC: brief, brand and format checked; the ONE Model Gateway request (rules in Python, H01)",
                    "prep.py", {k: prm(k) for k in PARAMS}, ["ok", "error", "request_json", "format", "brief", "is_test", "finish_json"])
    gw = copy.deepcopy(json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json"))))
    gw.update(**{"as": "ask_gateway"}, uuid=DO.U(p, "ask-gateway"),
              comment="2 JUDGEMENT ONLY: Model Gateway, ONE call: the diagram's words, order and icons as JSON")
    gw["input"]["request"]["body"] = "=" + dp("py_eval", "prep", "output", "request_json")
    gw["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"   # G01
    gw["input"]["request_name"] = "Diagram builder draft (Model Gateway)"
    gw["input"]["response"] = {"output_type": "json"}   # G02
    en = DO.py_step(p, "enforce", "3 DETERMINISTIC: word caps, 3-6 stages, icons, British spelling, no dashes, no number the brief lacks",
                    "enforce.py", {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "brief": py("prep", "brief"),
                                   "format": py("prep", "format"), "run_id": prm("run_id"), "audience": prm("audience"), "test": prm("test"),
                                   "redraft_notes": prm("redraft_notes")},
                    ["ok", "error", "spec_json", "render_body_json", "fixes", "prompt_tokens", "completion_tokens", "finish_json", "raw_chars"])
    ren = DO.call_vps(p, "render", "/diagram/render", py("enforce", "render_body_json"),
                      "4 ACTION: draw the PNG and run the Graphics check recipe on it (VPS; test=fail fails here on purpose)")
    rs = DO.py_step(p, "result", "5 DETERMINISTIC: passed only if the check says PASS and every score is 4 or more; else needs_review",
                    "result.py", {"vps_json": DO.vps_json("render"), "run_id": prm("run_id"), "spec_json": py("enforce", "spec_json"),
                                  "prompt_tokens": py("enforce", "prompt_tokens"), "completion_tokens": py("enforce", "completion_tokens"),
                                  "job_id": DO.JOB, "brief": py("prep", "brief"), "request_json": py("prep", "request_json"),
                                  "raw_chars": py("enforce", "raw_chars")},
                    ["ok", "status", "png_url", "verdict", "min_score", "scores_json", "fixes_json", "summary", "error", "steps_json", "finish_json"])
    r = lambda k: py("result", k)
    stop = lambda alias, what, err: DO.stop(p, alias, "=('Diagram builder: " + what + ": ' + " + err + ".to_s)[0, 900]",
                                            "CONTROL: fail the job so the catch alerts")
    bad_render = DO.if_eq(p, "if_render_failed", r("ok"), "no", "5b CONTROL: render or check did not happen -> fail the job (catch alerts)",
                          [stop("stop_render", "render failed", dp("py_eval", "result", "output", "error"))])
    fin = DO.call_vps(p, "finish", "/diagram/finish", r("finish_json"), "6 ACTION: store the outcome (Result reads it)")

    def stored(alias, vps_alias, n):   # a failed store fails the job: the catch marks the run failed, so Result never hangs on running
        chk = DO.py_step(p, alias, f"{n} DETERMINISTIC: did /diagram/finish store the outcome?", "finished.py",
                         {"vps_json": DO.vps_json(vps_alias)}, ["ok", "error"])
        return [chk, DO.if_eq(p, "if_" + alias, py(alias, "ok"), "no", f"{n} CONTROL: not stored -> fail the job (catch alerts, marks it failed)",
                              [stop("stop_" + alias, "outcome not stored", dp("py_eval", alias, "output", "error"))])]
    lg = DO.if_eq(p, "if_real", py("prep", "is_test"), "no", "7 CONTROL: tests never write a Build Ledger row",
                  [ledger.ledger_step("diagram-builder", RUN[0], r("steps_json"), DO.U(p, "ledger"), "7 ACTION: Build Ledger (async)")])
    done = DO.fn_return(p, "return_done", RUN_OUT, {"status": r("status"), "run_id": prm("run_id"), "png_url": r("png_url"),
                                                     "verdict": r("verdict"), "min_score": r("min_score")},
                        "8 RESPONSE: the outcome to the caller")
    fin_rej = DO.call_vps(p, "finish_rejected", "/diagram/finish", py("enforce", "finish_json"),
                          "3c ACTION: the draft broke a rule: store needs_review with the reasons (a redraft can fix it)")
    ret_rej = DO.fn_return(p, "return_rejected", RUN_OUT, {"status": "needs_review", "run_id": prm("run_id"), "error": py("enforce", "error")},
                           "3d RESPONSE: rejected draft, with the reasons")
    en_if = DO.if_eq(p, "if_enforced", py("enforce", "ok"), "yes", "3b CONTROL: the draft follows every rule?",
                     [ren, rs, bad_render, fin] + stored("stored", "finish", "6b") + [lg, done,
                      DO.els(p, "else-rejected", [fin_rej] + stored("stored_rej", "finish_rejected", "3e") + [ret_rej])])
    fin_ref = DO.call_vps(p, "finish_refused", "/diagram/finish", py("prep", "finish_json"), "1c ACTION: store refused, with the reason")
    ret_ref = DO.fn_return(p, "return_refused", RUN_OUT, {"status": "refused", "run_id": prm("run_id"), "error": py("prep", "error")},
                           "1d RESPONSE: refused, with the reason")
    pr_if = DO.if_eq(p, "if_prep", py("prep", "ok"), "yes", "1b CONTROL: can the job run?",
                     [gw, en, en_if, DO.els(p, "else-refused", [fin_ref] + stored("stored_ref", "finish_refused", "1e") + [ret_ref])])
    err_msg = DO.catch_msg("catch_errors")
    notify_body = ("={'error' => " + err_msg + ".to_s[0, 400], 'recipe_id' => '" + str(IDS.get("run", "")) + "', 'job_id' => "
                   + DO.JOB[2:-1] + ", 'run_id' => " + dp("workato_recipe_function", "trigger", "parameters", "run_id")
                   + ", 'test' => " + dp("workato_recipe_function", "trigger", "parameters", "test") + "}.to_json")
    notify = DO.call_vps(p, "notify_failure", "/diagram/error", notify_body,
                         "E1 ACTION: notify (WR2): bob-alert diagram-builder-run with the error, recipe URL and job URL; marks the run failed")
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": DO.U(p, "catch"), "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "comment": "E CONTROL: on any error, notify then fail (WR2)",
             "block": [notify, DO.stop(p, "stop_failed", "=('Diagram builder failed: ' + " + err_msg + ".to_s)[0, 900]",
                                       "E2 CONTROL: then stop with error so the daily Health check sees it")]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": DO.U(p, "try"), "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "Monitor the whole job (no retry: the Graphics check and ledger would run twice)",
            "block": [pr, pr_if, catch]}
    trig = DO.fn_trigger(p, PARAMS, RUN_OUT)
    trig["block"] = [tryb]
    DO.number(trig)
    return {"name": RUN[0], "private": True, "concurrency": 2, "version": 1,
            "description": "Diagram Builder: ONE Model Gateway call drafts a simple diagram's words as JSON; Python enforces the house rules; "
                           "the VPS draws it (Workloft style) and the Graphics check recipe scores it; passed only at 4/5 or more on every "
                           "check; the outcome is stored for Result. On error, alert then fail. Source: ~/workato/diagram-builder.",
            "code": trig, "config": [DO.FN, DO.PY, GW, ledger.FN_CONFIG]}


# ---------------------------------------------------------------- [ALF] API | Diagram builder | Start
def start_recipe():
    p = "start"
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    hints = {"brief": "what the diagram must say", "audience": "who reads it (LinkedIn readers, a deck...)", "brand": "workloft",
             "format": "portrait (default, phones) or landscape (decks)", "redraft_of": "run_id of the draft this redraws (one redraft max)",
             "redraft_notes": "the Graphics check's fixes", "test": "yes = fictional brief, no ledger; fail = forced failure (proves the catch)"}
    trig = BR.api_trigger("receive_request", [f(k, k.replace("_", " ").capitalize(), optional=(k != "brief"), hint=hints[k]) for k in START_IN],
                          [{"name": "ok", "http_status_code": "200",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"}
                                                       for k in START_OUT])}], "200 - OK")
    trig["uuid"] = DO.U(p, "trigger")
    st = DO.py_step(p, "start", "1 DETERMINISTIC: brief present; the run id from the job id; the body for the VPS", "start.py",
                    dict({k: rq(k) for k in START_IN}, job_id=DO.JOB), ["ok", "error", "run_id", "start_json"])
    rec = DO.call_vps(p, "record", "/diagram/start", py("start", "start_json"),
                      "2 ACTION: record the run on the VPS (refuses a redraft of a redraft)")
    chk = DO.py_step(p, "started", "3 DETERMINISTIC: recorded, refused or failed?", "started.py", {"vps_json": DO.vps_json("record")},
                     ["ok", "status", "error"])
    run = DO.call_fn(p, "run", RUN, dict({k: rq(k) for k in PARAMS if k != "run_id"}, run_id=py("start", "run_id")),
                     "4 ACTION: start Run in the background (model + render + check can pass 30 s, G04)", sync=False)
    ret_ok = BR.api_return(0, "200", "ok", START_OUT, {"status": "accepted", "run_id": py("start", "run_id"), "error": ""},
                           "5 RESPONSE: accepted, with the run id for Result")
    ret_ok.update(**{"as": "return_ok"}, uuid=DO.U(p, "return-ok"))
    ret_no = BR.api_return(0, "200", "ok", START_OUT, {"status": py("started", "status"), "run_id": py("start", "run_id"),
                                                       "error": py("started", "error")}, "5 RESPONSE: refused or not recorded, with the reason")
    ret_no.update(**{"as": "return_refused"}, uuid=DO.U(p, "return-refused"))
    ret_bad = BR.api_return(0, "200", "ok", START_OUT, {"status": "failed", "error": py("start", "error")}, "2 RESPONSE: invalid request")
    ret_bad.update(**{"as": "return_invalid"}, uuid=DO.U(p, "return-invalid"))
    ok_if = DO.if_eq(p, "if_valid", py("start", "ok"), "yes", "1b CONTROL: a usable request?",
                     [rec, chk, DO.if_eq(p, "if_recorded", py("started", "ok"), "yes", "3b CONTROL: recorded?",
                                         [run, ret_ok, DO.els(p, "else-not-recorded", [ret_no])]),
                      DO.els(p, "else-invalid", [ret_bad])])
    bad = BR.api_return(0, "200", "ok", START_OUT, {"status": "failed", "error": "=" + DO.catch_msg("catch_errors") + ".to_s[0, 500]"},
                        "E1 RESPONSE: answer 200 failed + the reason (G29)")
    bad.update(**{"as": "return_failed"}, uuid=DO.U(p, "return-failed"))
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": DO.U(p, "catch"), "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "comment": "E CONTROL: on any error, answer failed with the reason", "block": [bad]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": DO.U(p, "try"), "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "Monitor the whole job", "block": [st, ok_if, catch]}
    trig["block"] = [tryb]
    DO.number(trig)
    return {"name": START[0], "private": True, "concurrency": 2, "version": 1,
            "description": "Diagram Builder: POST /start {brief, audience, brand, format, redraft_of, redraft_notes, test} -> run_id; Run "
                           "draws and checks it in the background; POST /result {run_id} reads the outcome.",
            "code": trig, "config": [API_APP, DO.PY, DO.FN]}


# ---------------------------------------------------------------- [ALF] API | Diagram builder | Result
def result_recipe():
    p = "res"
    rq = "#{" + dp("workato_api_platform", "receive_request", "request", "run_id") + "}"
    trig = BR.api_trigger("receive_request", [f("run_id", "Run id", optional=False, hint="from Start")],
                          [{"name": "ok", "http_status_code": "200",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"}
                                                       for k in RES_OUT])}], "200 - OK")
    trig["uuid"] = DO.U(p, "trigger")
    body = "={'run_id' => " + dp("workato_api_platform", "receive_request", "request", "run_id") + "}.to_json"
    get = DO.call_vps(p, "get_state", "/diagram/result", body, "1 ACTION: the run's state from the VPS")
    up = DO.py_step(p, "unpack", "2 DETERMINISTIC: the fields, or why it could not be read", "unpack.py", {"vps_json": DO.vps_json("get_state")},
                    RES_OUT)
    ret = BR.api_return(0, "200", "ok", RES_OUT, {k: py("unpack", k) for k in RES_OUT}, "3 RESPONSE: the run's state")
    ret.update(**{"as": "return_state"}, uuid=DO.U(p, "return-state"))
    bad = BR.api_return(0, "200", "ok", RES_OUT, {"status": "failed", "run_id": rq, "error": "=" + DO.catch_msg("catch_errors") + ".to_s[0, 500]"},
                        "E1 RESPONSE: answer 200 failed + the reason (G29)")
    bad.update(**{"as": "return_failed"}, uuid=DO.U(p, "return-failed"))
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": DO.U(p, "catch"), "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "comment": "E CONTROL: on any error, answer failed with the reason", "block": [bad]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": DO.U(p, "try"), "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "Monitor the whole job", "block": [get, up, ret, catch]}
    trig["block"] = [tryb]
    DO.number(trig)
    return {"name": RESULT[0], "private": True, "concurrency": 4, "version": 1,
            "description": "Diagram Builder: POST /result {run_id} -> status (running | passed | needs_review | refused | failed), PNG URL, scores.",
            "code": trig, "config": [API_APP, DO.PY, DO.FN]}


ROLE_OF = {"stop": "CONTROL", "try": "CONTROL", "catch": "CONTROL", "if": "CONTROL", "foreach": "CONTROL"}
NROLE = re.compile(r"^(\d+[a-z]?|E\d?) [A-Z][A-Z ]*[A-Z]: ")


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
                cm = re.sub(r"^(\d+[a-z]?|E\d?) ", "", cm)
                cm = re.sub(r"^[A-Z][A-Z ]*[A-Z]: ", "", cm)
                b["comment"] = f"{b.get('number', 0)} {role}: " + (cm or (b.get("as") or kw).replace("_", " "))
            walk(b)
    walk(recipe["code"])
    return recipe


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(roles(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(VPS[1], vps_recipe())
    w(RUN[1], AIF.wrap(run_recipe()))
    w(START[1], start_recipe())
    w(RESULT[1], result_recipe())
    grp = {"folder": "", "name": GROUP[0], "zip_name": GROUP[1]}
    w(GROUP[1], {"description": "Bob: Diagram Builder (a brief in, a checked diagram out)", "handle": "diagram-builder-v1",
                 "name": GROUP[0], "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    for name, path, rec in (("Start diagram", "start", START), ("Diagram result", "result", RESULT)):
        # the file names wk pull gives them (G121)
        w(name.lower().replace(" ", "_") + ".api_endpoint.json", {"api_group_id": grp, "legacy": False, "method": "POST", "name": name,
                                                                  "path": path,
                                                        "recipe_id": {"folder": "", "name": rec[0], "zip_name": rec[1]}, "validate_request": False})
    print("wrote", OUT, VPS[1], RUN[1], START[1], RESULT[1])
