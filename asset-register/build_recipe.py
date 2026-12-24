#!/usr/bin/env python3
"""Asset register (Workato, project Alf Builds), 24 Dec 2026. Planned with the Recipe Recipe
(runs/20261224-111818-asset-register-keep-one-register-of-ever.json in ~/workato/recipe-recipe, 10 steps, 0 AI calls).
Alf (Telegram, 24 Dec): research and manage our own assets (MCP servers, recipes, automations), "start with 1 and 2, test",
"lean on recipes when building them... scheduled recipes".

One data table, asset_register: one row per asset (recipe, automation, MCP server), upserted by asset_id.

  [ALF] REC | Asset register | Daily recipes   scheduled 06:30 Europe/London -> calls the Sync recipes function
  [ALF] LF  | Asset register | Sync recipes    1 HTTP x3 GET /api/recipes pages (exclude_code; Developer API connection)
                                               2 read asset_register   3 Python reconcile.py (source workato: lifetime job counts ->
                                               7-day deltas from a short daily history)   4 foreach add / foreach update   5 Build Ledger
  [ALF] LF  | Asset register | Apply box       same, from the box snapshot (cron jobs + MCP servers, ~/ops/asset-register/collect.py)
  [ALF] API | Asset register | Push            POST /asset-register-v1/assets {snapshot_json} -> Apply box async -> 202 accepted
  [ALF] API | Asset register | Sync now        POST /asset-register-v1/sync -> Sync recipes async -> 202 accepted (G47: run on demand)
  [ALF] API | Asset register | Summary         POST /asset-register-v1/summary {idle_days} -> read + Python summary.py -> 200

Deliberate changes from the blueprint: the box snapshot is not stored whole (data table text cells hold 10,000 characters, tested),
so the push hands it straight to an async function. Writes only what changed (WE8); 'gone' only when the input is at least 80% of
what was live before. No AI: every rule has one right answer (H01).
Re-run this script, wk lint, push --dry-run, push, stop/start the recipes."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util
_spec = importlib.util.spec_from_file_location("bob_regress_builder", os.path.expanduser("~/workato/bob-regress/build_recipe.py"))
H = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(H)   # shared helpers; loaded by path so build_review can import this file
H.HERE = HERE
H.OUT = OUT = os.path.join(os.path.expanduser("~/workato/wk-dev"), "Alf Builds")
BR, ledger, dp, pill = H.BR, H.ledger, H.dp, H.pill
REG = {"zip_name": "asset_register.workato_db_table.json", "name": "asset_register", "folder": ""}
CONN = {"zip_name": "workato_developer_api_asset_register.connection.json", "name": "Workato Developer API (asset register)", "folder": ""}
COLS = ["asset_id", "type", "name", "owner", "status", "source", "last_activity", "runs_7d", "fails_7d", "cost_30d",
        "last_reviewed", "first_seen", "updated_at", "details_json"]
FN_BOX, FN_BOX_FILE = "[ALF] LF | Asset register | Apply box", "alf_lf_asset_register_apply_box.recipe.json"
FN_RCP, FN_RCP_FILE = "[ALF] LF | Asset register | Sync recipes", "alf_lf_asset_register_sync_recipes.recipe.json"
SCHED, SCHED_FILE = "[ALF] REC | Asset register | Daily recipes", "alf_rec_asset_register_daily_recipes.recipe.json"
PUSH, PUSH_FILE = "[ALF] API | Asset register | Push", "alf_api_asset_register_push.recipe.json"
SYNC, SYNC_FILE = "[ALF] API | Asset register | Sync now", "alf_api_asset_register_sync_now.recipe.json"
SUMM, SUMM_FILE = "[ALF] API | Asset register | Summary", "alf_api_asset_register_summary.recipe.json"
GROUP, GROUP_FILE = "[ALF] API | Asset Register", "alf_api_asset_register.api_group.json"
RC_OUT = ["ok", "error", "warning", "summary", "n_assets", "n_new", "n_changed", "n_gone", "n_same", "steps_json"]
FN_CFG = [{"keyword": "application", "provider": "workato_recipe_function", "skip_validation": False, "account_id": None},
          {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
          {"account_id": None, "keyword": "application", "provider": "py_eval"}]


def fn_trigger(p, params):
    return {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": "fn",
            "uuid": H.uid(p, "fn-trigger"), "skip": False,
            "input": {"parameters_schema_json": json.dumps([BR.f(x) for x in params]), "result_schema_json": json.dumps([BR.f("summary")])},
            "extended_input_schema": [],
            "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object", "properties": [BR.f(x) for x in params]}]}


def fn_param(k):
    return pill("workato_recipe_function", "fn", "parameters", k)


def fn_return(p, value):
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "return_result", "as": "return_summary",
            "uuid": H.uid(p, "return-summary"), "skip": False, "comment": "Return the one-line summary to the caller",
            "input": {"result": {"summary": value}}, "extended_input_schema": [], "extended_output_schema": []}


def http_page(p, n):
    return {"number": 0, "keyword": "action", "provider": "rest", "name": "make_request_v2", "as": f"get_page{n}",
            "uuid": H.uid(p, f"get-page{n}"), "skip": False, "wizardFinished": True,
            "comment": f"1 ACTION: list recipes, page {n} of up to 3 (100 each, exclude_code keeps it ~170 KB; token is in the connection)",
            "input": {"disable_retries": "false",
                      "request": {"method": "GET", "url": f"/api/recipes?per_page=100&page={n}&exclude_code=true"},
                      "request_name": f"List recipes page {n}", "response": {"output_type": "json"}, "wait_for_response": "true"}}


def stop_step(p, err_formula, what, alias="stop_failed"):
    return {"number": 0, "keyword": "stop", "as": alias, "uuid": H.uid(p, alias.replace("_", "-")), "skip": False,
            "comment": "End the job as FAILED with the reason", "extended_input_schema": [], "extended_output_schema": [],
            "input": {"stop_reason": "=('" + what + ": ' + " + err_formula + ".to_s)[0, 300]", "stop_with_error": "true"},
            "visible_config_fields": ["stop_with_error", "stop_reason"]}


def wrap_fn(p, trig, steps, what, retries):
    err = "_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')"
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": H.uid(p, "catch-errors"), "skip": False,
             "input": {"max_retry_count": retries, "retry_interval": 5}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [stop_step(p, err, what)]}
    tryb = {"number": 0, "keyword": "try", "uuid": H.uid(p, "try"), "skip": False, "input": {}, "comment": "Monitor the whole job",
            "extended_input_schema": [], "extended_output_schema": [], "block": steps + [catch]}
    seq = iter(range(0, 400))

    def renum(ss):
        for s in ss:
            s["number"] = next(seq); renum(s.get("block") or [])
    trig["block"] = [tryb]
    renum([trig])
    return trig


def apply_steps(p, source, inputs, build_name, n0):
    """read register -> reconcile -> IF ok: foreach add, foreach update, ledger, return; else stop with the reason."""
    rc = lambda k: dp("py_eval", "reconcile", "output", k)
    reg = H.read(p, REG, "read_register", n0, "every asset row, to upsert by asset_id")
    inputs = dict(inputs, source=source,
                  register_json="=" + dp("workato_db_table", "read_register", "records") + ".to_json",
                  register_token=pill("workato_db_table", "read_register", "continuation_token"),
                  register_cols=json.dumps(H.cols_rid(REG)))
    py = H.py_step(p, "reconcile", f"{n0 + 1} DETERMINISTIC: map the {source} input to rows, compare with the register, emit only new and "
                   "changed rows; 'gone' only if the input is at least 80% of what was live", "reconcile.py", inputs, RC_OUT,
                   arrays=[("to_add", COLS), ("to_update", ["record_id"] + COLS)])
    adds = H.foreach(p, "each_add", "#{" + rc("to_add") + "}", f"{n0 + 2} CONTROL: new assets",
                     [H.add_rec(p, REG, "add_asset", f"{n0 + 2} ACTION: add the asset row", {k: H.cur("each_add", k) for k in COLS})])
    upd_cols = [k for k in COLS if k != "asset_id"]
    upds = H.foreach(p, "each_upd", "#{" + rc("to_update") + "}", f"{n0 + 3} CONTROL: changed or gone assets",
                     [H.upd_rec(p, REG, "update_asset", f"{n0 + 3} ACTION: update the asset row", H.cur("each_upd", "record_id"),
                                {k: H.cur("each_upd", k) for k in upd_cols})])
    lg = ledger.ledger_step("asset-register", build_name, "#{" + rc("steps_json") + "}", H.uid(p, "ledger"),
                            f"{n0 + 4} ACTION: log this job to the Build Ledger (async)")
    ok = H.if_true(p, "if_ok", "#{" + rc("ok") + "}", "CONTROL: input usable? (checked in Python)",
                   [adds, upds, lg, fn_return(p, "#{" + rc("summary") + "} #{" + rc("warning") + "}"),
                    H.els(p, "else_bad", [stop_step(p, rc("error"), "Asset register " + source, "stop_bad_input")])])
    return [reg, py, ok]


def fn_box():
    p = "arb"
    trig = fn_trigger(p, ["snapshot_json"])
    steps = apply_steps(p, "box", {"snapshot_json": fn_param("snapshot_json")}, FN_BOX, 1)
    return {"name": FN_BOX, "version": 1, "private": True, "concurrency": 1, "code": wrap_fn(p, trig, steps, "Asset register box", 0),
            "description": "Asset register: apply a box snapshot (cron automations + MCP servers from ~/ops/asset-register/collect.py) to "
                           "asset_register. Python reconciles; only new / changed / gone rows are written. 0 AI calls. Source: ~/workato/asset-register.",
            "config": FN_CFG + [ledger.FN_CONFIG]}


def fn_recipes():
    p = "arr"
    trig = fn_trigger(p, ["mode"])
    pages = [http_page(p, n) for n in (1, 2, 3)]
    body = lambda n: "=" + dp("rest", f"get_page{n}", "body") + ".to_json"
    steps = pages + apply_steps(p, "workato", {"page1": body(1), "page2": body(2), "page3": body(3)}, FN_RCP, 2)
    return {"name": FN_RCP, "version": 1, "private": True, "concurrency": 1, "code": wrap_fn(p, trig, steps, "Asset register recipes", 2),
            "description": "Asset register: list every recipe in the workspace (Developer API, exclude_code) and upsert them into asset_register "
                           "with status, last run and 7-day runs/failures (from a short daily history of lifetime counts). 0 AI calls.",
            "config": FN_CFG + [ledger.FN_CONFIG, {"account_id": CONN, "keyword": "application", "provider": "rest", "skip_validation": False}]}


def call_fn(p, alias, fn_name, fn_file, params, comment, sync=False):
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe" if sync else "call_recipe_async",
            "as": alias, "uuid": H.uid(p, alias), "skip": False, "comment": comment,
            "dynamicPickListSelection": {"flow_id": fn_name}, "input": {"flow_id": {"zip_name": fn_file, "name": fn_name, "folder": ""},
                                                                         "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(BR.f(k), extends_schema=False) for k in params]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{k}" for k in params]}


def scheduled():
    p = "ars"
    call = call_fn(p, "sync_recipes", FN_RCP, FN_RCP_FILE, {"mode": "scheduled"}, "1 ACTION: run Sync recipes and wait for it", sync=True)
    trig = {"as": "daily", "keyword": "trigger", "name": "scheduled_event", "provider": "clock", "number": 0, "skip": False,
            "uuid": H.uid(p, "daily-trigger"), "comment": "Every day at 06:30 Europe/London (timezone set explicitly, G58)",
            "dynamicPickListSelection": {"time_unit": "Custom schedule"},
            "input": {"cron_expression": "30 6 * * *", "time_unit": "custom_schedule", "timezone": "Europe/London"},
            "extended_input_schema": [{"control_type": "cron", "enforce_template_mode": True, "label": "Cron expression", "name": "cron_expression",
                                       "optional": False, "type": "string"},
                                      {"control_type": "select", "label": "Timezone", "name": "timezone", "optional": True,
                                       "pick_list": "timezone_id_global_pick_list", "pick_list_connection_less": True, "type": "string"}],
            "visible_config_fields": ["time_unit", "cron_expression", "timezone"], "block": [call]}
    seq = iter(range(0, 10))
    for s in [trig, call]:
        s["number"] = next(seq)
    return {"name": SCHED, "version": 1, "private": True, "concurrency": 1, "code": trig,
            "description": "Asset register: every day at 06:30 London, refresh every recipe's row (status, last run, 7-day runs and failures). "
                           "The box pushes its own assets at 06:15. 0 AI calls.",
            "config": [{"account_id": None, "keyword": "application", "provider": "clock"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}]}


def api_async(p, name, alias, req, fn_name, fn_file, params, comment, what):
    resp = ["status", "job_id", "message", "error"]
    trig = H.trigger(p, alias, req, resp)
    call = call_fn(p, "start_fn", fn_name, fn_file, params, comment)
    ret = H.ret(p, resp, "return_accepted", {"status": "accepted", "job_id": ledger.JOB_ID, "message": what}, "Accepted: the function runs on its own")
    trig = H.wrap(p, trig, [call, ret], resp)
    return {"name": name, "version": 1, "private": True, "concurrency": 2, "code": trig,
            "description": f"Asset register API: {what}",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}]}


def summary_api():
    p, T = "arq", "receive_summary"
    resp = ["status", "summary_line", "total", "active", "counts_json", "top_fails_json", "idle_json", "n_idle", "never_reviewed", "error"]
    trig = H.trigger(p, T, [BR.f("idle_days", "Idle days (default 14)")], resp)
    sm = lambda k: "#{" + dp("py_eval", "summarise", "output", k) + "}"
    reg = H.read(p, REG, "read_register", 1, "every asset row")
    py = H.py_step(p, "summarise", "2 DETERMINISTIC: counts by type / status / owner, top 10 failing, idle, never reviewed", "summary.py",
                   {"idle_days": pill("workato_api_platform", T, "request", "idle_days"),
                    "register_json": "=" + dp("workato_db_table", "read_register", "records") + ".to_json",
                    "register_cols": json.dumps(H.cols_rid(REG))},
                   ["ok", "total", "active", "counts_json", "top_fails_json", "idle_json", "n_idle", "never_reviewed", "summary_line"])
    ret = H.ret(p, resp, "return_done", {"status": "done", **{k: sm(k) for k in resp if k not in ("status", "error")}}, "3 Return the summary")
    trig = H.wrap(p, trig, [reg, py, ret], resp)
    return {"name": SUMM, "version": 1, "private": True, "concurrency": 2, "code": trig,
            "description": "Asset register API: POST /summary {idle_days}: counts by type/status/owner, top failing, idle and never-reviewed assets. 0 AI calls.",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"}]}


if __name__ == "__main__":
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FN_BOX_FILE, fn_box())
    w(FN_RCP_FILE, fn_recipes())
    w(SCHED_FILE, scheduled())
    w(PUSH_FILE, api_async("arp", PUSH, "receive_push", [BR.f("snapshot_json", "Snapshot JSON", optional=False)], FN_BOX, FN_BOX_FILE,
                           {"snapshot_json": pill("workato_api_platform", "receive_push", "request", "snapshot_json")},
                           "1 ACTION: hand the snapshot to Apply box (async; too big for a data table cell, too slow for 30 s)",
                           "box snapshot accepted; Apply box is updating asset_register"))
    w(SYNC_FILE, api_async("arn", SYNC, "receive_sync", [BR.f("mode", "Mode")], FN_RCP, FN_RCP_FILE, {"mode": "api"},
                           "1 ACTION: start Sync recipes (async)", "recipe sync started"))
    w(SUMM_FILE, summary_api())
    grp = {"folder": "", "name": GROUP, "zip_name": GROUP_FILE}
    w(GROUP_FILE, {"description": "Asset register: box push, recipe sync, summary", "handle": "asset-register-v1",
                   "name": GROUP, "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    for fn, method, path, name, rf in [("push_box_assets.api_endpoint.json", "POST", "assets", "Push box assets", (PUSH, PUSH_FILE)),
                                       ("sync_recipes_now.api_endpoint.json", "POST", "sync", "Sync recipes now", (SYNC, SYNC_FILE)),
                                       ("asset_register_summary.api_endpoint.json", "POST", "summary", "Asset register summary", (SUMM, SUMM_FILE))]:
        w(fn, {"api_group_id": grp, "legacy": False, "method": method, "name": name, "path": path,
               "recipe_id": {"folder": "", "name": rf[0], "zip_name": rf[1]}, "validate_request": False})
    print("written 6 recipes, 1 group, 3 endpoints")
