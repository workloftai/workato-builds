#!/usr/bin/env python3
"""Playbook Keeper | Find playbook (phase 1, 7 Dec 2026). API Platform POST /find {text}, sync (< 30 s).
  1 read data table playbooks (registry)
  2 Python (deterministic): keyword match, clear match = one top score >= 1
  3 IF no clear match: ONE Model Gateway call, JSON {playbook: name|none}
  4 Python (deterministic): resolve to registry row, steps_json for the Build Ledger
  5 IF found: Google Drive export the doc as text/plain
  6 return {status, found, name, gdoc_id, text, matched_by, steps_json}
Catch: return 500 with every field populated. Writes into ~/workato/wk-dev/Alf Builds/. Then wk lint, push --dry-run, push."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import prompts
import build_recipes as BR
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.expanduser("~/workato/lib"))
DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Common")
T = "receive_request"
NAME = "[CMN] API | Playbook Keeper | Find playbook"
FILE = "cmn_api_playbook_keeper_find_playbook.recipe.json"
TABLE = {"zip_name": "playbooks.workato_db_table.json", "name": "playbooks", "folder": ""}
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
REQ = [BR.f("text", "Text", optional=False, hint="What Alf or Bob is about to work on")]
RESP = ["status", "found", "name", "gdoc_id", "text", "matched_by", "steps_json", "error"]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


rq = lambda k: dp("workato_api_platform", T, "request", k)
mt = lambda k: dp("py_eval", "keyword_match", "output", k)
rs = lambda k: dp("py_eval", "resolve", "output", k)


def cols():
    sch = json.load(open(os.path.join(OUT, TABLE["zip_name"])))["schema"]
    return {c["title"]: c["id"].replace("-", "_") for c in sch if not c.get("hidden")}


def read_table():
    props = [{"control_type": "text", "label": k, "name": v, "type": "string", "optional": True} for k, v in cols().items()]
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": "read_registry",
            "comment": "1 ACTION: read data table playbooks (one row per playbook doc). Add playbooks there, not here.",
            "dynamicPickListSelection": {"table_id": "playbooks"}, "input": {"table_id": TABLE},
            "extended_input_schema": [], "extended_output_schema": [
                {"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": "pk-read-registry", "skip": False}


def py_step(alias, comment, code_file, inputs, outs):
    in_schema = [dict(BR.f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [BR.f(n) for n in outs]
    return {"number": 0, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias,
            "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs},
                      "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": f"pk-{alias.replace('_', '-')}"[:36], "skip": False}


def gateway_step():
    ref = json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json")))   # stable copy: wk pull renamed the AGW reference file (7 Dec)
    s = json.loads(json.dumps(ref))
    user = "{'text' => " + rq("text") + ", 'playbooks' => " + mt("catalogue_json") + "}.to_json"
    body = ("={'model' => '" + prompts.ROUTE + "', 'max_tokens' => " + str(prompts.PARAMS["max_tokens"]) +
            ", 'reasoning_effort' => '" + prompts.PARAMS["reasoning_effort"] + "', 'messages' => [{'role' => 'system', 'content' => '" +
            prompts.SYS + "'}, {'role' => 'user', 'content' => " + user + "}]}.to_json")
    s.update(number=0, **{"as": "ask_gateway"}, uuid="pk-ask-gateway",
             comment="3 JUDGEMENT ONLY: no clear keyword match, so ONE Model Gateway call picks a playbook or none (JSON out)")
    s["input"]["request"]["body"] = body
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway which playbook"
    s["input"]["response"] = {"output_type": "json"}
    return s


def if_eq(alias, lhs, rhs, comment, block):
    return {"number": 0, "keyword": "if", "as": alias, "uuid": f"pk-{alias.replace('_', '-')}"[:36], "skip": False, "comment": comment,
            "input": {"type": "compound", "operand": "and",
                      "conditions": [{"operand": "equals_to", "lhs": "#{" + lhs + "}", "rhs": rhs, "uuid": f"pk-c-{alias.replace('_', '-')}"[:36]}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": block}


def export_step():
    return {"number": 0, "keyword": "action", "provider": "google_drive", "name": "export_file", "as": "export_doc",
            "comment": "5 ACTION: Google Drive export the playbook doc as plain text",
            "input": {"fileId": "#{" + rs("gdoc_id") + "}", "mimeType": "text/plain"},
            "toggleCfg": {"fileId": True, "mimeType": True}, "visible_config_fields": ["fileId", "mimeType"],
            "extended_input_schema": [], "extended_output_schema": [], "uuid": "pk-export-doc", "skip": False}


LEDGER = {"zip_name": "cmn_rf_build_ledger_log_run.recipe.json", "name": "[CMN] RF | Build Ledger | Log run", "folder": ""}
LEDGER_PARAMS = ["build", "recipe_name", "job_ref", "started_at", "duration_ms", "steps_json"]


def ledger_step():
    vals = {"build": "playbook-keeper", "recipe_name": NAME, "job_ref": "", "started_at": "", "duration_ms": "",
            "steps_json": "#{" + rs("steps_json") + "}"}
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": "log_to_ledger",
            "uuid": "pk-log-to-ledger", "skip": False,
            "comment": "6 ACTION: log this job to the Build Ledger (async, one task): which steps were WORKFLOW, AI or ACTION, and the AI tokens",
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(BR.f(p), extends_schema=False) for p in LEDGER_PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in LEDGER_PARAMS]}


def ret(alias, code, name, vals, comment):
    r = BR.api_return(0, code, name, RESP, vals, comment)
    r["as"] = alias; r["uuid"] = f"pk-{alias.replace('_', '-')}"[:36]
    return r


def recipe():
    trig = BR.api_trigger(T, REQ, [
        {"name": "ok", "http_status_code": "200", "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in RESP])},
        {"name": "error", "http_status_code": "500", "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in RESP])}],
        "200 - OK")
    trig["uuid"] = "pk-api-trigger"
    match = py_step("keyword_match", "2 DETERMINISTIC: score playbooks by keyword hits; clear match = one top score >= 1", "match.py",
                    {"rows_json": "=" + dp("workato_db_table", "read_registry", "records") + ".to_json",
                     "cols_json": json.dumps(cols()), "text": "#{" + rq("text") + "}"},
                    ["need_ai", "match_name", "match_score", "catalogue_json", "registry_json"])
    ai = if_eq("if_need_ai", mt("need_ai"), "yes", "3 CONTROL: only ask the model when keywords do not give one clear playbook", [gateway_step()])
    resolve = py_step("resolve", "4 DETERMINISTIC: map the match or AI pick to a registry row; list steps and AI tokens for the Build Ledger", "resolve.py",
                      {"need_ai": "#{" + mt("need_ai") + "}", "match_name": "#{" + mt("match_name") + "}", "text": "#{" + rq("text") + "}",
                       "registry_json": "#{" + mt("registry_json") + "}", "gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json"},
                      ["found", "name", "gdoc_id", "matched_by", "model", "steps_json"])
    exp = if_eq("if_found", rs("found"), "true", "5 CONTROL: fetch the doc only when a playbook was found", [export_step()])
    ok_vals = {"status": "ok", "found": "#{" + rs("found") + "}", "name": "#{" + rs("name") + "}", "gdoc_id": "#{" + rs("gdoc_id") + "}",
               "text": "#{" + dp("google_drive", "export_doc", "file_content") + "}", "matched_by": "#{" + rs("matched_by") + "}",
               "steps_json": "#{" + rs("steps_json") + "}", "error": ""}
    ok = ret("return_ok", "200", "ok", ok_vals, "6 Return the playbook (or found=false) to the caller")
    ledger = ledger_step()
    err = "#{" + "_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')" + "}"
    bad = ret("return_error", "500", "error", {"status": "error", "found": "false", "name": "", "gdoc_id": "", "text": "",
                                               "matched_by": "none", "steps_json": "[]", "error": err},
              "Return the error with every field populated")
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "pk-catch-errors", "skip": False,
             "input": {"max_retry_count": 2, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [], "block": [bad]}
    rt = read_table()
    tryb = {"number": 0, "keyword": "try", "uuid": "pk-try", "skip": False, "input": {},
            "comment": "Monitor the lookup; on any error return a 500 with the reason.",
            "extended_input_schema": [], "extended_output_schema": [], "block": [rt, match, ai, resolve, exp, ledger, ok, catch]}
    seq = iter(range(1, 100))
    def renum(ss):
        for s in ss:
            s["number"] = next(seq); renum(s.get("block") or [])
    renum([tryb])
    trig["block"] = [tryb]
    cfg = [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
           {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
           {"account_id": None, "keyword": "application", "provider": "py_eval"},
           {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
           {"account_id": {"zip_name": "Alf's Genies/my_google_drive_account.connection.json", "name": "My Google Drive account", "folder": "Alf's Genies"}, "keyword": "application", "name": "google_drive", "provider": "google_drive", "skip_validation": False},
           {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}]
    return {"name": NAME, "description":
            "Playbook Keeper, Find playbook. POST /find {text} returns the playbook doc that governs the task (or found=false). "
            "Registry: data table playbooks. Keywords first (deterministic); ONE Model Gateway call only if no clear match; Google Drive "
            "exports the doc as text. steps_json lists each step and AI tokens for the Build Ledger. Source: ~/workato/playbook-keeper.",
            "version": 1, "private": True, "concurrency": 2, "code": trig, "config": cfg}


def api_files():
    grp = {"description": "Playbook Keeper: find the playbook doc for a task", "handle": "playbook-keeper-v1", "name": "[CMN] API | Playbook Keeper",
           "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"}
    ep = {"api_group_id": {"folder": "", "name": "[CMN] API | Playbook Keeper", "zip_name": "cmn_api_playbook_keeper.api_group.json"},
          "legacy": False, "method": "POST", "name": "Find playbook", "path": "find",
          "recipe_id": {"folder": "", "name": NAME, "zip_name": FILE}, "validate_request": False}
    return {"cmn_api_playbook_keeper.api_group.json": grp, "find_playbook.api_endpoint.json": ep}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(AIF.wrap(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FILE, recipe())
    for n, o in api_files().items():
        w(n, o)
    print("written", FILE)
