#!/usr/bin/env python3
"""Research Recipe (Workato, project Alf Builds), 8 Dec 2026. Planned with the Recipe Recipe
. Research playbook: Bob calls it from /deepresearch with Alf's topic.

  Research | Plan deep research (API, sync): POST /research-v1/plan {topic, audience, have, slug}
      1 WORKFLOW  Python: topic present, sizes capped, fallback slug
      2 ACTION    Google Drive: export the Research playbook doc as text
      3 WORKFLOW  Python: build the model input (topic + playbook)
      4 AI        ONE Model Gateway call: scope, Rhea questions, Otto asks, Plaud terms, risk areas (JSON)
      5 WORKFLOW  Python: enforce counts, build the Otto prompt and Rhea brief from fixed templates (house rules in code)
      6 ACTION    Build Ledger (async) -> 200 {status ok, scope_line, otto_prompt, rhea_brief, plaud_terms, slug, report_outline, plan_json}
      invalid / no plan -> 200 {status failed, error}; catch -> 200 {status failed, error} (G29)
Re-run this script, wk lint, push --dry-run, push. Bob's client: rr.py."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import prompts
import build_recipes as BR
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.expanduser("~/workato/lib"))
DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Research")
T = "receive_topic"
NAME = "[RES] API | Research | Plan deep research"
FILE = "res_api_research_plan_deep_research.recipe.json"
PLAYBOOK_DOC = "YOUR_PLAYBOOK_GOOGLE_DOC_ID"   # Research playbook (Google Doc, shared read-only with Alf's Workato Google)
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
RESP = ["status", "scope_line", "otto_prompt", "rhea_brief", "plaud_terms", "slug", "report_outline", "plan_json", "error"]
LEDGER = {"zip_name": "Common/cmn_rf_build_ledger_log_run.recipe.json", "name": "[CMN] RF | Build Ledger | Log run", "folder": "Common", "folder_full_path": "Home/Common"}
LEDGER_PARAMS = ["build", "recipe_name", "job_ref", "started_at", "duration_ms", "steps_json"]
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


rq = lambda k: dp("workato_api_platform", T, "request", k)
v = lambda k: dp("py_eval", "validate", "output", k)
a = lambda k: dp("py_eval", "assemble", "output", k)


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
            "uuid": f"rr-{alias.replace('_', '-')}"[:36], "skip": False}


def export_step():
    return {"number": 0, "keyword": "action", "provider": "google_drive", "name": "export_file", "as": "export_playbook",
            "comment": "2 ACTION: Google Drive export the Research playbook doc as plain text (the doc is the rule)",
            "input": {"fileId": PLAYBOOK_DOC, "mimeType": "text/plain"},
            "toggleCfg": {"fileId": True, "mimeType": True}, "visible_config_fields": ["fileId", "mimeType"],
            "extended_input_schema": [], "extended_output_schema": [], "uuid": "rr-export-playbook", "skip": False}


def gateway_step():
    s = json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json")))
    body = ("={'model' => '" + prompts.ROUTE + "', 'max_tokens' => " + str(prompts.PARAMS["max_tokens"]) +
            ", 'reasoning_effort' => '" + prompts.PARAMS["reasoning_effort"] + "', 'messages' => [{'role' => 'system', 'content' => '" +
            prompts.SYS + "'}, {'role' => 'user', 'content' => " + v2("user_json") + "}]}.to_json")
    s.update(number=0, **{"as": "ask_gateway"}, uuid="rr-ask-gateway",
             comment="4 JUDGEMENT ONLY: ONE Model Gateway call plans the research (scope, Rhea questions, Otto asks, Plaud terms, risk areas) as JSON")
    s["input"]["request"]["body"] = body
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway for the research plan"
    s["input"]["response"] = {"output_type": "json"}
    return s


v2 = lambda k: dp("py_eval", "build_input", "output", k)


def ledger_step():
    vals = {"build": "research-recipe", "recipe_name": NAME, "job_ref": JOB_ID, "started_at": "", "duration_ms": "",
            "steps_json": "#{" + a("steps_json") + "}"}
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": "log_to_ledger",
            "uuid": "rr-log-to-ledger", "skip": False,
            "comment": "6 ACTION: log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens",
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(BR.f(p), extends_schema=False) for p in LEDGER_PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in LEDGER_PARAMS]}


def if_eq(alias, lhs, rhs, comment, block):
    return {"number": 0, "keyword": "if", "as": alias, "uuid": f"rr-{alias.replace('_', '-')}"[:36], "skip": False, "comment": comment,
            "input": {"type": "compound", "operand": "and",
                      "conditions": [{"operand": "equals_to", "lhs": "#{" + lhs + "}", "rhs": rhs, "uuid": f"rr-c-{alias.replace('_', '-')}"[:36]}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": block}


def els(uuid, block):
    return {"number": 0, "keyword": "else", "uuid": uuid, "skip": False, "input": {}, "extended_input_schema": [], "extended_output_schema": [], "block": block}


def ret(alias, vals, comment):
    r = BR.api_return(0, "200", "ok", RESP, vals, comment); r["as"] = alias; r["uuid"] = f"rr-{alias.replace('_', '-')}"[:36]; return r


def failed(alias, err, comment):
    return ret(alias, {**{k: "" for k in RESP}, "status": "failed", "error": err}, comment)


def recipe():
    req = [BR.f("topic", "Topic", optional=False, hint="The question exactly as Alf asked it"),
           BR.f("audience", "Audience"), BR.f("have", "What we already have"), BR.f("slug", "Project slug")]
    trig = BR.api_trigger(T, req, [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in RESP])}], "200 - OK")
    trig["uuid"] = "rr-api-trigger"
    val = py_step("validate", "1 DETERMINISTIC: topic present, sizes capped, fallback slug (Python, not the model)", "validate.py",
                  {"topic": "#{" + rq("topic") + "}", "audience": "#{" + rq("audience") + "}", "have": "#{" + rq("have") + "}",
                   "slug": "#{" + rq("slug") + "}", "playbook_text": ""},
                  ["ok", "error", "topic", "audience", "have", "slug", "user_json", "chars_in"])
    build_in = py_step("build_input", "3 DETERMINISTIC: merge the request with the playbook text into the model input", "validate.py",
                       {"topic": "#{" + v("topic") + "}", "audience": "#{" + v("audience") + "}", "have": "#{" + v("have") + "}",
                        "slug": "#{" + v("slug") + "}", "playbook_text": "#{" + dp("google_drive", "export_playbook", "file_content") + "}"},
                       ["ok", "error", "topic", "audience", "have", "slug", "user_json", "chars_in"])
    asm = py_step("assemble", "5 DETERMINISTIC: parse the plan, enforce counts (G17), build the Otto prompt and Rhea brief from fixed templates", "assemble.py",
                  {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "topic": "#{" + v2("topic") + "}",
                   "audience": "#{" + v2("audience") + "}", "have": "#{" + v2("have") + "}", "slug": "#{" + v2("slug") + "}",
                   "chars_in": "#{" + v2("chars_in") + "}"},
                  ["ok", "error", "scope_line", "rhea_brief", "otto_prompt", "plaud_terms", "slug", "report_outline", "plan_json", "steps_json"])
    ok_vals = {"status": "ok", "error": "", **{k: "#{" + a(k) + "}" for k in RESP if k not in ("status", "error")}}
    planned = if_eq("if_planned", a("ok"), "true", "CONTROL: did the model return a usable plan? (a formula)",
                    [ledger_step(), ret("return_plan", ok_vals, "7 Return the plan to Bob"),
                     els("rr-else-no-plan", [failed("return_no_plan", "#{" + a("error") + "}", "No usable plan: say why")])])
    valid = if_eq("if_valid", v("ok"), "true", "CONTROL: valid request? (a formula)",
                  [export_step(), build_in, gateway_step(), asm, planned,
                   els("rr-else-invalid", [failed("return_invalid", "#{" + v("error") + "}", "Invalid request: say why")])])
    err = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')}"
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "rr-catch-errors", "skip": False,
             "input": {"max_retry_count": 2, "retry_interval": 3}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [failed("return_error", err, "Any error: retried twice, then reported (never silent)")]}
    tryb = {"number": 0, "keyword": "try", "uuid": "rr-try", "skip": False, "input": {}, "comment": "Monitor the whole job",
            "extended_input_schema": [], "extended_output_schema": [], "block": [val, valid, catch]}
    seq = iter(range(1, 200))

    def renum(ss):
        for s in ss:
            s["number"] = next(seq); renum(s.get("block") or [])
    renum([tryb])
    trig["block"] = [tryb]
    cfg = [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
           {"account_id": None, "keyword": "application", "provider": "py_eval"},
           {"account_id": {"zip_name": "Alf's Genies/my_google_drive_account.connection.json", "name": "My Google Drive account", "folder": "Alf's Genies"}, "keyword": "application", "name": "google_drive", "provider": "google_drive", "skip_validation": False},
           {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
           {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}]
    return {"name": NAME, "version": 1, "private": True, "concurrency": 2, "code": trig, "config": cfg,
            "description": "Research Recipe: POST /research-v1/plan {topic, audience, have, slug} reads the Research playbook doc, makes ONE Model Gateway "
                           "call, and returns a guided deep-research plan for Bob: scope line, paste-ready Otto prompt, Rhea brief, Plaud terms, "
                           "slug and report outline. House rules are enforced in Python. Logged to the Build Ledger. Source: ~/workato/research-recipe."}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(AIF.wrap(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FILE, recipe())
    w("res_api_research.api_group.json", {"description": "Bob: deep-research plans (Research playbook)", "handle": "research-v1", "name": "[RES] API | Research",
                                      "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    w("plan_deep_research.api_endpoint.json", {"api_group_id": {"folder": "", "name": "[RES] API | Research", "zip_name": "res_api_research.api_group.json"},
                                               "legacy": False, "method": "POST", "name": "Plan deep research", "path": "plan",
                                               "recipe_id": {"folder": "", "name": NAME, "zip_name": FILE}, "validate_request": False})
    print("written", FILE)
