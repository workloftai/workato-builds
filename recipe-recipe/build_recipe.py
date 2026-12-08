#!/usr/bin/env python3
"""Recipe Recipe: the house planning step Bob runs before building ANY Workato recipe.
API Platform POST /plan {job, systems, volume, notes}
  1 read data table recipe_guidance (best practices + our gotchas; one row per rule)
  2 Python (deterministic): pick the rules that apply, read the job for rule-like signals, suggest a trigger
  3 HTTP -> Model Gateway (judgement only): design the blueprint as JSON
  4 Python (deterministic): enforce the house rules on the blueprint, cost estimate, render markdown
  5 return 200 JSON
Writes into $WK_PROJECT_DIR/$WK_FOLDER/. Then: wk lint, push --dry-run, push."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, ".."))
import prompts
from lib import workato_json as BR   # api_trigger, api_return, f, template
from lib import ledger   # Build Ledger step (G25)
DEV = os.environ.get("WK_PROJECT_DIR", os.path.expanduser("~/wk-project"))   # your linked wk project
OUT = os.path.join(DEV, os.environ.get("WK_FOLDER", "Builds"))   # the Workato project folder
T = "receive_request"
NAME = "Recipe Recipe"
FILE = "recipe_recipe.recipe.json"
TABLE = {"zip_name": "recipe_guidance.workato_db_table.json", "name": "recipe_guidance", "folder": ""}
GW_CONN = {"folder": "", "name": "Workato AI Gateway", "zip_name": "workato_ai_gateway.connection.json"}
REQ = [BR.f("job", "Job", optional=False, hint="What the recipe must do, in plain English"),
       BR.f("systems", "Systems", hint="Apps involved, e.g. Zendesk, Slack"), BR.f("volume", "Volume", hint="e.g. 200/day"),
       BR.f("notes", "Notes")]
RESP = ["status", "parse_ok", "blueprint_md", "blueprint_json", "checks", "rule_count", "model",
        "prompt_tokens", "completion_tokens", "reasoning_tokens", "gateway_latency_ms"]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


rq = lambda k: dp("workato_api_platform", T, "request", k)
sel = lambda k: dp("py_eval", "select_guidance", "output", k)


def cols():
    sch = json.load(open(os.path.join(OUT, TABLE["zip_name"])))["schema"]
    return {c["title"]: c["id"].replace("-", "_") for c in sch if not c.get("hidden")}


def read_table():
    props = [{"control_type": "text", "label": k, "name": v, "type": "string", "optional": True} for k, v in cols().items()]
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": "read_guidance",
            "comment": "1 GUIDANCE: read data table recipe_guidance (one row per best practice or gotcha). Add rows there, not here.",
            "dynamicPickListSelection": {"table_id": "recipe_guidance"}, "input": {"table_id": TABLE},
            "extended_input_schema": [], "extended_output_schema": [
                {"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": "rr-read-guidance", "skip": False}


def py_step(num, alias, comment, code_file, inputs, outs):
    in_schema = [dict(BR.f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [BR.f(n) for n in outs]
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
            "uuid": f"rr-{alias.replace('_', '-')}"[:36], "skip": False}


def gateway_step(num):
    ref = BR.template("gateway_http_step.json")
    s = json.loads(json.dumps(ref))
    user = ("{'job' => " + rq("job") + ", 'systems' => " + rq("systems") + ", 'volume' => " + rq("volume") +
            ", 'notes' => " + rq("notes") + ", 'signals' => " + sel("signals_json") + ", 'trigger_hint' => " + sel("trigger_hint") +
            ", 'guidance' => " + sel("rules_for_ai") + "}.to_json")
    body = ("={'model' => '" + prompts.ROUTE + "', 'max_tokens' => " + str(prompts.PARAMS["max_tokens"]) +
            ", 'reasoning_effort' => '" + prompts.PARAMS["reasoning_effort"] + "', 'messages' => [{'role' => 'system', 'content' => '" +
            prompts.SYS + "'}, {'role' => 'user', 'content' => " + user + "}]}.to_json")
    s.update(number=num, **{"as": "ask_gateway"}, uuid="rr-ask-gateway",
             comment="3 JUDGEMENT ONLY: Model Gateway designs the blueprint (steps tagged FORMULA / AI), JSON out")
    s["input"]["request"]["body"] = body
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = "Ask Model Gateway for the blueprint"
    s["input"]["response"] = {"output_type": "json"}
    return s


def recipe():
    trig = BR.api_trigger(T, REQ, [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in RESP])}], "200 - OK")
    trig["uuid"] = "rr-api-trigger"
    select = py_step(2, "select_guidance", "2 DETERMINISTIC: pick the rules that apply, read the job for rule-like signals, suggest a trigger",
                     "select.py", {"rows_json": "=" + dp("workato_db_table", "read_guidance", "records") + ".to_json",
                                   "cols_json": json.dumps(cols()), "job": "#{" + rq("job") + "}", "systems": "#{" + rq("systems") + "}",
                                   "volume": "#{" + rq("volume") + "}", "notes": "#{" + rq("notes") + "}"},
                     ["rules_for_ai", "rules_json", "rule_count", "signals_json", "trigger_hint"])
    finish = py_step(4, "check_and_render", "4 DETERMINISTIC: enforce the house rules on the blueprint, estimate cost, render markdown",
                     "finish.py", {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json",
                                   "rules_json": "#{" + sel("rules_json") + "}", "signals_json": "#{" + sel("signals_json") + "}",
                                   "trigger_hint": "#{" + sel("trigger_hint") + "}", "volume": "#{" + rq("volume") + "}"},
                     ["parse_ok", "blueprint_md", "blueprint_json", "checks", "model", "prompt_tokens", "completion_tokens",
                      "reasoning_tokens", "gateway_latency_ms"])
    fin = lambda k: "#{" + dp("py_eval", "check_and_render", "output", k) + "}"
    vals = {"status": "ok", "rule_count": "#{" + sel("rule_count") + "}", **{k: fin(k) for k in RESP if k not in ("status", "rule_count")}}
    ret = BR.api_return(7, "200", "ok", RESP, vals, "7 Return the blueprint to the caller (Bob)")
    ret["uuid"] = "rr-api-return"
    rt = read_table(); rt["number"] = 1
    lsteps = py_step(5, "ledger_steps", "5 DETERMINISTIC: list the steps, real AI tokens and chars for the Build Ledger", "ledger_steps.py",
                     {"rows_json": "=" + dp("workato_db_table", "read_guidance", "records") + ".to_json", "job": "#{" + rq("job") + "}",
                      "rules_json": "#{" + sel("rules_json") + "}", "signals_json": "#{" + sel("signals_json") + "}",
                      "blueprint_json": fin("blueprint_json"), "blueprint_md": fin("blueprint_md"),
                      "prompt_tokens": fin("prompt_tokens"), "completion_tokens": fin("completion_tokens")}, ["steps_json"])
    lg = ledger.ledger_step("recipe-recipe", NAME, "#{" + dp("py_eval", "ledger_steps", "output", "steps_json") + "}", "rr-log-to-ledger",
                            "6 ACTION: log this job to the Build Ledger (async, one task): WORKFLOW / AI / ACTION steps and the real AI tokens", 6)
    trig["block"] = [rt, select, gateway_step(3), finish, lsteps, lg, ret]
    cfg = [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
           {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
           {"account_id": None, "keyword": "application", "provider": "py_eval"},
           {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}, ledger.FN_CONFIG]
    return {"name": NAME, "description":
            "Bob runs this before building any Workato recipe. POST /plan {job, systems, volume, notes} returns a blueprint: trigger, "
            "steps tagged FORMULA or AI, error handling, config, cost, open questions. Guidance lives in data table recipe_guidance "
            "(one row per rule). Model Gateway does the design judgement only; Python enforces the house rules. Source: workato-builds/recipe-recipe.",
            "version": 1, "private": True, "concurrency": 2, "code": trig, "config": cfg}


if __name__ == "__main__":
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FILE, recipe())
    grp = {"folder": "", "name": "Recipe Recipe API", "zip_name": "recipe_recipe_api.api_group.json"}
    w("recipe_recipe_api.api_group.json", {"description": "Bob's planning step before any recipe build", "handle": "recipe-recipe-v1",
        "name": "Recipe Recipe API", "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    w("recipe_recipe_plan.api_endpoint.json", {"api_group_id": grp, "legacy": False, "method": "POST", "name": "Plan", "path": "plan",
        "recipe_id": {"folder": "", "name": NAME, "zip_name": FILE}, "validate_request": False})
    print("wrote", OUT)
