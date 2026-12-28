#!/usr/bin/env python3
"""Recipe router (Workato, project Alf Builds), 28 Dec 2026. Planned with the Recipe Recipe
(runs/20261228-094023-recipe-router-every-time-alfred-sends-bo.json in ~/workato/recipe-recipe), design sent to Alfred 28 Dec.

Before Bob acts on a request from Alfred, the router decides: USE an existing recipe, CHANGE one, NEW (run the Recipe Recipe first)
or NONE (not a recipe job). Bob's UserPromptSubmit hook calls it for every Telegram or web message (4 s timeout, falls back to the
keyword matcher), a Telegram reply guard makes the first substantive reply start with a 'Recipe:' line and reports whether Bob
followed the verdict, and a weekly line on the Loop board shows how often he did.

  [ALF] API | Recipe router | Route      POST /recipe-router-v1/route {text, source, correlation_id}, sync, G29:
                                         1 read recipe_library (Common)   2 Python prep.py (catalogue + ONE request)
                                         3 Model Gateway (one call)   4 Python resolve.py (verdict valid? recipe real? else NEW; run from the table)
                                         5 add a recipe_routing row   6 Build Ledger (async, real requests only)   7 return the verdict
  [ALF] API | Recipe router | Outcome    POST /outcome {correlation_id, followed, override_reason, source}: one recipe_routing_outcomes row
  [ALF] LF  | Recipe router | Weekly     1 read recipe_routing   2 read recipe_routing_outcomes   3 Python summary.py (last 7 days)
                                         4 VPS /router/board (one line per ISO week; bob-alert if follow-through < 80% on 5+ outcomes)
                                         5 Build Ledger   6 return the line
  [ALF] REC | Recipe router | Weekly     Monday 07:30 Europe/London -> Weekly (async)
  [ALF] API | Recipe router | Report now POST /report {test} -> Weekly (async)
  [ALF] LF  | Recipe router | VPS call   POST the render service (G15)
Every catch: VPS /router/error (bob-alert recipe-router-run with the recipe URL and job URL, WR2; fired without waiting in the APIs),
then stop with error, so the job shows as failed; an API caller gets the platform's 500 with the message (G169). test (source=test or test=yes|fail) never pages Alfred and never writes a Build Ledger row.

Deliberate changes from the blueprint: whether Bob followed a verdict is a second append-only table joined on correlation_id in
Python (house pattern, G39), not followed/override columns updated in place. No routing-prompt table: the prompt lives in
py/prep.py (H05 would move it to a settings table if it starts changing). Run instructions always come from the library row.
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
_spec.loader.exec_module(DO)
_spec = importlib.util.spec_from_file_location("br_builder", os.path.expanduser("~/workato/bob-regress/build_recipe.py"))
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)
_spec = importlib.util.spec_from_file_location("jc_builder", os.path.expanduser("~/workato/judge-calibration/build_recipe.py"))
JC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(JC)
import ledger  # noqa: E402

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Alf Builds")
LIB = {"zip_name": "Common/recipe_library.workato_db_table.json", "name": "recipe_library", "folder": "Common",
       "folder_full_path": "Home/Common"}   # the library table lives in Common (cross-project, like the Build Ledger)
LIB_FILE = os.path.join(DEV, "Common", "recipe_library.workato_db_table.json")
RT = {"zip_name": "recipe_routing.workato_db_table.json", "name": "recipe_routing", "folder": ""}
OC = {"zip_name": "recipe_routing_outcomes.workato_db_table.json", "name": "recipe_routing_outcomes", "folder": ""}
VPS = ("[ALF] LF | Recipe router | VPS call", "alf_lf_recipe_router_vps_call.recipe.json")
ROUTE = ("[ALF] API | Recipe router | Route", "alf_api_recipe_router_route.recipe.json")
OUTCOME = ("[ALF] API | Recipe router | Outcome", "alf_api_recipe_router_outcome.recipe.json")
WEEKLY = ("[ALF] LF | Recipe router | Weekly", "alf_lf_recipe_router_weekly.recipe.json")
WEEKLY_REC = ("[ALF] REC | Recipe router | Weekly", "alf_rec_recipe_router_weekly.recipe.json")
REPORT = ("[ALF] API | Recipe router | Report now", "alf_api_recipe_router_report_now.recipe.json")
GROUP = ("[ALF] API | Recipe Router", "alf_api_recipe_router.api_group.json")
ENDPOINTS = [("Route request", "route", ROUTE), ("Record outcome", "outcome", OUTCOME), ("Run weekly report", "report", REPORT)]
ROUTE_OUT = ["status", "verdict", "recipe", "project", "run", "reason", "correlation_id", "downgraded", "error"]
OUTCOME_OUT = ["status", "correlation_id", "error"]
WEEKLY_OUT = ["status", "line", "error"]
IDS = json.load(open(os.path.join(HERE, "ids.json"))) if os.path.exists(os.path.join(HERE, "ids.json")) else {}
NOW_UTC = "=now.in_time_zone('UTC').strftime('%Y-%m-%dT%H:%M:%SZ')"

for mod in (DO, H):
    mod.HERE, mod.OUT = HERE, OUT
DO.VPS = VPS
DO.U = lambda p, alias: f"rr-{p}-{alias.replace('_', '-')}"[:36]
H.uid = DO.U
dp, pill, f, BR = DO.dp, DO.pill, DO.f, DO.BR
py = lambda alias, k: pill("py_eval", alias, "output", k)
GW = {"account_id": DO.GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}
API_CFG = {"account_id": None, "keyword": "application", "provider": "workato_api_platform"}


def cols_of(path):
    return {c["title"]: c["id"].replace("-", "_") for c in json.load(open(path))["schema"] if not c.get("hidden")}


def read_any(p, t, path, alias, comment):
    props = [{"control_type": "text", "label": k, "name": v, "type": "string", "optional": True} for k, v in cols_of(path).items()]
    return {"keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": alias, "comment": comment,
            "dynamicPickListSelection": {"table_id": t["name"]}, "input": {"table_id": t, "limit": "1000"},
            "extended_input_schema": [], "extended_output_schema": [{"label": "Records", "name": "records", "type": "array", "of": "object",
                                                                    "properties": props}],
            "uuid": DO.U(p, alias), "skip": False}


def ret(p, alias, out_keys, vals, comment):
    r = BR.api_return(0, "200", "ok", out_keys, dict({k: "" for k in out_keys}, **vals), comment)
    r.update(**{"as": alias}, uuid=DO.U(p, alias))   # every return its own alias (G18)
    return r


def api_trig(p, fields, out_keys):
    t = BR.api_trigger("receive_request", fields, [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out_keys])}], "200 - OK")
    t["uuid"] = DO.U(p, "trigger")
    return t


def notify(p, test_expr, wait=True):
    """WR2: bob-alert recipe-router-run with the error, recipe URL and job URL (VPS); tests are only recorded there.
    wait=False fires it without waiting (call_recipe_async), so an API caller gets its failed answer at once."""
    rid = str(IDS.get({"route": "route", "out": "outcome", "wk": "weekly"}[p], ""))
    body = ("={'error' => " + DO.catch_msg("catch_errors") + ".to_s[0, 400], 'recipe_id' => '" + rid + "', 'job_id' => "
            + DO.JOB[2:-1] + ", 'test' => " + test_expr + "}.to_json")
    if wait:
        return DO.call_vps(p, "notify_failure", "/router/error", body,
                           "E1 ACTION: notify (WR2): bob-alert recipe-router-run with the error, recipe URL and job URL (VPS route)")
    return DO.call_fn(p, "notify_failure", VPS, {"path": "/router/error", "body_json": body},
                      "E1 ACTION: notify (WR2), fired without waiting: bob-alert recipe-router-run with the error, recipe URL and job URL",
                      sync=False)


def catch(p, block):
    return {"keyword": "catch", "as": "catch_errors", "uuid": DO.U(p, "catch"), "skip": False, "comment": "E CONTROL: on any error, notify then fail (WR2)",
            "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [], "block": block}


def tryb(p, steps, comment):
    return {"keyword": "try", "as": "try_pipeline", "uuid": DO.U(p, "try"), "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": comment, "block": steps}


def vps_recipe():
    r = DO.vps_recipe()
    r["name"] = VPS[0]
    r["description"] = "Calls the render service on the VPS for the Recipe router: /router/board (weekly line) and /router/error (bob-alert)."
    s = json.dumps(r).replace("Render service (Daily options)", "Render service (Recipe router)").replace(
        "(/options/context, /options/pick or /dojo/notify)", "(/router/board or /router/error)").replace(
        "The board key and Bob's bot token live there", "The board key and the alert tool live there")
    return json.loads(s)


def route_recipe():
    p = "route"
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    trig = api_trig(p, [f("text", "Text", optional=False, hint="Alfred's request"), f("source", "Source", hint="telegram, web or test"),
                        f("correlation_id", "Correlation id", hint="set by Bob's hook; joins the outcome")], ROUTE_OUT)
    rd = read_any(p, LIB, LIB_FILE, "read_library", "1 ACTION: read the recipe library (Common)")
    lib_in = {"rows_json": "=" + dp("workato_db_table", "read_library", "records") + ".to_json", "cols_json": json.dumps(cols_of(LIB_FILE))}
    prep = DO.py_step(p, "prep", "2 DETERMINISTIC: the catalogue (name + what it is for) and the ONE request for the model", "prep.py",
                      dict(lib_in, text=rq("text"), source=rq("source")), ["ok", "error", "request_json", "n_recipes", "text"])
    gw = copy.deepcopy(json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json"))))
    gw.update(**{"as": "ask_gateway"}, uuid=DO.U(p, "ask-gateway"),
              comment="3 JUDGEMENT ONLY: Model Gateway, ONE call: USE, CHANGE, NEW or NONE, the recipe name and a one-line reason")
    gw["input"]["request"]["body"] = "=" + dp("py_eval", "prep", "output", "request_json")
    gw["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"   # G01
    gw["input"]["request_name"] = "Route the request (Model Gateway)"
    gw["input"]["response"] = {"output_type": "json"}   # G02
    res = DO.py_step(p, "resolve", "4 DETERMINISTIC: verdict one of four? recipe really in the library? (else NEW, with the reason); run from the table",
                     "resolve.py", dict(lib_in, gateway_body="=" + dp("rest", "ask_gateway", "body") + ".to_json", text=rq("text"), source=rq("source")),
                     ["ok", "error", "verdict", "recipe", "slug", "project", "run", "reason", "model_verdict", "model_recipe", "downgraded",
                      "prompt_tokens", "completion_tokens", "steps_json"])
    r = lambda k: py("resolve", k)
    cid = "#{" + dp("workato_api_platform", "receive_request", "request", "correlation_id") + "}"
    log = H.add_rec(p, RT, "log_route", "5 ACTION: log the decision to recipe_routing",
                    {"correlation_id": cid, "ts": NOW_UTC, "source": rq("source"), "text": py("prep", "text"), "verdict": r("verdict"),
                     "recipe": r("recipe"), "reason": r("reason"), "model_verdict": r("model_verdict"), "model_recipe": r("model_recipe"),
                     "downgraded": r("downgraded"), "job_id": DO.JOB})
    lg = DO.if_eq(p, "if_real", rq("source"), "test", "5b CONTROL: tests never write a Build Ledger row",
                  [DO.els(p, "else-real", [ledger.ledger_step("recipe-router", ROUTE[0], r("steps_json"), DO.U(p, "ledger"),
                                                              "6 ACTION: Build Ledger (async)")])])
    done = ret(p, "return_verdict", ROUTE_OUT, {"status": "ok", "verdict": r("verdict"), "recipe": r("recipe"), "project": r("project"),
                                                "run": r("run"), "reason": r("reason"), "correlation_id": cid, "downgraded": r("downgraded")},
               "7 RESPONSE: the verdict, the recipe, how to run it and the reason")
    bad_model = ret(p, "return_unreadable", ROUTE_OUT, {"status": "failed", "correlation_id": cid, "error": r("error")},
                    "4c RESPONSE: unreadable model answer: failed + reason (the hook falls back to keywords)")
    res_if = DO.if_eq(p, "if_resolved", r("ok"), "yes", "4b CONTROL: a valid verdict?", [log, lg, done, DO.els(p, "else-unresolved", [bad_model])])
    bad_in = ret(p, "return_invalid", ROUTE_OUT, {"status": "failed", "correlation_id": cid, "error": py("prep", "error")},
                 "2c RESPONSE: invalid input: failed + reason (G29)")
    prep_if = DO.if_eq(p, "if_input", py("prep", "ok"), "yes", "2b CONTROL: text and library present?", [gw, res, res_if, DO.els(p, "else-input", [bad_in])])
    is_test = "(" + dp("workato_api_platform", "receive_request", "request", "source") + " == 'test' ? 'yes' : 'no')"
    fail = DO.stop(p, "stop_failed", "=('Recipe router route failed: ' + " + DO.catch_msg("catch_errors") + ".to_s)[0, 900]",
                   "E2 CONTROL: stop with error: the job shows as failed and the caller gets the platform's error answer at once "
                   "(an API return would end the job as succeeded, G169)")
    trig["block"] = [tryb(p, [rd, prep, prep_if, catch(p, [notify(p, is_test, wait=False), fail])], "0 CONTROL: monitor the whole job")]
    DO.number(trig)
    return {"name": ROUTE[0], "private": True, "concurrency": 4, "version": 1, "code": trig,
            "description": "Recipe router: POST /route {text, source, correlation_id}. ONE Model Gateway call says USE, CHANGE, NEW or NONE; "
                           "Python checks the recipe is really in the library (else NEW) and attaches how to run it; every decision is "
                           "logged to recipe_routing. Sync, meant to answer in a few seconds. Source: ~/workato/recipe-router.",
            "config": [API_CFG, DO.PY, DO.DB, DO.FN, GW, ledger.FN_CONFIG]}


def outcome_recipe():
    p = "out"
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    trig = api_trig(p, [f("correlation_id", "Correlation id", optional=False), f("followed", "Followed", optional=False, hint="yes or no"),
                        f("override_reason", "Override reason", hint="what Bob did instead, when not followed"), f("source", "Source")],
                    OUTCOME_OUT)
    chk = DO.py_step(p, "check", "1 DETERMINISTIC: correlation id present, followed yes or no", "outcome.py",
                     {"correlation_id": rq("correlation_id"), "followed": rq("followed"), "override_reason": rq("override_reason")},
                     ["ok", "error", "followed", "override_reason"])
    add = H.add_rec(p, OC, "log_outcome", "2 ACTION: one recipe_routing_outcomes row (append-only; joined on correlation_id weekly)",
                    {"correlation_id": rq("correlation_id"), "ts": NOW_UTC, "followed": py("check", "followed"),
                     "override_reason": py("check", "override_reason"), "source": rq("source"), "job_id": DO.JOB})
    ok = ret(p, "return_ok", OUTCOME_OUT, {"status": "ok", "correlation_id": rq("correlation_id")}, "3 RESPONSE: recorded")
    bad = ret(p, "return_invalid", OUTCOME_OUT, {"status": "failed", "correlation_id": rq("correlation_id"), "error": py("check", "error")},
              "1c RESPONSE: invalid input: failed + reason (G29)")
    is_test = "(" + dp("workato_api_platform", "receive_request", "request", "source") + " == 'test' ? 'yes' : 'no')"
    fail = DO.stop(p, "stop_failed", "=('Recipe router outcome failed: ' + " + DO.catch_msg("catch_errors") + ".to_s)[0, 900]",
                   "E2 CONTROL: stop with error: the job shows as failed and the caller gets the platform's error answer (G169)")
    trig["block"] = [tryb(p, [chk, DO.if_eq(p, "if_valid", py("check", "ok"), "yes", "1b CONTROL: valid outcome?",
                                            [add, ok, DO.els(p, "else-invalid", [bad])]), catch(p, [notify(p, is_test, wait=False), fail])],
                          "0 CONTROL: monitor the whole job")]
    DO.number(trig)
    return {"name": OUTCOME[0], "private": True, "concurrency": 4, "version": 1, "code": trig,
            "description": "Recipe router: POST /outcome {correlation_id, followed, override_reason, source}. Bob's reply guard records "
                           "whether he followed the verdict. No AI.", "config": [API_CFG, DO.PY, DO.DB, DO.FN]}


def weekly_recipe():
    p = "wk"
    test = "#{" + dp("workato_recipe_function", "trigger", "parameters", "test") + "}"
    rt = H.read(p, RT, "read_routes", 1, "the last requests")
    oc = H.read(p, OC, "read_outcomes", 2, "what Bob did")
    sm = DO.py_step(p, "summary", "3 DETERMINISTIC: last 7 days: requests, verdicts, followed vs overridden (joined on correlation_id), new recipe asks",
                    "summary.py", {"routes_json": "=" + dp("workato_db_table", "read_routes", "records") + ".to_json",
                                   "routes_cols": json.dumps(H.cols(RT)),
                                   "outcomes_json": "=" + dp("workato_db_table", "read_outcomes", "records") + ".to_json",
                                   "outcomes_cols": json.dumps(H.cols(OC)), "test": test, "now": NOW_UTC},
                    ["ok", "error", "line", "board_body_json", "steps_json", "is_test"])
    s = lambda k: py("summary", k)
    post = DO.call_vps(p, "post_line", "/router/board", s("board_body_json"),
                       "4 ACTION: the line to the Loop board (one per ISO week on the VPS); bob-alert if follow-through < 80% (tests skipped)")
    chk = DO.py_step(p, "posted", "4b DETERMINISTIC: did the board call really succeed? (G162)", "checked.py",
                     {"vps_json": DO.vps_json("post_line")}, ["ok", "written", "alert", "error"])
    stop = lambda alias, what, e: DO.stop(p, alias, "=('Recipe router weekly: " + what + ": ' + " + e + ".to_s)[0, 900]",
                                          "fail the job so the daily Health check sees it")
    chk_if = DO.if_eq(p, "if_posted", py("posted", "ok"), "no", "4c CONTROL: a failed board call fails the job",
                      [stop("stop_board", "board line not written", dp("py_eval", "posted", "output", "error"))])
    lg = DO.if_eq(p, "if_real", s("is_test"), "no", "4d CONTROL: tests never write a Build Ledger row",
                  [ledger.ledger_step("recipe-router", WEEKLY[0], s("steps_json"), DO.U(p, "ledger"), "5 ACTION: Build Ledger (async)")])
    done = DO.fn_return(p, "return_line", WEEKLY_OUT, {"status": "ok", "line": s("line")}, "6 RESPONSE: return the line")
    ok_if = DO.if_eq(p, "if_summary", s("ok"), "yes", "3b CONTROL: summary usable?",
                     [post, chk, chk_if, lg, done, DO.els(p, "else-summary", [stop("stop_summary", "no summary", dp("py_eval", "summary", "output", "error"))])])
    t_expr = dp("workato_recipe_function", "trigger", "parameters", "test")
    fail = DO.stop(p, "stop_failed", "=('Recipe router weekly failed: ' + " + DO.catch_msg("catch_errors") + ".to_s)[0, 900]",
                   "E2 CONTROL: then stop with error so the daily Health check sees it")
    trig = DO.fn_trigger(p, ["test"], WEEKLY_OUT)
    trig["block"] = [tryb(p, [rt, oc, sm, ok_if, catch(p, [notify(p, t_expr), fail])], "0 CONTROL: monitor the whole job")]
    DO.number(trig)
    return {"name": WEEKLY[0], "private": True, "concurrency": 1, "version": 1, "code": trig,
            "description": "Recipe router weekly: last 7 days of routing (verdicts, follow-through, overrides, new recipe asks), one line on "
                           "the Loop board per ISO week, bob-alert when Bob followed under 80% of verdicts (5+ outcomes). No AI.",
            "config": [DO.FN, DO.PY, DO.DB, ledger.FN_CONFIG]}


def weekly_rec():
    r = DO.noon_recipe()
    trig = r["code"]
    trig["uuid"] = DO.U("wrec", "trigger")
    trig["comment"] = "0 CONTROL: every Monday at 07:30 Europe/London (timezone set explicitly, G58)"
    trig["input"]["cron_expression"] = "30 7 * * 1"
    trig["block"] = [DO.call_fn("wrec", "weekly", WEEKLY, {"test": "no"}, "1 ACTION: start Weekly in the background", sync=False)]
    DO.number(trig)
    r.update(name=WEEKLY_REC[0], code=trig, description="Recipe router: every Monday at 07:30 London, the weekly follow-through line.")
    return r


def report_recipe():
    p = "rep"
    trig = api_trig(p, [f("test", "Test", hint="yes = test rows only, nothing on the board; fail = a check fails on purpose")], ["status", "error"])
    call = DO.call_fn(p, "weekly", WEEKLY, {"test": "#{" + dp("workato_api_platform", "receive_request", "request", "test") + "}"},
                      "1 ACTION: start Weekly in the background (G04)", sync=False)
    trig["block"] = [call, ret(p, "return_ok", ["status", "error"], {"status": "accepted"}, "2 RESPONSE: accepted")]
    DO.number(trig)
    return {"name": REPORT[0], "private": True, "concurrency": 1, "version": 1, "code": trig,
            "description": "Recipe router: POST /report {test} runs the weekly report now (G47).", "config": [API_CFG, DO.FN]}


if __name__ == "__main__":
    import ai_fallback as AIF
    w = lambda n, o: json.dump(JC.roles(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(VPS[1], vps_recipe())
    w(ROUTE[1], AIF.wrap(route_recipe()))
    w(OUTCOME[1], outcome_recipe())
    w(WEEKLY[1], weekly_recipe())
    w(WEEKLY_REC[1], weekly_rec())
    w(REPORT[1], report_recipe())
    grp = {"folder": "", "name": GROUP[0], "zip_name": GROUP[1]}
    w(GROUP[1], {"description": "Bob: Recipe router (USE / CHANGE / NEW / NONE before Bob acts)", "handle": "recipe-router-v1",
                 "name": GROUP[0], "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    for name, path, rec in ENDPOINTS:
        w(name.lower().replace(" ", "_") + ".api_endpoint.json",
          {"api_group_id": grp, "legacy": False, "method": "POST", "name": name, "path": path,
           "recipe_id": {"folder": "", "name": rec[0], "zip_name": rec[1]}, "validate_request": False})
    print("wrote", OUT)
