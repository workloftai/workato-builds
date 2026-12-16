#!/usr/bin/env python3
"""Recipe library | Find (16 Dec 2026, Alf: check the recipe library before acting; dazzle check every time).
API Platform POST /find {text, audience?}, sync (< 30 s). Planned with the Recipe Recipe (runs/20261216-120410-recipe-library-find-*).
  1 ACTION     read data table recipe_library (Common), seeded from ~/workato/recipe-library/library.json by seed.py
  2 WORKFLOW   Python: keyword match -> keyword_pick + the catalogue for the model
  3 AI         ONE Model Gateway call: pick the recipe (prefer the keyword pick) + dazzle check {audience, dazzle_how, format}
               (AI by Workato fallback via lib/ai_fallback.py while the gateway fails)
  4 WORKFLOW   Python: accept the model's pick only if it is a real library slug; build steps_json for the Build Ledger
  5 ACTION     Build Ledger (async) -> 200 {status, found, slug, name, project, for_what, run, wow, matched_by, audience, dazzle_how, format}
Catch: 500 with every field populated."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import prompts
import build_recipes as BR
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.expanduser("~/workato/lib"))
DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Common")
T = "receive_request"
NAME = "[CMN] API | Recipe library | Find"
FILE = "cmn_api_recipe_library_find.recipe.json"
TABLE = {"zip_name": "recipe_library.workato_db_table.json", "name": "recipe_library", "folder": ""}
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
REQ = [BR.f("text", "Text", optional=False, hint="What Alfred asked for"), BR.f("audience", "Audience", hint="Who will see it (optional)")]
RESP = ["status", "found", "slug", "name", "project", "for_what", "run", "wow", "matched_by", "audience", "dazzle_how", "format", "steps_json", "error"]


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
            "comment": "1 ACTION: read data table recipe_library (one row per recipe). Edit library.json and re-run seed.py, not here.",
            "dynamicPickListSelection": {"table_id": "recipe_library"}, "input": {"table_id": TABLE},
            "extended_input_schema": [], "extended_output_schema": [
                {"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": "rl-read-library", "skip": False}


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
            "uuid": f"rl-{alias.replace('_', '-')}"[:36], "skip": False}


def gateway_step():
    ref = json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json")))   # stable copy: wk pull renamed the AGW reference file (7 Dec)
    s = json.loads(json.dumps(ref))
    user = ("{'request' => " + rq("text") + ", 'audience' => " + rq("audience") + ", 'keyword_pick' => " + mt("keyword_pick") +
            ", 'library' => " + mt("catalogue_json") + "}.to_json")
    body = ("={'model' => '" + prompts.ROUTE + "', 'max_tokens' => " + str(prompts.PARAMS["max_tokens"]) +
            ", 'reasoning_effort' => '" + prompts.PARAMS["reasoning_effort"] + "', 'messages' => [{'role' => 'system', 'content' => '" +
            prompts.SYS + "'}, {'role' => 'user', 'content' => " + user + "}]}.to_json")
    s.update(number=0, **{"as": "ask_gateway"}, uuid="rl-ask-gateway",
             comment="3 JUDGEMENT ONLY: ONE Model Gateway call confirms the recipe and writes the dazzle check (audience, how to wow them, format), JSON out")
    s["input"]["request"]["body"] = body
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway: recipe + dazzle check"
    s["input"]["response"] = {"output_type": "json"}
    return s


def if_eq(alias, lhs, rhs, comment, block):
    return {"number": 0, "keyword": "if", "as": alias, "uuid": f"rl-{alias.replace('_', '-')}"[:36], "skip": False, "comment": comment,
            "input": {"type": "compound", "operand": "and",
                      "conditions": [{"operand": "equals_to", "lhs": "#{" + lhs + "}", "rhs": rhs, "uuid": f"rl-c-{alias.replace('_', '-')}"[:36]}]},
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
    vals = {"build": "recipe-library", "recipe_name": NAME, "job_ref": "", "started_at": "", "duration_ms": "",
            "steps_json": "#{" + rs("steps_json") + "}"}
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": "log_to_ledger",
            "uuid": "rl-log-to-ledger", "skip": False,
            "comment": "5 ACTION: log this job to the Build Ledger (async, one task): which steps were WORKFLOW, AI or ACTION, and the AI tokens",
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(BR.f(p), extends_schema=False) for p in LEDGER_PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in LEDGER_PARAMS]}


def ret(alias, code, name, vals, comment):
    r = BR.api_return(0, code, name, RESP, vals, comment)
    r["as"] = alias; r["uuid"] = f"rl-{alias.replace('_', '-')}"[:36]
    return r


def recipe():
    body_schema = json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in RESP])
    trig = BR.api_trigger(T, REQ, [{"name": "ok", "http_status_code": "200", "body_schema": body_schema},
                                   {"name": "error", "http_status_code": "500", "body_schema": body_schema}], "200 - OK")
    trig["uuid"] = "rl-api-trigger"
    match = py_step("keyword_match", "2 DETERMINISTIC: score recipes by keyword hits (longer keywords weigh more); keyword_pick + catalogue", "match.py",
                    {"rows_json": "=" + dp("workato_db_table", "read_registry", "records") + ".to_json",
                     "cols_json": json.dumps(cols()), "text": "#{" + rq("text") + "}"},
                    ["keyword_pick", "match_score", "catalogue_json", "registry_json"])
    resolve = py_step("resolve", "4 DETERMINISTIC: accept the model pick only if it is a real library slug; recipe row + dazzle check; steps for the Ledger", "resolve.py",
                      {"keyword_pick": "#{" + mt("keyword_pick") + "}", "registry_json": "#{" + mt("registry_json") + "}",
                       "gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json"},
                      ["found", "slug", "name", "project", "for_what", "run", "wow", "matched_by", "audience", "dazzle_how", "format", "steps_json"])
    ok_vals = {k: "#{" + rs(k) + "}" for k in RESP if k not in ("status", "error")}
    ok_vals.update(status="ok", error="")
    ok = ret("return_ok", "200", "ok", ok_vals, "6 Return the recipe and the dazzle check to the caller")
    ledger = ledger_step()
    err = "#{" + "_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')" + "}"
    bad_vals = {k: "" for k in RESP}
    bad_vals.update(status="error", found="false", matched_by="none", steps_json="[]", error=err)
    bad = ret("return_error", "500", "error", bad_vals, "Return the error with every field populated")
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "rl-catch-errors", "skip": False,
             "input": {"max_retry_count": 2, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [], "block": [bad]}
    tryb = {"number": 0, "keyword": "try", "uuid": "rl-try", "skip": False, "input": {},
            "comment": "Monitor the lookup; on any error return a 500 with the reason.",
            "extended_input_schema": [], "extended_output_schema": [], "block": [read_table(), match, gateway_step(), resolve, ledger, ok, catch]}
    seq = iter(range(1, 100))
    def renum(ss):
        for x in ss:
            x["number"] = next(seq); renum(x.get("block") or [])
    renum([tryb])
    trig["block"] = [tryb]
    cfg = [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
           {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
           {"account_id": None, "keyword": "application", "provider": "py_eval"},
           {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
           {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}]
    return {"name": NAME, "description":
            "Recipe library, Find. POST /find {text, audience?} returns the recipe that should make it (name, how to run it, best wow format) "
            "plus a dazzle check (audience, how to wow them, format). Keyword match first (deterministic); ONE Model Gateway call for the "
            "dazzle check; the pick is accepted only if it is a real library recipe. Source: ~/workato/recipe-library.",
            "version": 1, "private": True, "concurrency": 2, "code": trig, "config": cfg}


def api_files():
    grp = {"description": "Recipe library: which recipe should make this, and how do we dazzle the audience", "handle": "recipe-library-v1",
           "name": "[CMN] API | Recipe library", "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"}
    ep = {"api_group_id": {"folder": "", "name": "[CMN] API | Recipe library", "zip_name": "cmn_api_recipe_library.api_group.json"},
          "legacy": False, "method": "POST", "name": "Find recipe", "path": "find",
          "recipe_id": {"folder": "", "name": NAME, "zip_name": FILE}, "validate_request": False}
    return {"cmn_api_recipe_library.api_group.json": grp, "find_recipe.api_endpoint.json": ep}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(AIF.wrap(o) if n.endswith(".recipe.json") else o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FILE, recipe())
    for n, o in api_files().items():
        w(n, o)
    print("written", FILE)
