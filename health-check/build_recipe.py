#!/usr/bin/env python3
"""Health | Run everything (Workato, project Alf Builds), 9 Dec 2026. Planned with the Recipe Recipe (daily and on-demand health
check of every live build). Alf: "do we have a recipe to do a run of everything to see if it's all working / everything is connected?"
Same pattern as Ships Health: Bob's client (hc.py) builds the snapshot (it calls the Workato Developer API for recipes, last jobs and
connections, re-runs each build's saved qa.json tests and reads Bob's open alerts), the recipe judges and alerts. No AI (H01).

  Health | Run everything (API, sync): POST /health-check-v1/run {snapshot_json}
      1 ACTION    read data table health_issues (filtered in Python, G05)
      2 WORKFLOW  Python (py/checks.py, the same code hc.py runs locally): live recipe stopped, its last job failed, a connection a live
                  recipe uses is not authorised, a saved test failed, a connector or feed down (MCP sign-ins, Google tokens,
                  TRMNL panels + Strava feed, usage feed; added 14 Dec), a model/API key out of credit or expired (keys.py: the
                  jobs on it + the fallback that works today, and key errors in 24 h of logs; added 14 Dec), an open bob-alert, a daily check that has not run for 26 h
                  -> new issues, cleared issues, email text, the daily line
      3 ACTION    foreach new issue: add row (open)    4 ACTION foreach cleared issue: update row (resolved)
      5 ACTION    add the daily line to health_daily
      6 ACTION    IF new issues: email Alf (only then)   7 ACTION Build Ledger (async)   8 return 200 {status, issues_count, issues_json, health_line}
      catch: no retry (a retry re-ran add_issue and the email: duplicate rows and mails), 200 {status failed, error} (G29); daily.sh alerts
Re-run this script, wk lint, push --dry-run, push. Bob's client: hc.py."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import build_recipes as BR
DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Operations")
T = "receive_snapshot"
NAME, FILE = "[OPS] API | Health | Run everything", "ops_api_health_run_everything.recipe.json"
GMAIL_CONN = {"folder": "New project", "name": "My Gmail account", "zip_name": "New project/my_gmail_account.connection.json"}
LEDGER = {"zip_name": "Common/cmn_rf_build_ledger_log_run.recipe.json", "name": "[CMN] RF | Build Ledger | Log run", "folder": "Common", "folder_full_path": "Home/Common"}
LEDGER_PARAMS = ["build", "recipe_name", "job_ref", "started_at", "duration_ms", "steps_json"]
TABLE = {"zip_name": "health_issues.workato_db_table.json", "name": "health_issues", "folder": ""}
HTABLE = {"zip_name": "health_daily.workato_db_table.json", "name": "health_daily", "folder": ""}
RESP = ["status", "issues_count", "issues_json", "health_line", "error"]
ISSUE = ["issue_key", "issue", "since", "evidence", "fix", "first_seen"]
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


rq = lambda k: dp("workato_api_platform", T, "request", k)
cmp = lambda k: dp("py_eval", "checks", "output", k)


def cols(t=None):
    sch = json.load(open(os.path.join(OUT, (t or TABLE)["zip_name"])))["schema"]
    return {c["title"]: c["id"].replace("-", "_") for c in sch if not c.get("hidden")}


def rid_col():
    """The hidden system column that carries the record id in get_records output (keyed by field id, like the user columns)."""
    sch = json.load(open(os.path.join(OUT, TABLE["zip_name"])))["schema"]
    return [c["id"].replace("-", "_") for c in sch if c.get("hidden") and c["title"] == "Record ID"][0]


def read_table():
    props = [{"control_type": "text", "label": k, "name": v, "type": "string", "optional": True} for k, v in cols().items()]
    props.append({"control_type": "text", "label": "Record ID", "name": "Record ID", "type": "string", "optional": True})
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": "read_issues",
            "comment": "1 ACTION: read data table health_issues (filtered in Python, G05)",
            "dynamicPickListSelection": {"table_id": "health_issues"}, "input": {"table_id": TABLE, "limit": "1000"},
            "extended_input_schema": [{"control_type": "integer", "label": "Limit", "name": "limit", "type": "integer", "optional": True}], "extended_output_schema": [{"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": "hc-read-issues", "skip": False}


def py_step():
    inputs = {"snapshot_json": "#{" + rq("snapshot_json") + "}", "records_json": "=" + dp("workato_db_table", "read_issues", "records") + ".to_json",
              "cols_json": json.dumps(dict(cols(), **{"__record_id": rid_col()}))}
    in_schema = [dict(BR.f(n), parent=["code_input", "data"]) for n in inputs]
    arr = lambda n, keys: {"name": n, "label": n, "type": "array", "of": "object", "optional": True, "control_type": "text", "properties": [BR.f(k) for k in keys]}
    out_schema = [BR.f("ok"), BR.f("error"), arr("new_issues", ISSUE), arr("resolved", ["record_id", "issue_key"]), BR.f("issues_count"),
                  BR.f("issues_json"), BR.f("has_new"), BR.f("subject"), BR.f("email_body"), BR.f("health_line"), BR.f("as_of"), BR.f("steps_json")]
    return {"number": 0, "keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": "checks",
            "comment": "2 DETERMINISTIC: recipes, last jobs, connections, saved tests, connectors, API keys (credit, expiry, fallback), open alerts, daily checks; new and cleared issues, email text, daily line (no model)",
            "input": {"name": "Checks", "code": open(os.path.join(HERE, "py", "checks.py")).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs}, "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": "hc-checks", "skip": False}


def cur(line, k):
    # foreach-provider form (G32): the py_eval current_item form resolved to the FIRST item on every pass
    return "#{" + "_dp('" + json.dumps({"pill_type": "output", "provider": "foreach", "line": line, "path": [k]}) + "')" + "}"


def add_issues():
    c = cols()
    val = {k: cur("each_new", k) for k in ISSUE}
    val.update(status="open", last_seen="#{" + cmp("as_of") + "}")
    params = {c[k]: v for k, v in val.items()}
    props = [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True, "sticky": True, "type": "string"} for k in val]
    add = {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "add_issue",
           "comment": "3 ACTION: one row per NEW issue (status open)", "dynamicPickListSelection": {"table_id": "health_issues"},
           "input": {"table_id": TABLE, "output_format": "field_name_to_value", "parameters": params},
           "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object", "properties": props}],
           "extended_output_schema": [], "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{v}" for v in params],
           "uuid": "hc-add-issue", "skip": False}
    return {"number": 0, "keyword": "foreach", "as": "each_new", "repeat_mode": "simple", "clear_scope": "false", "input": {},
            "source": "#{" + cmp("new_issues") + "}", "uuid": "hc-each-new", "skip": False, "comment": "3 CONTROL: new issues only", "block": [add]}


def resolve_issues():
    c = cols()
    vals = {"status": "resolved", "last_seen": "#{" + cmp("as_of") + "}"}
    upd = {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "update_record", "as": "resolve_issue",
           "comment": "4 ACTION: mark a cleared issue resolved", "dynamicPickListSelection": {"table_id": "health_issues"},
           "input": {"table_id": TABLE, "record_id": cur("each_resolved", "record_id"), "parameters": {c[k]: v for k, v in vals.items()}},
           "extended_input_schema": [{"extends_schema": False, "label": "Update record fields with new inputs", "name": "parameters", "type": "object",
                                      "properties": [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True,
                                                      "sticky": True, "type": "string"} for k in vals]}],
           "extended_output_schema": [], "visible_config_fields": ["table_id", "record_id", "parameters"] + [f"parameters.{c[k]}" for k in vals],
           "uuid": "hc-resolve-issue", "skip": False}
    return {"number": 0, "keyword": "foreach", "as": "each_resolved", "repeat_mode": "simple", "clear_scope": "false", "input": {},
            "source": "#{" + cmp("resolved") + "}", "uuid": "hc-each-resolved", "skip": False, "comment": "4 CONTROL: issues no longer present", "block": [upd]}


def email_if_new():
    mail = {"number": 0, "keyword": "action", "provider": "gmail", "name": "send_mail", "as": "email_alf", "uuid": "hc-email-alf", "skip": False,
            "comment": "6 ACTION: email Alf what is broken (text built in Python, no AI)",
            "input": {"to": "you@example.com", "email_type": "text", "subject": "#{" + cmp("subject") + "}", "body": "#{" + cmp("email_body") + "}"},
            "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["to", "email_type", "subject", "body"]}
    return {"number": 0, "keyword": "if", "as": "if_new", "uuid": "hc-if-new", "skip": False, "comment": "CONTROL: only email when something NEW is wrong",
            "input": {"type": "compound", "operand": "and", "conditions": [{"operand": "equals_to", "lhs": "#{" + cmp("has_new") + "}", "rhs": "true", "uuid": "hc-c-new"}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": [mail]}


def ledger():
    vals = {"build": "health-check", "recipe_name": NAME, "job_ref": JOB_ID, "started_at": "", "duration_ms": "", "steps_json": "#{" + cmp("steps_json") + "}"}
    return {"number": 0, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": "log_to_ledger",
            "uuid": "hc-log-to-ledger", "skip": False, "comment": "7 ACTION: log this job to the Build Ledger (async, one task)",
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(BR.f(p), extends_schema=False) for p in LEDGER_PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in LEDGER_PARAMS]}


def add_health():
    c = cols(HTABLE)
    val = {"date": "#{" + cmp("as_of") + "}", "line": "#{" + cmp("health_line") + "}", "issues_count": "#{" + cmp("issues_count") + "}"}
    params = {c[k]: v for k, v in val.items()}
    props = [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True, "sticky": True, "type": "string"} for k in val]
    return {"number": 0, "keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": "add_health",
            "comment": "5 ACTION: store the daily health line", "dynamicPickListSelection": {"table_id": "health_daily"},
            "input": {"table_id": HTABLE, "output_format": "field_name_to_value", "parameters": params},
            "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object", "properties": props}],
            "extended_output_schema": [], "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{v}" for v in params],
            "uuid": "hc-add-health", "skip": False}


def ret(alias, vals, comment):
    r = BR.api_return(0, "200", "ok", RESP, vals, comment); r["as"] = alias; r["uuid"] = f"hc-{alias.replace('_', '-')}"[:36]; return r


def recipe():
    trig = BR.api_trigger(T, [BR.f("snapshot_json", "Snapshot JSON", optional=False)], [{"name": "ok", "http_status_code": "200",
        "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"} for k in RESP])}], "200 - OK")
    trig["uuid"] = "hc-api-trigger"
    valid = {"number": 0, "keyword": "if", "as": "if_valid", "uuid": "hc-if-valid", "skip": False, "comment": "CONTROL: snapshot usable? (a formula)",
             "input": {"type": "compound", "operand": "and", "conditions": [{"operand": "equals_to", "lhs": "#{" + cmp("ok") + "}", "rhs": "true", "uuid": "hc-c-valid"}]},
             "extended_input_schema": [], "extended_output_schema": [],
             "block": [add_issues(), resolve_issues(), add_health(), email_if_new(), ledger(),
                       ret("return_ok", {"status": "done", "issues_count": "#{" + cmp("issues_count") + "}", "issues_json": "#{" + cmp("issues_json") + "}",
                                         "health_line": "#{" + cmp("health_line") + "}", "error": ""}, "8 Return the issues and the health line"),
                       {"number": 0, "keyword": "else", "uuid": "hc-else-invalid", "skip": False, "input": {}, "extended_input_schema": [], "extended_output_schema": [],
                        "block": [ret("return_invalid", {"status": "failed", "issues_count": "", "issues_json": "", "health_line": "", "error": "#{" + cmp("error") + "}"},
                                      "Bad snapshot: say why")]}]}
    err = "#{_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')}"
    catch = {"number": 0, "keyword": "catch", "as": "catch_errors", "uuid": "hc-catch-errors", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 3}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [ret("return_error", {"status": "failed", "issues_count": "", "issues_json": "", "health_line": "", "error": err}, "Any error: reported, not retried (a retry would duplicate rows and emails)")]}
    tryb = {"number": 0, "keyword": "try", "uuid": "hc-try", "skip": False, "input": {}, "comment": "Monitor the whole check",
            "extended_input_schema": [], "extended_output_schema": [], "block": [read_table(), py_step(), valid, catch]}
    seq = iter(range(1, 200))

    def renum(ss):
        for s in ss:
            s["number"] = next(seq); renum(s.get("block") or [])
    renum([tryb])
    trig["block"] = [tryb]
    return {"name": NAME, "version": 1, "private": True, "concurrency": 1, "code": trig,
            "description": "Health, Run everything (daily and on demand). Judges Bob's snapshot of every live Workato build (running, last job, "
                           "connections, saved tests, connectors and feeds, API keys, open alerts, daily checks), records problems in health_issues and the day's line in "
                           "health_daily. Emails Alf only when something new breaks. No AI. Source: ~/workato/health-check.",
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"account_id": GMAIL_CONN, "keyword": "application", "provider": "gmail", "skip_validation": False},
                       {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}]}


if __name__ == "__main__":
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(FILE, recipe())
    w("ops_api_health_check.api_group.json", {"description": "Bob: daily and on-demand health check of every live Workato build", "handle": "health-check-v1", "name": "[OPS] API | Health Check",
                                          "soap": False, "soap_config": None, "use_prefix": True, "version": "1.0"})
    w("run_health_check.api_endpoint.json", {"api_group_id": {"folder": "", "name": "[OPS] API | Health Check", "zip_name": "ops_api_health_check.api_group.json"},
                                               "legacy": False, "method": "POST", "name": "Run health check", "path": "run",
                                            "recipe_id": {"folder": "", "name": NAME, "zip_name": FILE}, "validate_request": False})
    print("written", FILE)
