#!/usr/bin/env python3
"""Build Ledger (7 Dec 2026): every build logs ONE row per job, splitting the work into WORKFLOW / AI / ACTION steps.
  Build Ledger | Log run (recipe function, called once at the end of a job, async so it adds no latency):
    1 Python (deterministic): count steps by role, sum real AI tokens, estimate tokens avoided by workflow steps
    2 data table build_ledger: add ONE row
    3 return {status, est_tokens_avoided}
  Build Ledger API: POST /log -> starts Log run async, returns 202 (for Bob and non-Workato callers).
Writes into ~/workato/wk-dev/Alf Builds/. Then wk lint, push --dry-run, push."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import build_recipes as BR
DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Common")
T = "trigger"
NAME = "[CMN] RF | Build Ledger | Log run"
FILE = "cmn_rf_build_ledger_log_run.recipe.json"
API_NAME = "[CMN] API | Build Ledger"
API_FILE = "cmn_api_build_ledger.recipe.json"
TABLE = {"zip_name": "build_ledger.workato_db_table.json", "name": "build_ledger", "folder": ""}
PARAMS = [BR.f("build", "Build", optional=False, hint="Build slug, e.g. playbook-keeper"), BR.f("recipe_name", "Recipe name"),
          BR.f("job_ref", "Job ref"), BR.f("started_at", "Started at"), BR.f("duration_ms", "Duration ms"),
          BR.f("steps_json", "Steps JSON", hint="[{n, name, role WORKFLOW|AI|ACTION|REVIEW, ai_prompt_tokens, ai_completion_tokens, chars_in, chars_out}]")]
RESULT = [BR.f("status"), BR.f("est_tokens_avoided")]
INTS = ["duration_ms", "steps_total", "steps_workflow", "steps_ai", "steps_action", "ai_prompt_tokens", "ai_completion_tokens", "est_tokens_avoided",
        "review_tokens"]   # 28 Dec: REVIEW steps (independent-check rounds) counted on their own, not in the AI tokens


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


prm = lambda k: dp("workato_recipe_function", T, "parameters", k)
cp = lambda k: dp("py_eval", "compute", "output", k)


def cols():
    sch = json.load(open(os.path.join(OUT, TABLE["zip_name"])))["schema"]
    return {c["title"]: (c["id"].replace("-", "_"), c["type"]) for c in sch if not c.get("hidden")}


def py_step(alias, comment, code_file, inputs, outs):
    in_schema = [dict(BR.f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [BR.f(n) for n in outs]
    return {"number": 0, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias, "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs}, "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": f"bl-{alias.replace('_', '-')}"[:36], "skip": False}


def add_row():
    c = cols()
    val = {"build": "#{" + prm("build") + "}", "recipe_name": "#{" + prm("recipe_name") + "}", "job_ref": "#{" + prm("job_ref") + "}",
           "run_at": "=" + prm("started_at") + ".presence || now.strftime('%Y-%m-%dT%H:%M:%S%z')", "duration_ms": "=" + prm("duration_ms") + ".to_i",
           "steps_json": "#{" + cp("steps_json") + "}"}
    for k in INTS[1:]:
        val[k] = "=" + cp(k) + ".to_i"
    params = {c[k][0]: v for k, v in val.items()}
    props = [{"control_type": "number" if c[k][1] == "integer" else "text", "extends_schema": False, "label": k, "name": c[k][0],
              "optional": k != "build", "sticky": True, "type": "integer" if c[k][1] == "integer" else "string"} for k in val]
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "add_ledger_row",
            "comment": "2 ACTION: write ONE row to data table build_ledger (one task per job)",
            "dynamicPickListSelection": {"table_id": "build_ledger"},
            "input": {"table_id": TABLE, "output_format": "field_name_to_value", "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object", "properties": props}],
            "extended_output_schema": [{"extends_schema": False, "label": "Record", "name": "record", "type": "object",
                                        "properties": [{"control_type": "text", "extends_schema": False, "label": "Record ID", "name": "Record ID", "type": "string"}]}],
            "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{v}" for v in params],
            "uuid": "bl-add-ledger-row", "skip": False}


def result(alias, vals, comment):
    props = [dict(r) for r in RESULT]
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "return_result", "as": alias, "comment": comment,
            "input": {"result": vals}, "extended_input_schema": [{"label": "Result", "name": "result", "type": "object", "properties": props}],
            "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": props}],
            "visible_config_fields": ["result"] + [f"result.{r['name']}" for r in RESULT], "uuid": f"bl-{alias.replace('_', '-')}"[:36], "skip": False}


def log_run():
    comp = py_step("compute", "1 DETERMINISTIC: count steps by role, sum real AI tokens and REVIEW tokens apart, ESTIMATE tokens avoided by workflow steps (chars/4)",
                   "compute.py", {"steps_json": "#{" + prm("steps_json") + "}"},
                   ["steps_total", "steps_workflow", "steps_ai", "steps_action", "ai_prompt_tokens", "ai_completion_tokens", "est_tokens_avoided", "review_tokens", "steps_json"])
    ok = result("return_ok", {"status": "logged", "est_tokens_avoided": "#{" + cp("est_tokens_avoided") + "}"}, "3 Return what was logged")
    err = "#{" + dp("catch", "catch_errors", "message") + "}"
    stop = {"number": 0, "keyword": "stop", "as": "stop_failed", "uuid": "bl-stop-failed", "skip": False,
            "comment": "Fail the job (do not swallow): the ledger row was not written.",
            "input": {"stop_with_error": "true", "stop_reason": "=('Build Ledger failed: ' + " + dp("catch", "catch_errors", "message") + ".to_s)[0, 900]"},
            "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "bl-catch-errors", "skip": False,
             "input": {"max_retry_count": 2, "retry_interval": 3}, "extended_input_schema": [], "extended_output_schema": [], "block": [stop]}
    tryb = {"number": 0, "keyword": "try", "as": "try_log", "uuid": "bl-try", "skip": False, "input": {},
            "comment": "Monitor the write; retry transient errors twice, then fail the job with the reason.",
            "extended_input_schema": [], "extended_output_schema": [], "block": [comp, add_row(), ok, catch]}
    seq = iter(range(1, 100))
    def renum(ss):
        for s in ss:
            s["number"] = next(seq); renum(s.get("block") or [])
    renum([tryb])
    trig = {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": T, "uuid": "bl-trigger", "skip": False,
            "input": {"parameters_schema_json": json.dumps(PARAMS), "result_schema_json": json.dumps(RESULT)}, "extended_input_schema": [],
            "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object", "properties": [dict(p) for p in PARAMS]}],
            "block": [tryb]}
    return {"name": NAME, "description":
            "Build Ledger, Log run. Every build calls this once at the end of a job (async). Python counts steps by role "
            "(WORKFLOW / AI / ACTION), sums the real AI tokens and ESTIMATES the tokens the workflow steps avoided "
            "(characters in + out / 4); one row goes to data table build_ledger. Source: ~/workato/build-ledger.",
            "version": 1, "private": True, "concurrency": 3, "code": trig,
            "config": [{"keyword": "application", "provider": "workato_recipe_function", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None}]}


def call_step(alias, values, comment):
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": alias,
            "uuid": f"bl-{alias.replace('_', '-')}"[:36], "skip": False, "comment": comment,
            "dynamicPickListSelection": {"flow_id": NAME},
            "input": {"flow_id": {"zip_name": FILE, "name": NAME, "folder": ""}, "parameters": values},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(p, extends_schema=False) for p in PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p['name']}" for p in PARAMS]}


def api_recipe():
    out = ["status", "message"]
    trig = BR.api_trigger("receive_request", [{k: v for k, v in p.items() if k != "hint"} for p in PARAMS],
                          [{"name": "accepted", "http_status_code": "202",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}],
                          "202 - Accepted")
    trig["uuid"] = "bl-api-trigger"
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    call = call_step("start_log", {p["name"]: rq(p["name"]) for p in PARAMS}, "1 ACTION: start Build Ledger | Log run async")
    call["number"] = 1
    ret = BR.api_return(2, "202", "accepted", out, {"status": "accepted", "message": "Logging to build_ledger."}, "2 Accepted")
    ret["uuid"] = "bl-api-return"
    trig["block"] = [call, ret]
    return {"name": API_NAME, "private": True, "concurrency": 3, "version": 1,
            "description": "API Platform POST /log: starts Build Ledger | Log run async and returns 202. For Bob and callers outside Workato.",
            "code": trig, "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                                     {"account_id": None, "keyword": "application", "provider": "workato_recipe_function"}]}


def api_files():
    grp = {"description": "Build Ledger: log how much of each job was AI vs workflow", "handle": "build-ledger-v1", "name": "[CMN] API | Build Ledger",
           "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"}
    ep = {"api_group_id": {"folder": "", "name": "[CMN] API | Build Ledger", "zip_name": "cmn_api_build_ledger.api_group.json"},
          "legacy": False, "method": "POST", "name": "Log run", "path": "log",
          "recipe_id": {"folder": "", "name": API_NAME, "zip_name": API_FILE}, "validate_request": False}
    return {"cmn_api_build_ledger.api_group.json": grp, "log_run.api_endpoint.json": ep}


if __name__ == "__main__":
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FILE, log_run()); w(API_FILE, api_recipe())
    for n, o in api_files().items():
        w(n, o)
    print("written", FILE, API_FILE)
