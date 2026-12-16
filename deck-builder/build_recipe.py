#!/usr/bin/env python3
"""Deck Builder (Workato, project Alf Builds), 8 Dec 2026. Planned with the Recipe Recipe
(recipe-recipe/runs/20261208-124119-deck-builder-*.json). Slides playbook: Bob sends a deck brief, Workato drafts every slide.

  Deck Builder | Draft deck (function, async worker):
      1 ACTION    Google Drive: export the Slides playbook doc as text (the doc is the rule)
      2 WORKFLOW  Python: parse the brief, cap sizes, exact slide count and layout plan, model input
      3 AI        ONE Model Gateway call: every slide as JSON (fixed layouts, notes as Alf's talk track)
      4 WORKFLOW  Python: enforce house rules (layouts, word limits, exact count, no em dashes, numbers only from sources,
                  no internal pricing or roadmap dates, never-name list, notes on every slide); split into slides_1..4
      5 ACTION    save the run row -> Build Ledger (async) -> return
      catch       mark the run failed, stop with error
  Deck Builder API (API)        POST /deck-builder-v1/start {brief_json} -> run row -> worker ASYNC -> 202 {run_id}
  Deck Builder result API (API) POST /deck-builder-v1/result {run_id} -> {status, slide_count, slides_json, error, ...}
Rendering stays in Bob's Python (render.py, Google Slides API, house palette). Client: deck.py."""
import json
import os
import sys
sys.path.insert(0, os.path.expanduser("~/workato/lib"))

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import prompts
import build_recipes as BR   # api_trigger, api_return, f

f = BR.f
DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Content")
PLAYBOOK_DOC = "1JrnH51UowW3845vm-d_7_hHGX0lG-erGnk9SeFatpxE"   # Slides playbook (Google Doc)
RUNS_FILE = "deck_runs.workato_db_table.json"
RUNS_TABLE = {"zip_name": RUNS_FILE, "name": "deck_runs", "folder": ""}
WORKER, WORKER_FILE = "[CNT] LF | Deck Builder | Draft deck", "cnt_lf_deck_builder_draft_deck.recipe.json"
API_NAME, API_FILE = "[CNT] API | Deck Builder | Start", "cnt_api_deck_builder_start.recipe.json"
RES_NAME, RESULT_FILE = "[CNT] API | Deck Builder | Result", "cnt_api_deck_builder_result.recipe.json"
GROUP_FILE = "cnt_api_deck_builder.api_group.json"
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
LEDGER = {"zip_name": "Common/cmn_rf_build_ledger_log_run.recipe.json", "name": "[CMN] RF | Build Ledger | Log run", "folder": "Common", "folder_full_path": "Home/Common"}
LEDGER_PARAMS = ["build", "recipe_name", "job_ref", "started_at", "duration_ms", "steps_json"]
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"
NOW = "=now.strftime('%Y-%m-%dT%H:%M:%SZ')"
PARAMS = [f("run_id", "Run ID", optional=False), f("run_record_id", "Run record ID", optional=False),
          f("brief_json", "Brief JSON", optional=False, hint="title, customer, audience, goal, date, presenters, slides or n_slides, never_name, sources")]
RESULT = [f("status", "Status", optional=False), f("slide_count", "Slide count"), f("error", "Error")]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


param = lambda k: dp("workato_recipe_function", "trigger", "parameters", k)
pp = lambda k: dp("py_eval", "prep_brief", "output", k)
en = lambda k: dp("py_eval", "enforce_rules", "output", k)


def schema():
    return json.load(open(os.path.join(OUT, RUNS_FILE)))["schema"]


def cols():
    return {c["title"]: c["id"].replace("-", "_") for c in schema() if not c["hidden"]}


def cols_rev():
    d = {v: k for k, v in cols().items()}
    rid = next(c for c in schema() if c["title"] == "Record ID")
    d[rid["id"].replace("-", "_")] = "record_id"
    return d


def uid(alias):
    return f"deck-{alias.replace('_', '-')}"[:36]


def py_step(alias, comment, code_file, inputs, outs):
    in_schema = [dict(f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [f(n) for n in outs]
    return {"number": 0, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias, "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs}, "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": uid(alias), "skip": False}


def update_run(alias, values, comment):
    c = cols()
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "update_record", "as": alias,
            "comment": comment, "dynamicPickListSelection": {"table_id": "deck_runs"},
            "input": {"table_id": RUNS_TABLE, "record_id": "#{" + param("run_record_id") + "}", "parameters": {c[k]: v for k, v in values.items()}},
            "extended_input_schema": [{"extends_schema": False, "label": "Update record fields with new inputs", "name": "parameters",
                                       "type": "object", "properties": [{"control_type": "text", "extends_schema": False, "label": k,
                                                                         "name": c[k], "optional": True, "sticky": True, "type": "string"} for k in values]}],
            "extended_output_schema": [], "visible_config_fields": ["table_id", "record_id", "parameters"] + [f"parameters.{c[k]}" for k in values],
            "uuid": uid(alias), "skip": False}


def export_step():
    return {"number": 0, "keyword": "action", "provider": "google_drive", "name": "export_file", "as": "export_playbook",
            "comment": "1 ACTION: Google Drive export the Slides playbook doc as plain text (the doc is the rule)",
            "input": {"fileId": PLAYBOOK_DOC, "mimeType": "text/plain"},
            "toggleCfg": {"fileId": True, "mimeType": True}, "visible_config_fields": ["fileId", "mimeType"],
            "extended_input_schema": [], "extended_output_schema": [], "uuid": uid("export_playbook"), "skip": False}


def gateway_step():
    s = json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json")))
    body = ("={'model' => '" + prompts.ROUTE + "', 'max_tokens' => " + str(prompts.PARAMS["max_tokens"]) +
            ", 'reasoning_effort' => '" + prompts.PARAMS["reasoning_effort"] + "', 'messages' => [{'role' => 'system', 'content' => '" +
            prompts.SYS + "'}, {'role' => 'user', 'content' => " + pp("user_json") + "}]}.to_json")
    s.update(number=0, **{"as": "ask_gateway"}, uuid=uid("ask_gateway"),
             comment="3 JUDGEMENT ONLY: ONE Model Gateway call drafts every slide (fixed layouts, speaker notes as Alf's talk track) as JSON")
    s["input"]["request"]["body"] = body
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway to draft the deck"
    s["input"]["response"] = {"output_type": "json"}
    return s


def ledger(alias, steps_pill):
    vals = {"build": "deck-builder", "recipe_name": WORKER, "job_ref": JOB_ID, "started_at": "", "duration_ms": "", "steps_json": steps_pill}
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": alias,
            "uuid": uid(alias), "skip": False,
            "comment": "ACTION: log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens",
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(f(p), extends_schema=False) for p in LEDGER_PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in LEDGER_PARAMS]}


def ret(alias, status, count, err):
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "return_result", "as": alias,
            "uuid": uid(alias), "skip": False, "comment": "Return the result to the caller",
            "input": {"result": {"status": status, "slide_count": count, "error": err}},
            "extended_input_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RESULT]}],
            "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RESULT]}],
            "visible_config_fields": ["result"] + [f"result.{r['name']}" for r in RESULT]}


def if_eq(alias, lhs, rhs, comment, block):
    return {"number": 0, "keyword": "if", "as": alias, "uuid": uid(alias), "skip": False, "comment": comment,
            "input": {"type": "compound", "operand": "and", "conditions": [{"operand": "equals_to", "lhs": "#{" + lhs + "}", "rhs": rhs, "uuid": uid("c-" + alias)}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": block}


def els(alias, block):
    return {"number": 0, "keyword": "else", "uuid": uid(alias), "skip": False, "input": {}, "extended_input_schema": [], "extended_output_schema": [], "block": block}


def worker():
    prep = py_step("prep_brief", "2 DETERMINISTIC: parse the brief, cap sizes, exact slide count and layout plan, build the model input", "prep.py",
                   {"brief_json": "#{" + param("brief_json") + "}", "playbook_text": "#{" + dp("google_drive", "export_playbook", "file_content") + "}"},
                   ["ok", "error", "user_json", "n_slides", "chars_in", "title"])
    enforce = py_step("enforce_rules", "4 DETERMINISTIC: house rules in code (layouts, word limits, exact count, no em dashes, numbers only from sources, no pricing or roadmap dates, never-name list, notes); split into slides_1..4",
                      "enforce.py",
                      {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "brief_json": "#{" + param("brief_json") + "}",
                       "n_slides": "#{" + pp("n_slides") + "}", "chars_in": "#{" + pp("chars_in") + "}"},
                      ["ok", "error", "slides_1", "slides_2", "slides_3", "slides_4", "slide_count", "dropped", "steps_json"])
    done_vals = {"status": "done", "title": "#{" + pp("title") + "}", "slide_count": "#{" + en("slide_count") + "}", "error": "#{" + en("error") + "}",
                 **{k: "#{" + en(k) + "}" for k in ("slides_1", "slides_2", "slides_3", "slides_4")},
                 "finished_at": NOW, "function_job_id": JOB_ID}
    drafted = if_eq("if_drafted", en("ok"), "true", "CONTROL: usable slides? (a formula)",
                    [update_run("save_done", done_vals, "5 ACTION: save the slides on the run row"),
                     ledger("ledger_done", "#{" + en("steps_json") + "}"),
                     ret("return_done", "done", "#{" + en("slide_count") + "}", "#{" + en("error") + "}"),
                     els("else-no-slides", [update_run("save_no_slides", {"status": "failed", "error": "#{" + en("error") + "}", "finished_at": NOW,
                                                                          "function_job_id": JOB_ID}, "Save the failure on the run row"),
                                            ledger("ledger_failed", "#{" + en("steps_json") + "}"),
                                            ret("return_no_slides", "failed", "0", "#{" + en("error") + "}")])])
    valid = if_eq("if_valid", pp("ok"), "true", "CONTROL: valid brief? (a formula)",
                  [gateway_step(), enforce, drafted,
                   els("else-invalid", [update_run("save_invalid", {"status": "failed", "error": "#{" + pp("error") + "}", "finished_at": NOW,
                                                                    "function_job_id": JOB_ID}, "Invalid brief: save why"),
                                        ret("return_invalid", "failed", "0", "#{" + pp("error") + "}")])])
    msg = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')}"
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": uid("catch_errors"), "skip": False,
             "input": {"max_retry_count": 1, "retry_interval": 5}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [update_run("save_error", {"status": "failed", "error": msg, "finished_at": NOW, "function_job_id": JOB_ID}, "Mark the run failed"),
                       {"number": 0, "keyword": "stop", "as": "stop_failed", "uuid": uid("stop_failed"), "skip": False, "comment": "End the job as FAILED after recording the error",
                        "input": {"stop_with_error": "true",
                                  "stop_reason": "=('Deck Builder failed: ' + _dp('{\"pill_type\": \"output\", \"provider\": \"catch\", \"line\": \"catch_errors\", \"path\": [\"message\"]}').to_s)[0, 900]"},
                        "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}]}
    tryb = {"number": 0, "keyword": "try", "uuid": uid("try"), "skip": False, "input": {}, "comment": "Monitor the whole job; on any error mark the run failed and fail the job.",
            "extended_input_schema": [], "extended_output_schema": [], "block": [export_step(), prep, valid, catch]}
    seq = iter(range(1, 200))

    def renum(ss):
        for s in ss:
            s["number"] = next(seq); renum(s.get("block") or [])
    renum([tryb])
    trig = {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": "trigger", "uuid": uid("trigger"), "skip": False,
            "input": {"parameters_schema_json": json.dumps(PARAMS), "result_schema_json": json.dumps(RESULT)}, "extended_input_schema": [],
            "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object", "properties": [dict(p) for p in PARAMS]}],
            "block": [tryb]}
    return {"name": WORKER, "version": 1, "private": True, "concurrency": 2, "code": trig,
            "description": "Deck Builder: Bob's deck brief in, every slide drafted as JSON (ONE Model Gateway call reading the Slides playbook doc), "
                           "house rules enforced in Python, saved on the deck_runs row, logged to the Build Ledger. Rendering is Bob's render.py. Source: ~/workato/deck-builder.",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"account_id": {"zip_name": "Alf's Genies/my_google_drive_account.connection.json", "name": "My Google Drive account", "folder": "Alf's Genies"}, "keyword": "application", "name": "google_drive", "provider": "google_drive", "skip_validation": False},
                       {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}]}


def rq(alias, k):
    return "#{" + dp("workato_api_platform", alias, "request", k) + "}"


def api_start():
    req = [{"name": "brief_json", "type": "string", "optional": False, "control_type": "text", "label": "Brief JSON"}]
    out = ["status", "run_id", "message"]
    trig = BR.api_trigger("receive_start", req, [{"name": "accepted", "http_status_code": "202",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}], "202 - Accepted")
    trig["uuid"] = uid("api-start-trigger")
    c = cols()
    vals = {"run_id": JOB_ID, "status": "running", "title": "Deck (title set by the worker)", "created_at": NOW}
    add = {"number": 1, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "create_run",
           "comment": "1 Create the run row: run_id = this API job id, status running",
           "dynamicPickListSelection": {"table_id": "deck_runs"},
           "input": {"table_id": RUNS_TABLE, "output_format": "field_name_to_value", "parameters": {c[k]: v for k, v in vals.items()}},
           "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object",
                                      "properties": [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True,
                                                      "sticky": True, "type": "string"} for k in vals]}],
           "extended_output_schema": [{"extends_schema": False, "label": "Record", "name": "record", "type": "object",
                                       "properties": [{"control_type": "text", "extends_schema": False, "label": "Record ID", "name": "Record ID", "type": "string"}]}],
           "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{c[k]}" for k in vals],
           "uuid": uid("api-create-run"), "skip": False}
    recid = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"workato_db_table\",\"line\":\"create_run\",\"path\":[\"record\",\"Record ID\"]}')}"
    params = {"run_id": JOB_ID, "run_record_id": recid, "brief_json": rq("receive_start", "brief_json")}
    call = {"number": 2, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": "start_worker",
            "uuid": uid("api-start-worker"), "skip": False, "comment": "2 Start the worker asynchronously (a deck takes 1 to 3 minutes, over the 30 s API limit, G04)",
            "dynamicPickListSelection": {"flow_id": WORKER},
            "input": {"flow_id": {"zip_name": WORKER_FILE, "name": WORKER, "folder": ""}, "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(p, extends_schema=False) for p in PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p['name']}" for p in PARAMS]}
    r = BR.api_return(3, "202", "accepted", out, {"status": "running", "run_id": JOB_ID,
                      "message": "Deck started. POST {\"run_id\": ...} to /deck-builder-v1/result (1 to 3 minutes)."}, "3 Accepted: return the run id at once")
    r["uuid"] = uid("api-start-return")
    trig["block"] = [add, call, r]
    return {"name": API_NAME, "private": True, "concurrency": 5, "version": 1, "code": trig,
            "description": "POST /deck-builder-v1/start {brief_json}: run row, Deck Builder | Draft deck async, 202 {run_id}.",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None}]}


def api_result():
    req = [{"name": "run_id", "type": "string", "optional": False, "control_type": "text", "label": "Run ID"}]
    out = ["status", "run_id", "title", "slide_count", "slides_json", "error", "created_at", "finished_at"]
    trig = BR.api_trigger("receive_result", req, [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}], "200 - OK")
    trig["uuid"] = uid("api-result-trigger")
    props = [{"control_type": "text", "label": c["title"], "name": c["id"].replace("-", "_"), "type": "string", "optional": True}
             for c in schema() if c["title"] not in ("Created time", "Last modified time")]
    read = {"number": 1, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": "find_run",
            "comment": "1 Read the run rows (filter in Python, G05)", "dynamicPickListSelection": {"table_id": "deck_runs"}, "input": {"table_id": RUNS_TABLE},
            "extended_input_schema": [], "extended_output_schema": [{"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": uid("api-find-run"), "skip": False}
    pick = py_step("pick_run", "2 DETERMINISTIC: this run's row; join slides_1..4 back into slides_json", "pick_run.py",
                   {"records_json": "=" + dp("workato_db_table", "find_run", "records") + ".to_json",
                    "cols_json": json.dumps(cols_rev()), "run_id": rq("receive_result", "run_id")},
                   ["record_id", "status", "run_id", "title", "slide_count", "slides_json", "error", "created_at", "finished_at", "function_job_id"])
    pick["number"] = 2
    r = BR.api_return(3, "200", "ok", out, {k: "#{" + dp("py_eval", "pick_run", "output", k) + "}" for k in out}, "3 Return the run")
    r["uuid"] = uid("api-result-return")
    trig["block"] = [read, pick, r]
    return {"name": RES_NAME, "private": True, "concurrency": 5, "version": 1, "code": trig,
            "description": "POST /deck-builder-v1/result {run_id}: status running | done | failed | not_found, slide_count, slides_json, error.",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False}]}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(AIF.wrap(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(WORKER_FILE, worker()); w(API_FILE, api_start()); w(RESULT_FILE, api_result())
    grp = {"folder": "", "name": "[CNT] API | Deck Builder", "zip_name": GROUP_FILE}
    w(GROUP_FILE, {"description": "Bob: deck builder (start, result)", "handle": "deck-builder-v1", "name": "[CNT] API | Deck Builder",
                   "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    for name, path, rname, rfile in (("Start deck", "start", API_NAME, API_FILE), ("Deck result", "result", RES_NAME, RESULT_FILE)):
        # file name = snake_case of the server endpoint name (G30)
        w(name.lower().replace(" ", "_") + ".api_endpoint.json",
          {"api_group_id": grp, "legacy": False, "method": "POST", "name": name, "path": path,
           "recipe_id": {"folder": "", "name": rname, "zip_name": rfile}, "validate_request": False})
    print("written", WORKER_FILE, API_FILE, RESULT_FILE)
