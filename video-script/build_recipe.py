#!/usr/bin/env python3
"""Video script (Workato, project Alf Builds): a STAGED recipe (house rule H06). Planned with the Recipe Recipe
. Bob calls a stage, asks Alfred on Telegram, calls the next stage.

  video_script_stage (function)        stage script | revise | post: read run row -> Python builds the ONE gateway request
                                       -> Model Gateway -> Python checks + markdown -> save on the run row -> return
  video_script_api (API)               POST /video/start {context_json, input_text}  -> run row -> stage script ASYNC -> 202 {run_id}
  video_script_next_api (API)          POST /video/next {run_id, stage, input_text}  -> stage revise|post ASYNC -> 202
  video_script_result_api (API)        POST /video/result {run_id} -> status needs_input | done | running | failed, script, post, questions

Re-run this script, lint, dry-run, push. Prompts: py/prepare.py; checks: py/check.py."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import build_recipes as BR   # api_trigger, api_return, f
sys.path.insert(0, os.path.expanduser("~/workato/lib"))
import ledger

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Content")
f = BR.f
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
RUNS_FILE = "video_runs.workato_db_table.json"
RUNS_TABLE = {"zip_name": RUNS_FILE, "name": "video_runs", "folder": ""}
STAGE, STAGE_FILE = "[CNT] LF | Video script | Stage", "cnt_lf_video_script_stage.recipe.json"
API_FILE, NEXT_FILE, RESULT_FILE = "cnt_api_video_script_start.recipe.json", "cnt_api_video_script_next.recipe.json", "cnt_api_video_script_result.recipe.json"
GROUP_FILE = "cnt_api_video_script.api_group.json"
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"
PARAMS = [f("run_id", "Run ID", optional=False), f("stage", "Stage", optional=False, hint="script | revise | post | proof"),
          f("input_text", "Input text", hint="script: Plaud excerpts; revise: Alfred's notes; post: final-cut transcript"),
          f("context_json", "Context JSON", hint="script stage only: {topic, scope, story, ui_labels[], stills[], target_seconds}"),
          f("run_record_id", "Run record ID", optional=False)]
RESULT = [f("status", "Status", optional=False), f("stage", "Stage"), f("script_md", "Script"), f("post_text", "Post"),
          f("questions", "Questions"), f("checks", "Checks")]
OUT_COLS = ["status", "run_id", "stage", "topic", "script_md", "post_text", "questions", "checks", "error", "versions_json", "function_job_id"]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


def param(name):
    return dp("workato_recipe_function", "trigger", "parameters", name)


def schema():
    return json.load(open(os.path.join(OUT, RUNS_FILE)))["schema"]


def cols():                       # visible: name -> column pill name
    return {c["title"]: c["id"].replace("-", "_") for c in schema() if not c["hidden"]}


def cols_rev(with_record_id=False):   # column pill name -> name
    d = {v: k for k, v in cols().items()}
    if with_record_id:
        rid = next(c for c in schema() if c["title"] == "Record ID")
        d[rid["id"].replace("-", "_")] = "record_id"
    return d


def records_step(num, alias, comment, uid):
    props = [{"control_type": "text", "label": c["title"], "name": c["id"].replace("-", "_"), "type": "string", "optional": True}
             for c in schema() if c["title"] not in ("Created time", "Last modified time")]
    return {"number": num, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": alias,
            "comment": comment, "dynamicPickListSelection": {"table_id": "video_runs"}, "input": {"table_id": RUNS_TABLE, "limit": "1000"},
            "extended_input_schema": [{"control_type": "integer", "label": "Limit", "name": "limit", "type": "integer", "optional": True}], "extended_output_schema": [
                {"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": uid, "skip": False}


def py_step(num, alias, comment, code_file, inputs, outs):
    in_schema = [dict(f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [f(n) for n in outs]
    return {"number": num, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias,
            "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read().replace("__CAPTION_EXAMPLES__", json.dumps(json.load(open(os.path.join(HERE, "caption_examples.json"))), ensure_ascii=False)),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs},
                      "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": f"vs-{alias.replace('_', '-')}"[:36], "skip": False}


def update_run(num, alias, record_id, values, comment):
    c = cols()
    return {"number": num, "keyword": "action", "provider": "workato_db_table", "name": "update_record", "as": alias,
            "comment": comment, "dynamicPickListSelection": {"table_id": "video_runs"},
            "input": {"table_id": RUNS_TABLE, "record_id": record_id, "parameters": {c[k]: v for k, v in values.items()}},
            "extended_input_schema": [{"extends_schema": False, "label": "Update record fields with new inputs", "name": "parameters",
                                       "type": "object", "properties": [{"control_type": "text", "extends_schema": False, "label": k,
                                                                         "name": c[k], "optional": True, "sticky": True, "type": "string"}
                                                                        for k in values]}],
            "extended_output_schema": [],
            "visible_config_fields": ["table_id", "record_id", "parameters"] + [f"parameters.{c[k]}" for k in values],
            "uuid": f"vs-{alias.replace('_', '-')}"[:36], "skip": False}


def stop(num, alias, reason_formula, comment):
    return {"number": num, "keyword": "stop", "as": alias, "uuid": f"vs-{alias.replace('_', '-')}"[:36], "skip": False,
            "comment": comment, "input": {"stop_with_error": "true", "stop_reason": reason_formula},
            "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}


# ------------------------------------------------------------------ stage function
def gateway_step(num):
    ref = json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json")))   # stable copy: wk pull renamed the AGW reference file (7 Dec)
    s = json.loads(json.dumps(ref))
    s.update(number=num, **{"as": "ask_gateway"}, uuid="vs-ask-gateway",
             comment="3 JUDGEMENT ONLY: one Model Gateway call for this stage (script, revise or post), JSON out")
    s["input"]["request"]["body"] = "=" + dp("py_eval", "prepare_request", "output", "request_json")
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway for this stage"
    s["input"]["response"] = {"output_type": "json"}
    s["input"]["disable_retries"] = "false"
    return s


def stage_recipe():
    rid = "#{" + param("run_record_id") + "}"
    pr = lambda k: "#{" + dp("py_eval", "prepare_request", "output", k) + "}"
    ck = lambda k: "#{" + dp("py_eval", "check_stage", "output", k) + "}"
    steps = [
        records_step(0, "read_runs", "1 STATE: read video_runs (the run row holds the context and the current script)", "vs-read-runs"),
        py_step(0, "prepare_request", "2 DETERMINISTIC: load the run state and build the ONE gateway request for this stage",
                "prepare.py", {"records_json": "=" + dp("workato_db_table", "read_runs", "records") + ".to_json",
                               "cols_json": json.dumps(cols_rev()), "run_id": "#{" + param("run_id") + "}",
                               "stage": "#{" + param("stage") + "}", "input_text": "#{" + param("input_text") + "}",
                               "context_json": "#{" + param("context_json") + "}"},
                ["request_json", "stage", "context_json", "prev_versions_json", "transcript", "topic"]),
        gateway_step(0),
        py_step(0, "check_stage", "4 DETERMINISTIC: parse, fix dashes, check UI labels / trailer lines / money / length / numbers, render markdown",
                "check.py", {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "stage": pr("stage"),
                             "context_json": pr("context_json"), "prev_versions_json": pr("prev_versions_json"),
                             "transcript": pr("transcript")},
                ["status", "script_md", "script_json", "versions_json", "post_text", "questions", "checks", "model", "tokens"]),
    ]
    bad = {"number": 0, "keyword": "if", "as": "if_stage_failed", "uuid": "vs-if-stage-failed", "skip": False,
           "comment": "5 DETERMINISTIC gate: the answer did not parse or had no beats",
           "input": {"type": "compound", "operand": "and", "conditions": [
               {"operand": "equals_to", "lhs": ck("status"), "rhs": "failed", "uuid": "vs-cond-stage-failed"}]},
           "extended_input_schema": [], "extended_output_schema": [],
           "block": [update_run(0, "save_bad_stage", rid, {"status": "failed", "checks": ck("checks"), "error": "Stage output failed the checks",
                                                          "function_job_id": JOB_ID}, "Mark the run failed with the reasons"),
                     stop(0, "stop_bad_stage", "=('Stage failed the checks: ' + " + dp("py_eval", "check_stage", "output", "checks") + ".to_s)[0, 900]",
                          "Fail the job")]}
    save_vals = {"status": ck("status"), "stage": pr("stage"), "topic": pr("topic"), "context_json": pr("context_json"),
                 "questions": ck("questions"), "checks": ck("checks"), "error": "", "function_job_id": JOB_ID}
    save_script = update_run(0, "save_script", rid, dict(save_vals, script_md=ck("script_md"), script_json=ck("script_json"),
                                                         versions_json=ck("versions_json")),
                             "6 Save the script version on the run row")
    save_post = update_run(0, "save_post", rid, dict(save_vals, post_text=ck("post_text")), "6 Save the post copy on the run row")
    branch = {"number": 0, "keyword": "if", "as": "if_post_stage", "uuid": "vs-if-post-stage", "skip": False,
              "comment": "6 Save: the post stage writes post_text only; script stages write the script and its version history",
              "input": {"type": "compound", "operand": "or", "conditions": [
                  {"operand": "equals_to", "lhs": pr("stage"), "rhs": "post", "uuid": "vs-cond-post"},
                  {"operand": "equals_to", "lhs": pr("stage"), "rhs": "proof", "uuid": "vs-cond-proof"}]},
              "extended_input_schema": [], "extended_output_schema": [], "block": [save_post]}
    branch_else = {"number": 0, "keyword": "else", "uuid": "vs-else-script", "skip": False, "input": {},
                   "extended_input_schema": [], "extended_output_schema": [], "block": [save_script]}
    branch["block"].append(branch_else)
    ret = {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "return_result", "as": "return_stage",
           "comment": "7 Return the stage output and what Bob must ask Alfred",
           "input": {"result": {"status": ck("status"), "stage": pr("stage"), "script_md": ck("script_md"), "post_text": ck("post_text"),
                                "questions": ck("questions"), "checks": ck("checks")}},
           "extended_input_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RESULT]}],
           "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RESULT]}],
           "visible_config_fields": ["result"] + [f"result.{r['name']}" for r in RESULT], "uuid": "vs-return-stage", "skip": False}
    lsteps = py_step(0, "ledger_steps", "DETERMINISTIC: list the steps, real AI tokens and chars for the Build Ledger", "ledger_steps.py",
                     {"stage": pr("stage"), "input_text": "#{" + param("input_text") + "}", "context_json": pr("context_json"),
                      "prev_versions_json": pr("prev_versions_json"), "transcript": pr("transcript"), "request_json": pr("request_json"),
                      "script_json": ck("script_json"), "post_text": ck("post_text"), "script_md": ck("script_md"),
                      "questions": ck("questions"), "checks": ck("checks"), "tokens": ck("tokens")}, ["steps_json"])
    lg = ledger.ledger_step("video-script", STAGE, "#{" + dp("py_eval", "ledger_steps", "output", "steps_json") + "}", "vs-log-to-ledger",
                            "ACTION: log this stage to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens")
    msg = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')}"
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "vs-catch-errors", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [update_run(0, "save_failure", rid, {"status": "failed", "error": msg, "function_job_id": JOB_ID}, "Mark the run failed"),
                       stop(0, "stop_failed", "=('Video script stage failed: ' + _dp('{\"pill_type\": \"output\", \"provider\": \"catch\", \"line\": \"catch_errors\", \"path\": [\"message\"]}').to_s)[0, 900]",
                            "End the job as FAILED after recording the error")]}
    tryb = {"number": 1, "keyword": "try", "uuid": "vs-try-pipeline", "skip": False, "input": {},
            "comment": "Monitor the stage; on any error mark the run failed and fail the job.",
            "extended_input_schema": [], "extended_output_schema": [], "block": steps + [bad, branch, lsteps, lg, ret, catch]}
    seq = iter(range(1, 200))

    def renum(ss):
        for s in ss:
            s["number"] = next(seq)
            renum(s.get("block") or [])
    renum([tryb])
    trig = {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": "trigger",
            "uuid": "vs-trigger", "skip": False,
            "input": {"parameters_schema_json": json.dumps(PARAMS), "result_schema_json": json.dumps(RESULT)},
            "extended_input_schema": [],
            "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object", "properties": [dict(p) for p in PARAMS]}],
            "block": [tryb]}
    return {"name": STAGE, "description":
            "Staged video script (house rule H06): stage script | revise | post. Python builds ONE Model Gateway request per stage from the "
            "run row; Python checks (no em-dashes, no trailer lines, only real UI labels, no money on dashboard beats, length vs target, "
            "post numbers only from the transcript). Bob asks Alfred between stages. Source: ~/workato/video-script.",
            "version": 1, "private": True, "concurrency": 2, "code": trig,
            "config": [{"keyword": "application", "provider": "workato_recipe_function", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False},
                       {"keyword": "application", "provider": "rest", "skip_validation": False, "account_id": GW_CONN}]}


# ------------------------------------------------------------------ API recipes
def rq(alias, k):
    return "#{" + dp("workato_api_platform", alias, "request", k) + "}"


def call_stage(num, alias, params, comment):
    return {"number": num, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async",
            "as": alias, "uuid": f"vs-{alias.replace('_', '-')}"[:36], "skip": False, "comment": comment,
            "dynamicPickListSelection": {"flow_id": STAGE},
            "input": {"flow_id": {"zip_name": STAGE_FILE, "name": STAGE, "folder": ""}, "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(p, extends_schema=False) for p in PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p['name']}" for p in PARAMS]}


def accepted(fields):
    return [{"name": "accepted", "http_status_code": "202",
             "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in fields])}]


def api_start():
    req = [{"name": "context_json", "type": "string", "optional": False, "control_type": "text", "label": "Context JSON"},
           {"name": "input_text", "type": "string", "optional": True, "control_type": "text", "label": "Plaud excerpts"},
           {"name": "topic", "type": "string", "optional": True, "control_type": "text", "label": "Topic"}]
    out = ["status", "run_id", "message"]
    trig = BR.api_trigger("receive_start", req, accepted(out), "202 - Accepted")
    trig["uuid"] = "vs-api-start-trigger"
    c = cols()
    add = {"number": 1, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "create_run",
           "comment": "1 Create the run row: run_id = this API job id, stage script, status running",
           "dynamicPickListSelection": {"table_id": "video_runs"},
           "input": {"table_id": RUNS_TABLE, "output_format": "field_name_to_value",
                     "parameters": {c["run_id"]: JOB_ID, c["status"]: "running", c["stage"]: "script",
                                    c["topic"]: rq("receive_start", "topic"), c["context_json"]: rq("receive_start", "context_json")}},
           "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object",
                                      "properties": [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True,
                                                      "sticky": True, "type": "string"} for k in ("run_id", "status", "stage", "topic", "context_json")]}],
           "extended_output_schema": [{"extends_schema": False, "label": "Record", "name": "record", "type": "object",
                                       "properties": [{"control_type": "text", "extends_schema": False, "label": "Record ID", "name": "Record ID", "type": "string"}]}],
           "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{c[k]}" for k in ("run_id", "status", "stage", "topic", "context_json")],
           "uuid": "vs-api-create-run", "skip": False}
    recid = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"workato_db_table\",\"line\":\"create_run\",\"path\":[\"record\",\"Record ID\"]}')}"
    call = call_stage(2, "start_script", {"run_id": JOB_ID, "stage": "script", "input_text": rq("receive_start", "input_text"),
                                          "context_json": rq("receive_start", "context_json"), "run_record_id": recid},
                      "2 Start stage script asynchronously")
    ret = BR.api_return(3, "202", "accepted", out, {"status": "running", "run_id": JOB_ID,
                        "message": "Stage script started. POST {\"run_id\": ...} to /video/result (about 1 minute)."},
                        "3 Accepted: return the run id at once")
    ret["uuid"] = "vs-api-start-return"
    trig["block"] = [add, call, ret]
    return {"name": "[CNT] API | Video script | Start", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /video/start {context_json, input_text, topic}: new video_runs row, stage script async, 202 {run_id}.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None}]}


def api_next():
    req = [{"name": "run_id", "type": "string", "optional": False, "control_type": "text", "label": "Run ID"},
           {"name": "stage", "type": "string", "optional": False, "control_type": "text", "label": "Stage (revise | post)"},
           {"name": "input_text", "type": "string", "optional": False, "control_type": "text", "label": "Input text"}]
    out = ["status", "run_id", "message"]
    trig = BR.api_trigger("receive_next", req, accepted(out), "202 - Accepted")
    trig["uuid"] = "vs-api-next-trigger"
    read = records_step(1, "find_run", "1 Read the run rows (filter in Python, G05)", "vs-api-next-find")
    pick = py_step(2, "pick_run", "2 DETERMINISTIC: find this run's row and record id", "pick_run.py",
                   {"records_json": "=" + dp("workato_db_table", "find_run", "records") + ".to_json",
                    "cols_json": json.dumps(cols_rev(True)), "run_id": rq("receive_next", "run_id")},
                   ["record_id", "status", "run_id", "stage", "topic", "script_md", "post_text", "questions", "checks", "error",
                    "versions_json", "function_job_id"])
    p = lambda k: "#{" + dp("py_eval", "pick_run", "output", k) + "}"
    mark = update_run(4, "mark_running", p("record_id"), {"status": "running", "stage": rq("receive_next", "stage")},
                      "3 Mark the run running for this stage")
    call = call_stage(5, "start_stage", {"run_id": rq("receive_next", "run_id"), "stage": rq("receive_next", "stage"),
                                         "input_text": rq("receive_next", "input_text"), "context_json": "",
                                         "run_record_id": p("record_id")}, "4 Start the stage asynchronously")
    ok = BR.api_return(6, "202", "accepted", out, {"status": "running", "run_id": rq("receive_next", "run_id"),
                       "message": "Stage started. POST {\"run_id\": ...} to /video/result."}, "5 Accepted")
    ok["uuid"] = "vs-api-next-return"
    gate = {"number": 3, "keyword": "if", "as": "if_found", "uuid": "vs-if-found", "skip": False,
            "comment": "Only start a stage for a known run that is not already running",
            "input": {"type": "compound", "operand": "and", "conditions": [
                {"operand": "not_equals_to", "lhs": p("status"), "rhs": "not_found", "uuid": "vs-cond-found"},
                {"operand": "not_equals_to", "lhs": p("status"), "rhs": "running", "uuid": "vs-cond-not-running"}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": [mark, call, ok]}
    nf = BR.api_return(8, "202", "accepted", out, {"status": "=" + dp("py_eval", "pick_run", "output", "status") + " == 'running' ? 'busy' : 'not_found'",
                       "run_id": rq("receive_next", "run_id"),
                       "message": "Not started: run not found, or a stage is still running."}, "Not started")
    nf["uuid"], nf["as"] = "vs-api-next-notfound", "return_not_started"   # aliases must be unique per recipe
    els = {"number": 7, "keyword": "else", "uuid": "vs-else-not-found", "skip": False, "input": {},
           "extended_input_schema": [], "extended_output_schema": [], "block": [nf]}
    gate["block"].append(els)
    trig["block"] = [read, pick, gate]
    return {"name": "[CNT] API | Video script | Next", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /video/next {run_id, stage: revise|post|proof, input_text}: starts the next stage async, 202.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False}]}


def api_result():
    req = [{"name": "run_id", "type": "string", "optional": False, "control_type": "text", "label": "Run ID"}]
    out = ["status", "run_id", "stage", "topic", "script_md", "post_text", "questions", "checks", "error", "versions_json"]
    trig = BR.api_trigger("receive_result", req, [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}], "200 - OK")
    trig["uuid"] = "vs-api-result-trigger"
    read = records_step(1, "find_run", "1 Read the run rows (filter in Python, G05)", "vs-api-result-find")
    pick = py_step(2, "pick_run", "2 DETERMINISTIC: this run's row (versions_json = number of script versions)", "pick_run.py",
                   {"records_json": "=" + dp("workato_db_table", "find_run", "records") + ".to_json",
                    "cols_json": json.dumps(cols_rev(True)), "run_id": rq("receive_result", "run_id")},
                   ["record_id", "status", "run_id", "stage", "topic", "script_md", "post_text", "questions", "checks", "error",
                    "versions_json", "function_job_id"])
    ret = BR.api_return(3, "200", "ok", out, {k: "#{" + dp("py_eval", "pick_run", "output", k) + "}" for k in out}, "3 Return the run")
    ret["uuid"] = "vs-api-result-return"
    trig["block"] = [read, pick, ret]
    return {"name": "[CNT] API | Video script | Result", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /video/result {run_id}: status needs_input | done | running | failed, plus script, post, questions, checks.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False}]}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(AIF.wrap(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(STAGE_FILE, stage_recipe())
    w(API_FILE, api_start())
    w(NEXT_FILE, api_next())
    w(RESULT_FILE, api_result())
    grp = {"folder": "", "name": "[CNT] API | Video script", "zip_name": GROUP_FILE}
    w(GROUP_FILE, {"description": "Bob: staged video script (script, revise, post)", "handle": "video-script-v1",
                   "name": "[CNT] API | Video script", "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    for name, path, rname, rfile in (("Start video script", "video/start", "[CNT] API | Video script | Start", API_FILE),
                                     ("Next video stage", "video/next", "[CNT] API | Video script | Next", NEXT_FILE),
                                     ("Video script result", "video/result", "[CNT] API | Video script | Result", RESULT_FILE)):
        w(name.lower().replace(" ", "_") + ".api_endpoint.json",   # server name (G30)
          {"api_group_id": grp, "legacy": False, "method": "POST", "name": name, "path": path,
           "recipe_id": {"folder": "", "name": rname, "zip_name": rfile}, "validate_request": False})
    print("wrote", OUT)
