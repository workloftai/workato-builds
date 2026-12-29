#!/usr/bin/env python3
"""LinkedIn carousel (Workato, project Alf Builds). Planned with the Recipe Recipe.

  linkedin_carousel (function)          source text -> 1 gateway call -> deterministic checks -> render PDF -> return PDF
  render_carousel_pdf (function)        carousel JSON -> render service POST /carousel-pdf -> PDF link
                                        (own recipe because a recipe holds one connection per connector, and the
                                        gateway and the render service are both `rest` connections)
  linkedin_carousel_api (API)           POST /carousel -> run row -> start linkedin_carousel ASYNC -> 202 {run_id}
  linkedin_carousel_result_api (API)    POST /carousel/result {run_id} -> the run row (status, pdf_url, checks)

Re-run this script, lint, dry-run, push. Prompt: prompts.py; Python steps: py/*.py."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import prompts
import build_recipes as BR   # api_trigger, api_return, f
sys.path.insert(0, os.path.expanduser("~/workato/lib"))
import ledger

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Content")
f = BR.f
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
RS_CONN = {"folder": "Animate story POC", "name": "Render service", "zip_name": "Animate story POC/render_service.connection.json"}
RUNS_FILE = "carousel_runs.workato_db_table.json"
RUNS_TABLE = {"zip_name": RUNS_FILE, "name": "carousel_runs", "folder": ""}
MAIN, RENDER = "[CNT] LF | LinkedIn carousel", "[CNT] LF | Render carousel PDF"
MAIN_FILE, RENDER_FILE = "cnt_lf_linkedin_carousel.recipe.json", "cnt_lf_render_carousel_pdf.recipe.json"
API_FILE, RESULT_FILE = "cnt_api_linkedin_carousel_start.recipe.json", "cnt_api_linkedin_carousel_result.recipe.json"
GROUP_FILE = "cnt_api_linkedin_carousel.api_group.json"
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"

PARAMS = [f("topic", "Topic", optional=False, hint="What the carousel is about"),
          f("source_text", "Source text", optional=False, hint="The facts: a write-up, test log or notes. Only numbers in here may appear."),
          f("audience", "Audience", hint="Default: Workato customers and IT leaders on LinkedIn"),
          f("handle", "Handle", hint="Footer name, e.g. Alfred Churchill")]
RUNREC = f("run_record_id", "Run record ID", hint="carousel_runs Record ID (set by the API recipe); optional")
RESULT = [f("status", "Status", optional=False), f("pdf_url", "Carousel PDF URL"), f("html_url", "HTML URL"),
          f("pages", "Pages"), f("checks", "Checks"), f("error_message", "Error message")]
RUN_COLS = ["run_id", "status", "topic", "pdf_url", "html_url", "pages", "checks", "error", "function_job_id"]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


def pill(*a):
    return "#{" + dp(*a) + "}"


def param(name, line="trigger"):
    return dp("workato_recipe_function", line, "parameters", name)


def run_cols():
    cols = json.load(open(os.path.join(OUT, RUNS_FILE)))["schema"]
    return {c["title"]: c["id"].replace("-", "_") for c in cols if not c["hidden"]}


def run_props(names):
    c = run_cols()
    return [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True, "sticky": True,
             "type": "string"} for k in names]


def py_step(num, alias, comment, code_file, inputs, outs):
    in_schema = [dict(f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [f(n) for n in outs]
    return {"number": num, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias,
            "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs},
                      "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": f"lc-{alias.replace('_', '-')}"[:36], "skip": False}


def fn_trigger(params, result, block, uid):
    return {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": "trigger",
            "uuid": uid, "skip": False,
            "input": {"parameters_schema_json": json.dumps(params), "result_schema_json": json.dumps(result)},
            "extended_input_schema": [],
            "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object",
                                        "properties": [dict(p) for p in params]}],
            "block": block}


def fn_return(num, alias, result, values, comment):
    props = [dict(r) for r in result]
    return {"number": num, "keyword": "action", "provider": "workato_recipe_function", "name": "return_result",
            "as": alias, "comment": comment, "input": {"result": values},
            "extended_input_schema": [{"label": "Result", "name": "result", "type": "object", "properties": props}],
            "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": props}],
            "visible_config_fields": ["result"] + [f"result.{r['name']}" for r in result],
            "uuid": f"lc-{alias.replace('_', '-')}"[:36], "skip": False}


def if_present(num, alias, lhs, block):
    return {"number": num, "keyword": "if", "as": alias, "uuid": f"lc-{alias.replace('_', '-')}"[:36], "skip": False,
            "input": {"type": "compound", "operand": "and",
                      "conditions": [{"operand": "present", "lhs": lhs, "rhs": "", "uuid": f"lc-c-{alias.replace('_', '-')}"[:36]}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": block}


def update_run(num, alias, values, comment):
    c = run_cols()
    return {"number": num, "keyword": "action", "provider": "workato_db_table", "name": "update_record", "as": alias,
            "comment": comment, "dynamicPickListSelection": {"table_id": "carousel_runs"},
            "input": {"table_id": RUNS_TABLE, "record_id": "#{" + param("run_record_id") + "}",
                      "parameters": {c[k]: v for k, v in values.items()}},
            "extended_input_schema": [{"extends_schema": False, "label": "Update record fields with new inputs",
                                       "name": "parameters", "type": "object", "properties": run_props(list(values))}],
            "extended_output_schema": [],
            "visible_config_fields": ["table_id", "record_id", "parameters"] + [f"parameters.{c[k]}" for k in values],
            "uuid": f"lc-{alias.replace('_', '-')}"[:36], "skip": False}


# ------------------------------------------------------------------ render function (render service connection)
CAR = f("carousel_json", "Carousel JSON", optional=False, hint="Checked carousel from LinkedIn carousel")
RRES = [f("status", "Status", optional=False), f("pdf_url", "PDF URL"), f("html_url", "HTML URL"), f("pages", "Pages"), f("error", "Error")]


def render_http(num):
    ref = json.load(open(os.path.join(DEV, "Account work", "acc_lf_call_follow_up.recipe.json")))

    def find(s):
        if s.get("provider") == "rest":
            return s
        for b in s.get("block", []) or []:
            r = find(b)
            if r:
                return r
    s = json.loads(json.dumps(find(ref["code"])))
    resp = [f("status"), f("carousel_id"), f("pdf_url"), f("html_url"), f("pages", typ="integer", ctl="integer"), f("error")]
    body = [f("carousel", optional=False), f("job_id")]
    s.update(number=num, **{"as": "render_pdf"}, uuid="lc-http-render-pdf",
             comment="1 RENDER: POST the checked carousel to the render service /carousel-pdf (weasyprint, 1080x1350 portrait, "
                     "Workato deck look) and get back the PDF link. Always answers 200 with status done|failed.")
    s["input"] = {"request_name": "Render carousel PDF", "disable_retries": "false",
                  "request": {"method": "POST", "url": "/carousel-pdf", "content_type": "json",
                              "request_body_schema": json.dumps(body),
                              "body": {"carousel": "#{" + param("carousel_json") + "}", "job_id": JOB_ID}},
                  "response": {"output_type": "json", "response_schema": json.dumps(resp)}}
    s["visible_config_fields"] = ["request_name", "request", "request.method", "request.url", "request.content_type",
                                  "response", "response.output_type", "disable_retries", "request.request_body_schema",
                                  "response.response_schema", "request.body", "request.body.carousel", "request.body.job_id"]
    for p in s["extended_input_schema"]:
        if p["name"] == "request":
            for q in p["properties"]:
                if q["name"] == "body":
                    q["properties"] = [dict(b, extends_schema=False, sticky=False) for b in body]
        if p["name"] == "response":
            p["properties"] = [q for q in p["properties"] if q["name"] in ("output_type", "response_schema")]
    s["extended_output_schema"] = [{"extends_schema": False, "label": "Headers", "name": "headers", "type": "object"},
                                   {"extends_schema": False, "label": "Response", "name": "response", "type": "object",
                                    "properties": [dict(r, extends_schema=False) for r in resp]}]
    return s


def render_recipe():
    h = lambda k: dp("rest", "render_pdf", "response", k)
    ret = fn_return(2, "return_render", RRES,
                    {"status": f"={h('status')}.presence || 'failed'", "pdf_url": f"={h('pdf_url')}.presence || ''",
                     "html_url": f"={h('html_url')}.presence || ''", "pages": f"={h('pages')}.to_s",
                     "error": f"={h('error')}.presence || ''"}, "2 Return the PDF link")
    return {"name": RENDER, "description": "Carousel JSON -> render service /carousel-pdf -> PDF link. Called by LinkedIn carousel.",
            "version": 1, "private": True, "concurrency": 2,
            "code": fn_trigger([CAR], RRES, [render_http(1), ret], "lc-render-trigger"),
            "config": [{"keyword": "application", "provider": "workato_recipe_function", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "rest", "skip_validation": False, "account_id": RS_CONN}]}


# ------------------------------------------------------------------ main function
def gateway_step(num):
    ref = json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json")))   # stable copy: wk pull renamed the AGW reference file (7 Dec)
    s = json.loads(json.dumps(ref))
    user = ("{'topic' => " + param("topic") + ", 'audience' => (" + param("audience") +
            ".presence || 'Workato customers and IT leaders on LinkedIn'), 'source' => " + param("source_text") + ".to_s[0, 12000]}.to_json")
    body = ("={'model' => '" + prompts.ROUTE + "', 'max_tokens' => " + str(prompts.PARAMS["max_tokens"]) +
            ", 'reasoning_effort' => '" + prompts.PARAMS["reasoning_effort"] + "', 'messages' => [{'role' => 'system', 'content' => '" +
            prompts.SYS + "'}, {'role' => 'user', 'content' => " + user + "}]}.to_json")
    s.update(number=num, **{"as": "ask_gateway"}, uuid="lc-ask-gateway",
             comment="1 JUDGEMENT ONLY: one Model Gateway call writes the slides (hook, 6 to 8 content, CTA) as JSON. Source trimmed to 12k chars.")
    s["input"]["request"]["body"] = body
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway for the slides"
    s["input"]["response"] = {"output_type": "json"}
    s["input"]["disable_retries"] = "false"
    return s


def main_recipe():
    check = py_step(2, "check_copy",
                    "2 DETERMINISTIC: parse the answer, no em-dashes, word limits, drop any number not in the source, 6 to 8 content slides",
                    "check.py", {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json",
                                 "source_text": "#{" + param("source_text") + "}", "topic": "#{" + param("topic") + "}",
                                 "handle": "=" + param("handle") + ".presence || 'Alfred Churchill'"},
                    ["ok", "carousel_json", "checks", "slide_count", "model", "prompt_tokens", "completion_tokens"])
    c = lambda k: dp("py_eval", "check_copy", "output", k)
    fail_copy = {"number": 4, "keyword": "stop", "as": "stop_bad_copy", "uuid": "lc-stop-bad-copy", "skip": False,
                 "comment": "Not enough slides survived the checks: fail the job with the reasons (caught below, written to the run row).",
                 "input": {"stop_with_error": "true", "stop_reason": "=('Copy failed the checks: ' + " + c("checks") + ".to_s)[0, 900]"},
                 "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}
    if_bad = {"number": 3, "keyword": "if", "as": "if_copy_failed", "uuid": "lc-if-copy-failed", "skip": False,
              "comment": "3 DETERMINISTIC gate: stop if the checks failed",
              "input": {"type": "compound", "operand": "and", "conditions": [
                  {"operand": "not_equals_to", "lhs": "#{" + c("ok") + "}", "rhs": "true", "uuid": "lc-cond-copy-failed"}]},
              "extended_input_schema": [], "extended_output_schema": [],
              "block": [if_present(0, "if_run_record_bad_copy", param("run_record_id"),
                                   [update_run(0, "save_bad_copy", {"status": "failed", "checks": "#{" + c("checks") + "}",
                                                                   "error": "Copy failed the checks", "function_job_id": JOB_ID},
                                               "Mark the run failed with the check results")]), fail_copy]}
    render = {"number": 5, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe", "as": "render_pdf_fn",
              "uuid": "lc-call-render", "skip": False,
              "comment": "4 ACTION: render the PDF (recipe function Render carousel PDF, which holds the render service connection)",
              "dynamicPickListSelection": {"flow_id": RENDER},
              "input": {"flow_id": {"zip_name": RENDER_FILE, "name": RENDER, "folder": ""},
                        "parameters": {"carousel_json": "#{" + c("carousel_json") + "}"}},
              "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                         "properties": [dict(CAR, extends_schema=False)]}],
              "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": [dict(r) for r in RRES]}],
              "visible_config_fields": ["flow_id", "parameters", "parameters.carousel_json"]}
    r = lambda k: dp("workato_recipe_function", "render_pdf_fn", "result", k)
    fail_render = {"number": 7, "keyword": "stop", "as": "stop_render_failed", "uuid": "lc-stop-render-failed", "skip": False,
                   "comment": "Render failed: fail the job with the render error.",
                   "input": {"stop_with_error": "true", "stop_reason": "=('Render failed: ' + " + r("error") + ".to_s)[0, 900]"},
                   "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}
    if_rfail = {"number": 6, "keyword": "if", "as": "if_render_failed", "uuid": "lc-if-render-failed", "skip": False,
                "comment": "5 DETERMINISTIC gate: stop unless the render says done",
                "input": {"type": "compound", "operand": "and", "conditions": [
                    {"operand": "not_equals_to", "lhs": "#{" + r("status") + "}", "rhs": "done", "uuid": "lc-cond-render-failed"}]},
                "extended_input_schema": [], "extended_output_schema": [],
                "block": [if_present(0, "if_run_record_bad_render", param("run_record_id"),
                                     [update_run(0, "save_bad_render", {"status": "failed", "error": "#{" + r("error") + "}",
                                                                       "function_job_id": JOB_ID}, "Mark the run failed with the render error")]),
                          fail_render]}
    save = if_present(8, "if_run_record_done", param("run_record_id"),
                      [update_run(9, "save_result", {"status": "done", "pdf_url": "#{" + r("pdf_url") + "}",
                                                     "html_url": "#{" + r("html_url") + "}", "pages": "#{" + r("pages") + "}",
                                                     "checks": "#{" + c("checks") + "}", "function_job_id": JOB_ID},
                                  "6 Store the PDF link on the run row (carousel_runs) for the API caller")])
    ret = fn_return(10, "return_carousel", RESULT,
                    {"status": "success", "pdf_url": "#{" + r("pdf_url") + "}", "html_url": "#{" + r("html_url") + "}",
                     "pages": "#{" + r("pages") + "}", "checks": "#{" + c("checks") + "}", "error_message": "none"},
                    "7 FINAL: return the carousel PDF")
    lsteps = py_step(0, "ledger_steps", "DETERMINISTIC: list the steps, real AI tokens and chars for the Build Ledger", "ledger_steps.py",
                     {"source_text": "#{" + param("source_text") + "}", "carousel_json": "#{" + c("carousel_json") + "}",
                      "prompt_tokens": "#{" + c("prompt_tokens") + "}", "completion_tokens": "#{" + c("completion_tokens") + "}"}, ["steps_json"])
    lg = ledger.ledger_step("linkedin-carousel", MAIN, "#{" + dp("py_eval", "ledger_steps", "output", "steps_json") + "}", "lc-log-to-ledger",
                            "ACTION: log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens")
    catch_msg = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')}"
    catch_block = [
        if_present(12, "if_run_record_failed", param("run_record_id"),
                   [update_run(13, "save_failure", {"status": "failed", "error": catch_msg, "function_job_id": JOB_ID},
                               "Mark the run failed with the reason")]),
        {"number": 14, "keyword": "stop", "as": "stop_failed", "uuid": "lc-stop-failed", "skip": False,
         "comment": "End the job as FAILED after recording the error.",
         "input": {"stop_with_error": "true",
                   "stop_reason": "=('LinkedIn carousel failed: ' + _dp('{\"pill_type\": \"output\", \"provider\": \"catch\", \"line\": \"catch_errors\", \"path\": [\"message\"]}').to_s)[0, 900]"},
         "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}]
    catch = {"number": 11, "keyword": "catch", "as": "catch_errors", "uuid": "lc-catch-errors", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": catch_block}
    tryb = {"number": 1, "keyword": "try", "as": "try_pipeline", "uuid": "lc-try-pipeline", "skip": False, "input": {},
            "comment": "Monitor the pipeline; on any error record the failure on the run row and fail the job.",
            "extended_input_schema": [], "extended_output_schema": [],
            "block": [gateway_step(1), check, if_bad, render, if_rfail, save, lsteps, lg, ret, catch]}
    # number the try's children in order (the builder above uses fixed numbers; recompute to be safe)
    seq = iter(range(1, 100))

    def renum(steps):
        for s in steps:
            s["number"] = next(seq)
            renum(s.get("block") or [])
    renum([tryb])
    return {"name": MAIN, "description":
            "Source text -> LinkedIn carousel PDF. ONE Model Gateway call writes the slides; Python checks guarantee no em-dashes, "
            "word limits and no number that is not in the source; Render carousel PDF makes the 1080x1350 PDF. Planned with the Recipe Recipe. "
            "Source: ~/workato/linkedin-carousel.",
            "version": 1, "private": True, "concurrency": 2,
            "code": fn_trigger(PARAMS + [RUNREC], RESULT, [tryb], "lc-trigger"),
            "config": [{"keyword": "application", "provider": "workato_recipe_function", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "rest", "skip_validation": False, "account_id": GW_CONN},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None}]}


# ------------------------------------------------------------------ API recipes
def rq(alias, k):
    return "#{" + dp("workato_api_platform", alias, "request", k) + "}"


def api_start_recipe():
    req_fields = [{k: v for k, v in p.items() if k != "hint"} for p in PARAMS]
    out = ["status", "run_id", "message"]
    trig = BR.api_trigger("receive_request", req_fields,
                          [{"name": "accepted", "http_status_code": "202",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}],
                          "202 - Accepted")
    trig["uuid"] = "lc-api-trigger"
    c = run_cols()
    add = {"number": 1, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "create_run",
           "comment": "1 Create the run row (carousel_runs): run_id = this API job id, status running.",
           "dynamicPickListSelection": {"table_id": "carousel_runs"},
           "input": {"table_id": RUNS_TABLE, "output_format": "field_name_to_value",
                     "parameters": {c["run_id"]: JOB_ID, c["status"]: "running", c["topic"]: rq("receive_request", "topic")}},
           "extended_input_schema": [{"extends_schema": False, "hint": "Fill the fields for the new record", "label": "New record fields",
                                      "name": "parameters", "type": "object", "properties": run_props(["run_id", "status", "topic"])}],
           "extended_output_schema": [{"extends_schema": False, "label": "Record", "name": "record", "type": "object",
                                       "properties": [{"control_type": "text", "extends_schema": False, "label": "Record ID", "name": "Record ID", "type": "string"}]
                                       + [{"control_type": "text", "extends_schema": False, "label": k, "name": k, "type": "string"} for k in RUN_COLS]}],
           "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{c[k]}" for k in ("run_id", "status", "topic")],
           "uuid": "lc-api-create-run", "skip": False}
    params = {p["name"]: rq("receive_request", p["name"]) for p in PARAMS}
    params["run_record_id"] = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"workato_db_table\",\"line\":\"create_run\",\"path\":[\"record\",\"Record ID\"]}')}"
    call = {"number": 2, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async",
            "as": "start_carousel", "uuid": "lc-api-start-carousel", "skip": False,
            "comment": "2 Start LinkedIn carousel asynchronously; it writes the PDF link onto the run row.",
            "dynamicPickListSelection": {"flow_id": MAIN},
            "input": {"flow_id": {"zip_name": MAIN_FILE, "name": MAIN, "folder": ""}, "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(p, extends_schema=False) for p in PARAMS + [RUNREC]]}],
            "extended_output_schema": [],
            "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p['name']}" for p in PARAMS + [RUNREC]]}
    ret = BR.api_return(3, "202", "accepted", out,
                        {"status": "running", "run_id": JOB_ID,
                         "message": "Started. POST {\"run_id\": ...} to /carousel/result to collect the PDF (about 15 to 30 seconds)."},
                        "3 Accepted: return the run id at once (API Platform cuts sync jobs at 30 s).")
    ret["uuid"] = "lc-api-return"
    trig["block"] = [add, call, ret]
    return {"name": "[CNT] API | LinkedIn carousel | Start", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /carousel {topic, source_text, audience?, handle?}: creates a carousel_runs row, starts LinkedIn carousel async, "
                           "returns 202 with run_id. Collect with POST /carousel/result.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None}]}


def api_result_recipe():
    req_fields = [{"name": "run_id", "type": "string", "optional": False, "control_type": "text", "label": "Run ID"}]
    out = ["status"] + [k for k in RUN_COLS if k != "status"]
    trig = BR.api_trigger("receive_result_request", req_fields,
                          [{"name": "ok", "http_status_code": "200",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in out])}],
                          "200 - OK")
    trig["uuid"] = "lc-api-result-trigger"
    c = run_cols()
    get = {"number": 1, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": "find_run",
           "comment": "1 Read the run rows (get_records ignores the column filter, gotcha G05; matched in Python).",
           "dynamicPickListSelection": {"table_id": "carousel_runs"}, "input": {"table_id": RUNS_TABLE, "limit": "1000"},
           "extended_input_schema": [{"control_type": "integer", "label": "Limit", "name": "limit", "type": "integer", "optional": True}],
           "extended_output_schema": [{"label": "Records", "name": "records", "type": "array", "of": "object",
                                       "properties": [{"control_type": "text", "label": k, "name": c[k], "type": "string", "optional": True} for k in RUN_COLS]}],
           "uuid": "lc-api-find-run", "skip": False}
    pick = py_step(2, "pick_run", "2 DETERMINISTIC: pick the row for this run_id, map column ids to names", "pick_run.py",
                   {"records_json": "=" + dp("workato_db_table", "find_run", "records") + ".to_json",
                    "cols_json": json.dumps({v: k for k, v in c.items()}),
                    "run_id": rq("receive_result_request", "run_id")}, out)
    ret = BR.api_return(3, "200", "ok", out, {k: "#{" + dp("py_eval", "pick_run", "output", k) + "}" for k in out}, "3 Return the run.")
    ret["uuid"] = "lc-api-result-return"
    trig["block"] = [get, pick, ret]
    return {"name": "[CNT] API | LinkedIn carousel | Result", "private": True, "concurrency": 5, "version": 1,
            "description": "POST /carousel/result {run_id}: returns the carousel run (status running | done | failed | not_found, pdf_url, checks).",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"keyword": "application", "provider": "py_eval", "skip_validation": False}]}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(AIF.wrap(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(RENDER_FILE, render_recipe())
    w(MAIN_FILE, main_recipe())
    w(API_FILE, api_start_recipe())
    w(RESULT_FILE, api_result_recipe())
    grp = {"folder": "", "name": "[CNT] API | LinkedIn carousel", "zip_name": GROUP_FILE}
    w(GROUP_FILE, {"description": "Bob: source text -> LinkedIn carousel PDF", "handle": "linkedin-carousel-v1",
                   "name": "[CNT] API | LinkedIn carousel", "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    w("start_carousel.api_endpoint.json", {"api_group_id": grp, "legacy": False, "method": "POST", "name": "Start carousel",
        "path": "carousel", "recipe_id": {"folder": "", "name": "[CNT] API | LinkedIn carousel | Start", "zip_name": API_FILE}, "validate_request": False})
    w("carousel_result.api_endpoint.json", {"api_group_id": grp, "legacy": False, "method": "POST", "name": "Carousel result",
        "path": "carousel/result", "recipe_id": {"folder": "", "name": "[CNT] API | LinkedIn carousel | Result", "zip_name": RESULT_FILE},
        "validate_request": False})
    print("wrote", OUT)
