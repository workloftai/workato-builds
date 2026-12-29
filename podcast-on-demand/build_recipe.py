#!/usr/bin/env python3
"""Podcast on demand (Workato, project Alf Builds), 7 Dec 2026. Planned with the Recipe Recipe (blueprint-2026-12-07.md).
Every podcast Bob makes for Alf is now a Workato job (Gemini Notebook only, no TTS fallback).

  podcast_radar_research_to_podcast (function, renamed "[CNT] LF | Podcast on demand | Make episode"):
      1 ACTION   POST /podcast to the render service (no wait): Gemini Notebook starts the episode
      2-3        variables: pod_status, deadline (now + 30 min)
      4 repeat   GET /podcast/<id>?wait_s=110 (long-poll under the HTTP timeout) -> update pod_status, until done/failed/deadline
      5 if done  save the run row (done, mp3_url) -> email Alf the link -> Build Ledger -> return
        else     save the run row (failed, error) -> email Alf the reason -> Build Ledger -> return
      catch      save the run row failed -> stop with error
  podcast_api (API)         POST /podcast/start {title, focus, format, source_text} -> run row -> worker ASYNC -> 202 {run_id}
  podcast_result_api (API)  POST /podcast/result {run_id} -> {status, mp3_url, error, ...}

Re-run this script, wk lint, push --dry-run, push. Bob's client: pod.py. Old radar builder: build_recipe_v1_radar.py.bak."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import build_recipes as BR   # api_trigger, api_return, f

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Content")
REF = json.load(open(os.path.join(DEV, "Animate story POC", "render.recipe.json")))
f = BR.f
RUNS_FILE = "podcast_runs.workato_db_table.json"
RUNS_TABLE = {"zip_name": RUNS_FILE, "name": "podcast_runs", "folder": ""}
WORKER, WORKER_FILE = "[CNT] LF | Podcast on demand | Make episode", "cnt_lf_podcast_on_demand_make_episode.recipe.json"
API_FILE, RESULT_FILE, GROUP_FILE = "cnt_api_podcast_on_demand_start.recipe.json", "cnt_api_podcast_on_demand_result.recipe.json", "cnt_api_podcast.api_group.json"
RS_CONN = {"folder": "Animate story POC", "name": "Render service", "zip_name": "Animate story POC/render_service.connection.json"}
GMAIL_CONN = {"folder": "New project", "name": "My Gmail account", "zip_name": "New project/my_gmail_account.connection.json"}
LEDGER = {"zip_name": "Common/cmn_rf_build_ledger_log_run.recipe.json", "name": "[CMN] RF | Build Ledger | Log run", "folder": "Common", "folder_full_path": "Home/Common"}
LEDGER_PARAMS = ["build", "recipe_name", "job_ref", "started_at", "duration_ms", "steps_json"]
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"
PARAMS = [f("run_id", "Run ID", optional=False), f("run_record_id", "Run record ID", optional=False),
          f("title", "Title"), f("focus", "Focus", hint="Steer for the hosts"),
          f("format", "Format", hint="deep_dive (default), brief, critique or debate"),
          f("source_text", "Source text", optional=False, hint="Plain-English source doc (public facts only: it goes to a personal Google account)"),
          f("email_to", "Email to", hint="Default you@example.com")]
RESULT = [f("status", "Status", optional=False), f("mp3_url", "MP3 URL"), f("podcast_id", "Podcast ID"), f("error", "Error")]
POD_SCHEMA = json.dumps([{"name": k, "type": "string", "optional": True, "control_type": "text"}
                         for k in ("podcast_id", "status", "engine", "title", "notebook_id", "mp3_url", "error")] +
                        [{"name": "duration_s", "type": "integer", "optional": True, "control_type": "integer"}])


def pod_eos():
    props = [{"control_type": "text", "extends_schema": False, "label": k.replace("_", " ").capitalize(), "name": k, "optional": True, "type": "string"}
             for k in ("podcast_id", "status", "engine", "title", "notebook_id", "mp3_url", "error")]
    props.append({"control_type": "integer", "extends_schema": False, "label": "Duration s", "name": "duration_s", "optional": True,
                  "parse_output": "integer_conversion", "type": "integer"})
    return [{"extends_schema": False, "label": "Headers", "name": "headers", "type": "object"},
            {"extends_schema": False, "label": "Response", "name": "response", "properties": props, "type": "object"}]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


def param(name):
    return dp("workato_recipe_function", "trigger", "parameters", name)


def find(blocks, alias):
    for s in blocks:
        if s.get("as") == alias:
            return s
        x = find(s.get("block") or [], alias)
        if x:
            return x


def ref(alias):
    s = copy.deepcopy(find([REF["code"]], alias))
    s.pop("block", None)
    return s


def schema():
    return json.load(open(os.path.join(OUT, RUNS_FILE)))["schema"]


def cols():
    return {c["title"]: c["id"].replace("-", "_") for c in schema() if not c["hidden"]}


def cols_rev(with_record_id=False):
    d = {v: k for k, v in cols().items()}
    if with_record_id:
        rid = next(c for c in schema() if c["title"] == "Record ID")
        d[rid["id"].replace("-", "_")] = "record_id"
    return d


def update_run(alias, record_id, values, comment):
    c = cols()
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "update_record", "as": alias,
            "comment": comment, "dynamicPickListSelection": {"table_id": "podcast_runs"},
            "input": {"table_id": RUNS_TABLE, "record_id": record_id, "parameters": {c[k]: v for k, v in values.items()}},
            "extended_input_schema": [{"extends_schema": False, "label": "Update record fields with new inputs", "name": "parameters",
                                       "type": "object", "properties": [{"control_type": "text", "extends_schema": False, "label": k,
                                                                         "name": c[k], "optional": True, "sticky": True, "type": "string"}
                                                                        for k in values]}],
            "extended_output_schema": [], "visible_config_fields": ["table_id", "record_id", "parameters"] + [f"parameters.{c[k]}" for k in values],
            "uuid": f"pod-{alias.replace('_', '-')}"[:36], "skip": False}


def stop(alias, reason, comment):
    return {"number": 0, "keyword": "stop", "as": alias, "uuid": f"pod-{alias.replace('_', '-')}"[:36], "skip": False, "comment": comment,
            "input": {"stop_with_error": "true", "stop_reason": reason}, "extended_input_schema": [], "extended_output_schema": [],
            "visible_config_fields": ["stop_with_error", "stop_reason"]}


# ------------------------------------------------------------------ worker
def start_step():
    s = ref("make_request_v2_6d7d")
    s.update(**{"as": "start_podcast"}, uuid="pod-start-podcast",
             comment="1 ACTION: render service POST /podcast (no wait). Gemini Notebook only: makes the notebook, adds the source doc, starts the Audio Overview. Retries off so a timeout never makes a second notebook.")
    inp = s["input"]
    inp.pop("completion_threshold_seconds", None)
    inp["disable_retries"] = "true"
    inp["request_name"] = "Start Gemini Notebook podcast"
    inp["request"] = {"method": "POST", "url": "/podcast", "content_type": "json",
                      "request_body_schema": json.dumps([{"name": k, "type": "string", "optional": True, "control_type": "text"}
                                                         for k in ("title", "research_text", "focus", "format", "length", "engine")]),
                      "body": {"title": "=" + param("title") + ".presence || 'Podcast ' + now.strftime('%d %b %Y')",
                               "research_text": "#{" + param("source_text") + "}",
                               "focus": "#{" + param("focus") + "}",
                               "format": "=" + param("format") + ".presence || 'deep_dive'",
                               "length": "default", "engine": "notebook"}}
    inp["response"] = {"output_type": "json", "response_schema": POD_SCHEMA}
    s["extended_output_schema"] = pod_eos()
    for e in s["extended_input_schema"]:
        for prop in e.get("properties", []):
            if e["name"] == "request" and prop.get("name") == "body":
                prop["properties"] = [{"control_type": "text", "extends_schema": False, "label": k.replace("_", " ").capitalize(), "name": k,
                                       "optional": True, "sticky": False, "type": "string"}
                                      for k in ("title", "research_text", "focus", "format", "length", "engine")]
    s["extended_input_schema"] = [e for e in s["extended_input_schema"] if e["name"] not in ("completion_threshold_seconds", "wait_for_response")]
    return s


def declare_status():
    s = ref("declare_variable_b436")
    s.update(**{"as": "declare_pod_status"}, uuid="pod-declare-status", comment="2 WORKFLOW: pod_status = the status the start call returned (queued)")
    s["input"]["variables"]["data"] = {"render_status": "#{" + dp("rest", "start_podcast", "response", "status") + "}"}
    return s


def declare_deadline():
    s = ref("declare_variable_b529")
    s.update(**{"as": "declare_deadline"}, uuid="pod-declare-deadline", comment="3 WORKFLOW: poll deadline = now + 30 minutes (epoch seconds)")
    s["input"]["value"] = "=now.to_i + 1800"
    return s


def poll_step():
    s = ref("make_request_v2_eec4")
    s.update(**{"as": "poll_podcast"}, uuid="pod-poll-podcast",
             comment="4a ACTION: long-poll GET /podcast/<id>?wait_s=110 (the service holds the request until done/failed or 110 s, under the HTTP timeout)")
    s["input"]["request"] = {"method": "GET", "url": "/podcast/#{" + dp("rest", "start_podcast", "response", "podcast_id") + "}?wait_s=110"}
    s["input"]["request_name"] = "Wait for the podcast"
    s["input"]["response"] = {"output_type": "json", "response_schema": POD_SCHEMA}
    s["extended_output_schema"] = pod_eos()
    return s


def update_status():
    s = ref("update_variables_67e1")
    s.update(**{"as": "update_pod_status"}, uuid="pod-update-status", comment="4b WORKFLOW: store the latest status for the loop condition")
    s["input"]["name"] = "pod-declare-status:declare_pod_status:render_status"
    s["input"]["render_status"] = "#{" + dp("rest", "poll_podcast", "response", "status") + "}"
    return s


def loop():
    rep = ref("repeat_bb14")
    rep.update(**{"as": "repeat_poll"}, uuid="pod-repeat-poll", comment="4 CONTROL: repeat the long-poll until done, failed or past the deadline")
    wc = ref("while_condition_2bfe")
    var = "#{" + dp("workato_variable", "declare_pod_status", "render_status") + "}"
    wc.update(**{"as": "while_not_finished"}, uuid="pod-while-not-finished")
    wc["input"]["conditions"] = [
        {"lhs": var, "operand": "not_equals_to", "rhs": "done"},
        {"lhs": var, "operand": "not_equals_to", "rhs": "failed"},
        {"lhs": "=now.to_i", "operand": "less_than", "rhs": "=" + dp("workato_variable", "declare_deadline", "value") + ".to_i"}]
    rep["block"] = [poll_step(), update_status(), wc]
    return rep


def ledger(alias, outcome):
    steps = ("=[{'n'=>1,'name'=>'Start Gemini Notebook podcast','role'=>'ACTION'},"
             "{'n'=>2,'name'=>'Track status and deadline','role'=>'WORKFLOW','chars_in'=>40,'chars_out'=>20},"
             "{'n'=>3,'name'=>'Long-poll until finished','role'=>'ACTION'},"
             "{'n'=>4,'name'=>'Decide done or failed','role'=>'WORKFLOW','chars_in'=>" + "(" + dp("rest", "poll_podcast", "response", "status") + ".to_s.length + 40)" +
             ",'chars_out'=>10},"
             "{'n'=>5,'name'=>'Save the run row','role'=>'ACTION'},"
             "{'n'=>6,'name'=>'Write and send the email','role'=>'ACTION'}].to_json")
    vals = {"build": "podcast-on-demand", "recipe_name": WORKER, "job_ref": JOB_ID,
            "started_at": "",
            "duration_ms": "=((now.to_i - (" + dp("workato_variable", "declare_deadline", "value") + ".to_i - 1800)) * 1000).to_s",
            "steps_json": steps}
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": alias,
            "uuid": f"pod-{alias.replace('_', '-')}"[:36], "skip": False,
            "comment": f"ACTION: log this job ({outcome}) to the Build Ledger (async, one task): which steps were WORKFLOW or ACTION. No AI tokens: Gemini Notebook does the generation as an outside service.",
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(f(p), extends_schema=False) for p in LEDGER_PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in LEDGER_PARAMS]}


def email(alias, ok):
    P = lambda k: dp("rest", "poll_podcast", "response", k)
    if ok:
        subj = "='Your podcast is ready: ' + " + P("title") + ".to_s"
        body = ("='Your episode is ready (' + (" + P("duration_s") + ".to_i / 60).to_s + ' min).\n\nListen: ' + " + P("mp3_url") +
                ".to_s + '\n\nMade by Workato (Podcast on demand) with Gemini Notebook.'")
    else:
        subj = "='Podcast failed: ' + (" + P("title") + ".presence || " + param("title") + ".to_s)"
        body = ("='The episode could not be made.\n\nReason: ' + (" + P("error") + ".presence || 'it was still running after 30 minutes').to_s"
                " + '\n\nPodcast id: ' + " + dp("rest", "start_podcast", "response", "podcast_id") + ".to_s")
    return {"number": 0, "keyword": "action", "provider": "gmail", "name": "send_mail", "as": alias, "uuid": f"pod-{alias.replace('_', '-')}"[:36],
            "skip": False, "comment": "ACTION: email Alf the MP3 link, or the reason it failed (never a silent miss)",
            "input": {"to": "=" + param("email_to") + ".presence || 'you@example.com'", "email_type": "text",
                      "subject": subj, "body": body},
            "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["to", "email_type", "subject", "body"]}


def ret(alias, status, mp3, err):
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "return_result", "as": alias,
            "uuid": f"pod-{alias.replace('_', '-')}"[:36], "skip": False, "comment": "Return the result to the caller",
            "input": {"result": {"status": status, "mp3_url": mp3, "podcast_id": "#{" + dp("rest", "start_podcast", "response", "podcast_id") + "}", "error": err}},
            "extended_input_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RESULT]}],
            "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RESULT]}],
            "visible_config_fields": ["result"] + [f"result.{r['name']}" for r in RESULT]}


def worker():
    rid = "#{" + param("run_record_id") + "}"
    P = lambda k: "#{" + dp("rest", "poll_podcast", "response", k) + "}"
    var = "#{" + dp("workato_variable", "declare_pod_status", "render_status") + "}"
    now = "=now.strftime('%Y-%m-%dT%H:%M:%SZ')"
    done = {"number": 0, "keyword": "if", "as": "if_done", "uuid": "pod-if-done", "skip": False,
            "comment": "5 WORKFLOW: done or not? (a formula, not the model)",
            "input": {"type": "compound", "operand": "and", "conditions": [{"operand": "equals_to", "lhs": var, "rhs": "done", "uuid": "pod-cond-done"}]},
            "extended_input_schema": [], "extended_output_schema": [],
            "block": [update_run("save_done", rid, {"status": "done", "mp3_url": P("mp3_url"), "podcast_id": P("podcast_id"),
                                                    "finished_at": now, "function_job_id": JOB_ID}, "6 ACTION: save the result on the run row"),
                      email("email_link", True), ledger("ledger_done", "done"), ret("return_done", "done", P("mp3_url"), "")]}
    other = {"number": 0, "keyword": "else", "uuid": "pod-else-failed", "skip": False, "input": {},
             "extended_input_schema": [], "extended_output_schema": [],
             "block": [update_run("save_failed", rid, {"status": "failed", "podcast_id": P("podcast_id"),
                                                       "error": "=(" + dp("rest", "poll_podcast", "response", "error") + ".presence || 'Still running after 30 minutes').to_s",
                                                       "finished_at": now, "function_job_id": JOB_ID}, "6 ACTION: save the failure on the run row"),
                       email("email_failure", False), ledger("ledger_failed", "failed"),
                       ret("return_failed", "failed", "", "#{" + dp("rest", "poll_podcast", "response", "error") + "}")]}
    done["block"].append(other)
    msg = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')}"
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "pod-catch-errors", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [update_run("save_error", rid, {"status": "failed", "error": msg, "finished_at": now, "function_job_id": JOB_ID}, "Mark the run failed"),
                       stop("stop_failed", "=('Podcast on demand failed: ' + _dp('{\"pill_type\": \"output\", \"provider\": \"catch\", \"line\": \"catch_errors\", \"path\": [\"message\"]}').to_s)[0, 900]",
                            "End the job as FAILED after recording the error")]}
    tryb = {"number": 1, "keyword": "try", "uuid": "pod-try", "skip": False, "input": {},
            "comment": "Monitor the whole job; on any error mark the run failed and fail the job.",
            "extended_input_schema": [], "extended_output_schema": [],
            "block": [start_step(), declare_status(), declare_deadline(), loop(), done, catch]}
    seq = iter(range(1, 200))

    def renum(ss):
        for s in ss:
            s["number"] = next(seq)
            renum(s.get("block") or [])
    renum([tryb])
    trig = {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": "trigger",
            "uuid": "pod-trigger", "skip": False,
            "input": {"parameters_schema_json": json.dumps(PARAMS), "result_schema_json": json.dumps(RESULT)},
            "extended_input_schema": [],
            "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object", "properties": [dict(p) for p in PARAMS]}],
            "block": [tryb]}
    return {"name": WORKER, "version": 1, "private": True, "concurrency": 1,
            "description": "Podcast on demand: Bob's source doc in, Gemini Notebook podcast out, link emailed to Alf, run logged to the Build Ledger. "
                           "Started by Podcast API (POST /podcast/start), polled via POST /podcast/result. Source: ~/workato/podcast-radar.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False},
                       {"account_id": None, "keyword": "application", "provider": "workato_variable", "skip_validation": False},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": RS_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
                       {"account_id": GMAIL_CONN, "keyword": "application", "provider": "gmail", "skip_validation": False}]}


# ------------------------------------------------------------------ API recipes
def rq(alias, k):
    return "#{" + dp("workato_api_platform", alias, "request", k) + "}"


def records_step(num, alias, comment):
    props = [{"control_type": "text", "label": c["title"], "name": c["id"].replace("-", "_"), "type": "string", "optional": True}
             for c in schema() if c["title"] not in ("Created time", "Last modified time")]
    return {"number": num, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": alias,
            "comment": comment, "dynamicPickListSelection": {"table_id": "podcast_runs"}, "input": {"table_id": RUNS_TABLE, "limit": "1000"},
            "extended_input_schema": [{"control_type": "integer", "label": "Limit", "name": "limit", "type": "integer", "optional": True}], "extended_output_schema": [
                {"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": f"pod-{alias.replace('_', '-')}"[:36], "skip": False}


def py_step(num, alias, comment, code_file, inputs, outs):
    in_schema = [dict(f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [f(n) for n in outs]
    return {"number": num, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias, "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs}, "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": f"pod-{alias.replace('_', '-')}"[:36], "skip": False}


def api_start():
    req = [{"name": k, "type": "string", "optional": k != "source_text", "control_type": "text", "label": k.replace("_", " ").capitalize()}
           for k in ("title", "focus", "format", "source_text", "email_to")]
    out = ["status", "run_id", "message"]
    trig = BR.api_trigger("receive_start", req, [{"name": "accepted", "http_status_code": "202",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}], "202 - Accepted")
    trig["uuid"] = "pod-api-start-trigger"
    c = cols()
    vals = {"run_id": JOB_ID, "status": "running", "title": rq("receive_start", "title"), "focus": rq("receive_start", "focus"),
            "format": rq("receive_start", "format"), "created_at": "=now.strftime('%Y-%m-%dT%H:%M:%SZ')"}
    add = {"number": 1, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "create_run",
           "comment": "1 Create the run row: run_id = this API job id, status running",
           "dynamicPickListSelection": {"table_id": "podcast_runs"},
           "input": {"table_id": RUNS_TABLE, "output_format": "field_name_to_value", "parameters": {c[k]: v for k, v in vals.items()}},
           "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object",
                                      "properties": [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True,
                                                      "sticky": True, "type": "string"} for k in vals]}],
           "extended_output_schema": [{"extends_schema": False, "label": "Record", "name": "record", "type": "object",
                                       "properties": [{"control_type": "text", "extends_schema": False, "label": "Record ID", "name": "Record ID", "type": "string"}]}],
           "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{c[k]}" for k in vals],
           "uuid": "pod-api-create-run", "skip": False}
    recid = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"workato_db_table\",\"line\":\"create_run\",\"path\":[\"record\",\"Record ID\"]}')}"
    params = {"run_id": JOB_ID, "run_record_id": recid, **{k: rq("receive_start", k) for k in ("title", "focus", "format", "source_text", "email_to")}}
    call = {"number": 2, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": "start_worker",
            "uuid": "pod-api-start-worker", "skip": False, "comment": "2 Start the worker asynchronously (the podcast takes 5 to 10 minutes)",
            "dynamicPickListSelection": {"flow_id": WORKER},
            "input": {"flow_id": {"zip_name": WORKER_FILE, "name": WORKER, "folder": ""}, "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(p, extends_schema=False) for p in PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p['name']}" for p in PARAMS]}
    r = BR.api_return(3, "202", "accepted", out, {"status": "running", "run_id": JOB_ID,
                      "message": "Podcast started. POST {\"run_id\": ...} to /podcast/result (5 to 10 minutes)."}, "3 Accepted: return the run id at once")
    r["uuid"] = "pod-api-start-return"
    trig["block"] = [add, call, r]
    return {"name": "[CNT] API | Podcast on demand | Start", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /podcast/start {title, focus, format, source_text, email_to}: run row, worker async, 202 {run_id}.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None}]}


def api_result():
    req = [{"name": "run_id", "type": "string", "optional": False, "control_type": "text", "label": "Run ID"}]
    out = ["status", "run_id", "title", "mp3_url", "podcast_id", "error", "created_at", "finished_at"]
    trig = BR.api_trigger("receive_result", req, [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}], "200 - OK")
    trig["uuid"] = "pod-api-result-trigger"
    read = records_step(1, "find_run", "1 Read the run rows (filter in Python, G05)")
    pick = py_step(2, "pick_run", "2 DETERMINISTIC: this run's row", "pick_run.py",
                   {"records_json": "=" + dp("workato_db_table", "find_run", "records") + ".to_json",
                    "cols_json": json.dumps(cols_rev(True)), "run_id": rq("receive_result", "run_id")},
                   ["record_id", "status", "run_id", "title", "mp3_url", "podcast_id", "error", "created_at", "finished_at", "function_job_id"])
    r = BR.api_return(3, "200", "ok", out, {k: "#{" + dp("py_eval", "pick_run", "output", k) + "}" for k in out}, "3 Return the run")
    r["uuid"] = "pod-api-result-return"
    trig["block"] = [read, pick, r]
    return {"name": "[CNT] API | Podcast on demand | Result", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /podcast/result {run_id}: status running | done | failed | not_found, mp3_url, error.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False}]}


if __name__ == "__main__":
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(WORKER_FILE, worker())
    w(API_FILE, api_start())
    w(RESULT_FILE, api_result())
    grp = {"folder": "", "name": "[CNT] API | Podcast", "zip_name": GROUP_FILE}
    w(GROUP_FILE, {"description": "Bob: podcast on demand (start, result)", "handle": "podcast-v1",
                   "name": "[CNT] API | Podcast", "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    for name, path, rname, rfile in (("Start podcast", "podcast/start", "[CNT] API | Podcast on demand | Start", API_FILE),
                                     ("Podcast result", "podcast/result", "[CNT] API | Podcast on demand | Result", RESULT_FILE)):
        # file name = the server's endpoint name (wk pull renames to it; a different local name creates a duplicate on push, G30)
        w(name.lower().replace(" ", "_") + ".api_endpoint.json",
          {"api_group_id": grp, "legacy": False, "method": "POST", "name": name, "path": path,
           "recipe_id": {"folder": "", "name": rname, "zip_name": rfile}, "validate_request": False})
    print("wrote", OUT)
