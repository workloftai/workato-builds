#!/usr/bin/env python3
"""Disco Dojo (17 Dec 2026, Alf: "let's make this a sales tool built by you and workato recipes"). Blueprint: Recipe Recipe run
~/workato/recipe-recipe/runs/20261217-091240-discovery-dojo-*.json; design agreed on Telegram (31771). Project Dojo, four recipes:

[DJ] API | Disco Dojo | New prospect   POST /prospect {product, industry, difficulty, language?} (sync, ~5-15 s)
  1 Python (deterministic): check the request, build the ONE persona request (public product context only, fictional company)
  2 IF ok: 3 HTTP -> Model Gateway (JUDGEMENT: invent the prospect; AI by Workato fallback, lib/ai_fallback.py)
           4 Python: parse + validate the persona, write the voice agent's prompt and the 3-line brief (rules fixed in code)
           5 IF persona ok: 6 call [DJ] LF | Disco Dojo | VPS call -> render service /dojo/agent (PATCH the ElevenLabs agent)
           7 Build Ledger
  8 Python: one answer from whichever step stopped   9 IF ready: add the prospect to dojo_prospects   10 return
[DJ] WH | Disco Dojo | Score call   ElevenLabs post-call webhook (workspace webhook, ?s=<secret>, G116)
  1-2 read dojo_rubric + dojo_prospects   3 Python: guard, pick the prospect, count everything with one right answer
  4 IF allowed: 5 HTTP -> Model Gateway (JUDGEMENT: score against the house rules)   6 Python: keep only real quotes, scorecard
                7 add to dojo_sessions   8 call VPS /dojo/notify (Telegram; chat 1 = test, G119)   9 Build Ledger
[DJ] SCH | Disco Dojo | Weekly progress   Fridays 17:00 UK: read dojo_sessions, Python trend per rule, IF any: Telegram. No AI.
[DJ] LF | Disco Dojo | VPS call   recipe function: POST render service <path> with a JSON body (G15: the one connection that reaches the
  VPS; the ElevenLabs key and Bob's bot token stay on the VPS, never in Workato).

Secrets: the webhook secret comes from ~/workato/discovery-dojo/.env (run under envq). Writes into ~/workato/wk-dev/Dojo/."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.expanduser("~/workato/lib"))
sys.path.insert(0, os.path.expanduser("~/workato/call-followup"))
import ledger  # noqa: E402
import build_recipes as BR  # noqa: E402

DEV = os.path.expanduser("~/workato/wk-dev")
OUT = os.path.join(DEV, "Dojo")
ST = json.load(open(os.path.join(HERE, "setup_state.json")))
SECRET = os.environ.get("DOJO_WEBHOOK_SECRET") or sys.exit("run under envq: DOJO_WEBHOOK_SECRET missing")
ALF = "<your-telegram-chat-id>"
PROSPECT = ("[DJ] API | Disco Dojo | New prospect", "dj_api_disco_dojo_new_prospect.recipe.json")
SCORE = ("[DJ] WH | Disco Dojo | Score call", "dj_wh_disco_dojo_score_call.recipe.json")
WEEKLY = ("[DJ] SCH | Disco Dojo | Weekly progress", "dj_sch_disco_dojo_weekly_progress.recipe.json")
VPS = ("[DJ] LF | Disco Dojo | VPS call", "dj_lf_disco_dojo_vps_call.recipe.json")
GROUP = ("[DJ] API | Dojo", "dj_api_dojo.api_group.json")
GWATCH = ("[GW] SCH | Model Gateway watch", "gw_sch_model_gateway_watch.recipe.json")
DRILL = ("[DJ] API | Disco Dojo | New drill", "dj_api_disco_dojo_new_drill.recipe.json")
DRILL_OUT = ["status", "drill_id", "level", "rounds", "brief", "talk_url", "error"]
RS_CONN = {"folder": "Animate story POC", "name": "Render service", "zip_name": "Animate story POC/render_service.connection.json"}
GW_CONN = {"folder": "AGW", "name": "Workato AI Gateway", "zip_name": "AGW/workato_ai_gateway.connection.json"}
PROSPECT_OUT = ["status", "prospect_id", "company", "persona", "brief", "talk_url", "error"]
U = lambda alias: f"dj-{alias.replace('_', '-')}"[:36]


def dp(provider, line, *path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": list(path)}) + "')"


def pill(provider, line, *path):
    return "#{" + dp(provider, line, *path) + "}"


def f(name, label=None, typ="string", optional=True):
    return {"name": name, "label": label or name.replace("_", " ").capitalize(), "type": typ,
            "control_type": "number" if typ == "integer" else "text", "optional": optional}


py = lambda alias, k: pill("py_eval", alias, "output", k)
JOB = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"
NOW = "=now.in_time_zone('Europe/London').strftime('%Y-%m-%d %H:%M')"


def table(name):
    return {"zip_name": f"{name}.workato_db_table.json", "name": name, "folder": ""}


def cols(name):
    sch = json.load(open(os.path.join(OUT, f"{name}.workato_db_table.json")))["schema"]
    return {c["title"]: c["id"].replace("-", "_") for c in sch if not c.get("hidden")}


def py_step(alias, comment, code_file, inputs, outs):
    in_schema = [dict(f(n), parent=["code_input", "data"]) for n in inputs]
    out_schema = [f(n) for n in outs]
    return {"keyword": "action", "provider": "py_eval", "name": "invoke_custom_py_code", "as": alias, "comment": comment,
            "input": {"name": alias.replace("_", " ").capitalize(), "code": open(os.path.join(HERE, "py", code_file)).read(),
                      "code_input": {"schema": json.dumps(in_schema), "data": inputs},
                      "code_output_schema_json": json.dumps(out_schema)},
            "extended_input_schema": [{"control_type": "form-schema-builder", "label": "Input fields", "name": "code_input",
                "optional": True, "override": True, "sticky": True, "type": "object",
                "properties": [{"control_type": "text", "extends_schema": True, "label": "Schema", "name": "schema", "type": "string"},
                               {"label": "Data", "name": "data", "type": "object", "properties": in_schema}]}],
            "extended_output_schema": [{"label": "Output", "name": "output", "type": "object", "properties": out_schema}],
            "uuid": U(alias), "skip": False}


def read_table(alias, name, comment):
    props = [{"control_type": "text", "label": k, "name": v, "type": "string", "optional": True} for k, v in cols(name).items()]
    return {"keyword": "action", "provider": "workato_db_table", "name": "get_records", "as": alias, "comment": comment,
            "dynamicPickListSelection": {"table_id": name}, "input": {"table_id": table(name), "limit": "1000"},
            "extended_input_schema": [], "extended_output_schema": [
                {"label": "Records", "name": "records", "type": "array", "of": "object", "properties": props}],
            "uuid": U(alias), "skip": False}


def add_record(alias, name, values, comment):
    c = cols(name)
    props = [{"control_type": "text", "extends_schema": False, "label": k, "name": c[k], "optional": True, "sticky": True,
              "type": "string"} for k in values]
    return {"keyword": "action", "provider": "workato_db_table", "name": "add_record", "as": alias, "comment": comment,
            "dynamicPickListSelection": {"table_id": name},
            "input": {"output_format": "field_name_to_value", "table_id": table(name), "parameters": {c[k]: v for k, v in values.items()}},
            "extended_input_schema": [{"extends_schema": False, "label": "New record fields", "name": "parameters", "type": "object",
                                       "properties": props}],
            "extended_output_schema": [{"extends_schema": False, "label": "Record", "name": "record", "type": "object",
                                        "properties": [{"control_type": "text", "extends_schema": False, "label": "Record ID",
                                                        "name": "Record ID", "type": "string"}]}],
            "visible_config_fields": ["table_id", "output_format", "parameters"] + [f"parameters.{c[k]}" for k in values],
            "uuid": U(alias), "skip": False}


def if_eq(alias, lhs, rhs, comment, block, operand="equals_to"):
    return {"keyword": "if", "as": alias, "comment": comment, "uuid": U(alias), "skip": False,
            "input": {"type": "compound", "operand": "and",
                      "conditions": [{"operand": operand, "lhs": lhs, "rhs": rhs, "uuid": U("c-" + alias)}]},
            "extended_input_schema": [], "extended_output_schema": [], "block": block}


def gateway_step(alias, body_pill, comment, name):
    s = copy.deepcopy(json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json"))))
    s.update(**{"as": alias}, uuid=U(alias), comment=comment)
    s["input"]["request"]["body"] = "=" + body_pill
    s["input"]["request"]["url"] = "https://ai.workato.com/v1/chat/completions"
    s["input"]["request_name"] = name
    s["input"]["response"] = {"output_type": "json"}
    return s


def call_vps(alias, path, body_value, comment):
    return {"keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe", "as": alias, "comment": comment,
            "dynamicPickListSelection": {"flow_id": VPS[0]},
            "input": {"flow_id": {"folder": "", "name": VPS[0], "zip_name": VPS[1]},
                      "parameters": {"path": path, "body_json": body_value}},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(f("path", "Path", optional=False), extends_schema=False),
                                                      dict(f("body_json", "Body JSON", optional=False), extends_schema=False)]}],
            "extended_output_schema": [{"label": "Result", "name": "result", "type": "object",
                                        "properties": [f("status", optional=False), f("result_json"), f("error")]}],
            "visible_config_fields": ["flow_id", "parameters", "parameters.path", "parameters.body_json"],
            "uuid": U(alias), "skip": False}


def number(trig):
    n = iter(range(1, 300))

    def walk(s):
        for b in s.get("block", []) or []:
            b["number"] = next(n)
            walk(b)
    walk(trig)


def stop(alias, reason_formula, comment):
    return {"keyword": "stop", "as": alias, "uuid": U(alias), "skip": False, "comment": comment,
            "input": {"stop_with_error": "true", "stop_reason": reason_formula}, "extended_input_schema": [],
            "extended_output_schema": [], "visible_config_fields": ["stop_with_error", "stop_reason"]}


# ---------------------------------------------------------------- [DJ] LF | Disco Dojo | VPS call
def vps_recipe():
    params = [f("path", "Path", optional=False), f("body_json", "Body JSON", optional=False)]
    result = [f("status", optional=False), f("result_json"), f("error")]
    prm = lambda k: dp("workato_recipe_function", "trigger", "parameters", k)
    http = copy.deepcopy(json.load(open(os.path.expanduser("~/workato/lib/gateway_http_step.json"))))
    http.update(**{"as": "vps_call"}, uuid="dj-vps-call",
                comment="1 ACTION: POST the render service on the VPS (/dojo/agent or /dojo/notify). The ElevenLabs key and Bob's bot "
                        "token live there, never in Workato.")
    http["input"] = {"request_name": "Render service (Dojo)", "disable_retries": "false", "wait_for_response": "true",
                     "request": {"method": "POST", "url": "#{" + prm("path") + "}", "content_type": "application/json",
                                 "body": "=" + prm("body_json")},
                     "response": {"output_type": "json"}}

    def ret(alias, values, comment):
        props = [dict(x) for x in result]
        return {"keyword": "action", "provider": "workato_recipe_function", "name": "return_result", "as": alias,
                "comment": comment, "input": {"result": values},
                "extended_input_schema": [{"label": "Result", "name": "result", "type": "object", "properties": props}],
                "extended_output_schema": [{"label": "Result", "name": "result", "type": "object", "properties": props}],
                "visible_config_fields": ["result", "result.status", "result.result_json", "result.error"],
                "uuid": U(alias), "skip": False}
    msg = "_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_vps\",\"path\":[\"message\"]}')"
    catch = {"keyword": "catch", "as": "catch_vps", "uuid": "dj-catch-vps", "skip": False,
             "input": {"max_retry_count": 2, "retry_interval": 3}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [ret("return_failed", {"status": "failed", "result_json": "", "error": "=" + msg + ".to_s[0, 500]"},
                           "Report the failure to the caller")]}
    tryb = {"keyword": "try", "as": "try_vps", "uuid": "dj-try-vps", "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "Retry a flaky call twice, then report it",
            "block": [http, ret("return_ok", {"status": "ok", "result_json": "=" + dp("rest", "vps_call", "body") + ".to_json", "error": ""},
                                "2 Return the VPS answer as JSON"), catch]}
    trig = {"number": 0, "keyword": "trigger", "provider": "workato_recipe_function", "name": "execute", "as": "trigger",
            "uuid": "dj-vps-trigger", "skip": False,
            "input": {"parameters_schema_json": json.dumps(params), "result_schema_json": json.dumps(result)},
            "extended_input_schema": [], "extended_output_schema": [{"label": "Parameters", "name": "parameters", "type": "object",
                                                                    "properties": [dict(p) for p in params]}],
            "block": [tryb]}
    number(trig)
    return {"name": VPS[0], "description": "Calls the render service on the VPS for Disco Dojo: /dojo/agent loads a persona into "
            "the ElevenLabs voice agent, /dojo/notify sends Alf a Telegram message. Keys stay on the VPS.", "version": 1,
            "private": True, "concurrency": 2, "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False},
                       {"account_id": RS_CONN, "keyword": "application", "provider": "rest", "skip_validation": False}]}


# ---------------------------------------------------------------- [DJ] API | Disco Dojo | New prospect
def prospect_recipe():
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    trig = BR.api_trigger("receive_request",
                          [{"name": k, "type": "string", "optional": k != "product", "control_type": "text",
                            "label": k.capitalize(), "hint": h} for k, h in
                           (("product", "enterprise mcp, model gateway, ai control plane or agent studio (mcp, gateway, genie work too)"),
                            ("industry", "e.g. manufacturing, retail, logistics"), ("difficulty", "easy, medium or hard"),
                            ("language", "en (de and sv later)"),
                            ("chat", "Telegram chat id to send the call pack PDF to (empty = render only, 1 = test)"))],
                          [{"name": "ok", "http_status_code": "200",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"}
                                                       for k in PROSPECT_OUT])}],
                          "200 - OK")
    trig["uuid"] = "dj-api-trigger"
    prep = py_step("prep", "1 DETERMINISTIC: check product, industry and difficulty; build the ONE persona request (public product "
                   "context only, a made-up company)", "prospect_prep.py",
                   {"product": rq("product"), "industry": rq("industry"), "difficulty": rq("difficulty"), "language": rq("language")},
                   ["ok", "error", "request_json", "product", "industry", "difficulty", "language", "prospect_id", "created"])
    gw = gateway_step("ask_gateway", dp("py_eval", "prep", "output", "request_json"),
                      "3 JUDGEMENT ONLY: invent the fictional prospect (company, buyer, systems, 3 hidden pains, objections) as JSON",
                      "Invent the Dojo prospect (Model Gateway)")
    fin = py_step("finish", "4 DETERMINISTIC: parse and validate the persona; write the voice agent's prompt (behaviour rules fixed "
                  "here, not by the AI) and the 3-line brief", "prospect_finish.py",
                  {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json"},
                  ["ok", "error", "agent_body_json", "brief", "company", "persona", "gender", "prospect_json", "steps_json"])
    fo = lambda k: py("finish", k)
    agent = call_vps("load_agent", "/dojo/agent", fo("agent_body_json"),
                     "6 ACTION: load the persona into the ElevenLabs voice agent (PATCH on the VPS) and get the talk link")
    lg = ledger.ledger_step("discovery-dojo", PROSPECT[0], fo("steps_json"), "dj-p-log-to-ledger",
                            "7 ACTION: log this job to the Build Ledger (async)")
    has_persona = if_eq("if_persona", fo("ok"), "yes", "5 CONTROL: only a valid persona goes to the voice agent", [agent])
    ok = if_eq("if_ok", py("prep", "ok"), "yes", "2 CONTROL: a valid request goes on to the model", [gw, fin, has_persona, lg])
    resp = py_step("respond", "8 DETERMINISTIC: one answer from whichever step stopped the run", "prospect_respond.py",
                   {"prep_ok": py("prep", "ok"), "prep_error": py("prep", "error"), "fin_ok": fo("ok"), "fin_error": fo("error"),
                    "vps_result_json": "=" + dp("workato_recipe_function", "load_agent", "result") + ".to_json",
                    "prospect_id": py("prep", "prospect_id"), "chat": rq("chat")},
                   ["status", "error", "talk_url", "pack_body_json"])
    store = if_eq("if_ready", py("respond", "status"), "ok", "9 CONTROL: store only a prospect the agent really took",
                  [add_record("store_prospect", "dojo_prospects",
                              {"prospect_id": py("prep", "prospect_id"), "created": py("prep", "created"), "product": py("prep", "product"),
                               "industry": py("prep", "industry"), "difficulty": py("prep", "difficulty"), "company": fo("company"),
                               "persona": fo("persona"), "brief": fo("brief"), "prospect_json": fo("prospect_json"),
                               "talk_url": py("respond", "talk_url"), "status": "ready", "job_id": JOB},
                              "9a ACTION: add the prospect to dojo_prospects (the scorer reads the newest ready one)"),
                   call_vps("send_pack", "/dojo/pack", py("respond", "pack_body_json"),
                            "9b ACTION: render the call pack PDF on the VPS (Alf's large-type format, locked in code) and send it "
                            "to the chat; returns at once, the PDF follows in ~15 s")])
    ret = BR.api_return(0, "200", "ok", PROSPECT_OUT,
                        {"status": py("respond", "status"), "prospect_id": py("prep", "prospect_id"), "company": fo("company"),
                         "persona": fo("persona"), "brief": fo("brief"), "talk_url": py("respond", "talk_url"),
                         "error": py("respond", "error")},
                        "10 RESPONSE: the brief, the talk link, or the reason it failed")
    ret.update(**{"as": "return_ok"}, uuid="dj-return-ok")
    msg = "_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')"
    bad = BR.api_return(0, "200", "ok", PROSPECT_OUT, {"status": "failed", "error": "=" + msg + ".to_s[0, 500]"},
                        "On error: answer 200 failed + the reason (G29), then fail the job")
    bad.update(**{"as": "return_failed"}, uuid="dj-return-failed")
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": "dj-catch-errors", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [bad, stop("stop_failed", "=('Dojo prospect failed: ' + " + msg + ".to_s)[0, 900]",
                                 "Then fail the job so the daily Health check sees it")]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": "dj-try-pipeline", "skip": False, "input": {},
            "comment": "Monitor the pipeline; on an unexpected error answer 200 failed with the reason.",
            "extended_input_schema": [], "extended_output_schema": [], "block": [prep, ok, resp, store, ret, catch]}
    trig["block"] = [tryb]
    number(trig)
    return {"name": PROSPECT[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Disco Dojo: POST /prospect {product, industry, difficulty}. One AI call invents a fictional prospect; Python "
                           "fixes the persona's behaviour rules and loads it into the ElevenLabs voice agent; returns the brief and the "
                           "talk link. Source: ~/workato/discovery-dojo.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
                       ledger.FN_CONFIG]}


# ---------------------------------------------------------------- [DJ] API | Disco Dojo | New drill
def drill_recipe():
    """17 Dec 2026 (Alf: "the guy gives me a scenario and I say which product aligns ... easy, medium, medium hard, hard").
    Blueprint: recipe-recipe/runs/20261217-132407-disco-dojo-solution-matching-drill-voice.json."""
    rq = lambda k: "#{" + dp("workato_api_platform", "receive_request", "request", k) + "}"
    trig = BR.api_trigger("receive_request",
                          [{"name": k, "type": "string", "optional": True, "control_type": "text", "label": k.capitalize(), "hint": h}
                           for k, h in (("level", "easy, medium, medium-hard or hard (default medium)"),
                                        ("area", "optional product area, e.g. governance, agentic, mcp, data, integration"),
                                        ("rounds", "3 to 10 (default 8)"),
                                        ("chat", "Telegram chat id for the talk link (empty = none, 1 = test)"))],
                          [{"name": "ok", "http_status_code": "200",
                            "body_schema": json.dumps([{"name": k, "type": "string", "optional": k != "status", "control_type": "text"}
                                                       for k in DRILL_OUT])}],
                          "200 - OK")
    trig["uuid"] = "dj-d-api-trigger"
    rc = read_table("read_catalogue", "dojo_catalogue", "1 ACTION: read the product cards (the right answers, from the Workato docs)")
    rs = read_table("read_sessions", "dojo_sessions", "2 ACTION: read past sessions (drill results drive the spaced repetition)")
    prep = py_step("drill_prep", "3 DETERMINISTIC: check level, area and rounds; pick the products (missed last time = 3x as likely); "
                   "build the ONE scenario request", "drill_prep.py",
                   {"level": rq("level"), "area": rq("area"), "rounds": rq("rounds"),
                    "catalogue_json": "=" + dp("workato_db_table", "read_catalogue", "records") + ".to_json",
                    "catalogue_cols_json": json.dumps(cols("dojo_catalogue")),
                    "sessions_json": "=" + dp("workato_db_table", "read_sessions", "records") + ".to_json",
                    "sessions_cols_json": json.dumps(cols("dojo_sessions"))},
                   ["ok", "error", "request_json", "drill_id", "created", "level", "area", "rounds", "picks_json"])
    pp = lambda k: py("drill_prep", k)
    gw = gateway_step("ask_gateway", dp("py_eval", "drill_prep", "output", "request_json"),
                      "5 JUDGEMENT ONLY: write one buyer scenario per product, never naming it", "Write the drill scenarios (Model Gateway)")
    fin = py_step("drill_finish", "6 DETERMINISTIC: parse the scenarios, drop any that gives the product away, build the quizmaster "
                  "prompt (quiz rules fixed here, not by the AI)", "drill_finish.py",
                  {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "picks_json": pp("picks_json"),
                   "level": pp("level"), "area": pp("area")},
                  ["ok", "error", "agent_body_json", "rounds_json", "brief", "steps_json"])
    fo = lambda k: py("drill_finish", k)
    agent = call_vps("load_quizmaster", "/dojo/agent", fo("agent_body_json"),
                     "8 ACTION: load the quizmaster into the ElevenLabs voice agent (PATCH on the VPS) and get the talk link")
    lg = ledger.ledger_step("discovery-dojo", DRILL[0], fo("steps_json"), "dj-d-log-to-ledger", "9 ACTION: Build Ledger (async)")
    has = if_eq("if_drill", fo("ok"), "yes", "7 CONTROL: only a usable drill goes to the voice agent", [agent])
    ok = if_eq("if_ok", pp("ok"), "yes", "4 CONTROL: a valid request goes on to the model", [gw, fin, has, lg])
    resp = py_step("drill_respond", "10 DETERMINISTIC: one answer from whichever step stopped the run, and the talk-link message",
                   "drill_respond.py",
                   {"prep_ok": pp("ok"), "prep_error": pp("error"), "fin_ok": fo("ok"), "fin_error": fo("error"),
                    "vps_result_json": "=" + dp("workato_recipe_function", "load_quizmaster", "result") + ".to_json",
                    "brief": fo("brief"), "chat": rq("chat")},
                   ["status", "error", "talk_url", "notify_body_json", "send"])
    rp = lambda k: py("drill_respond", k)
    store = if_eq("if_ready", rp("status"), "ok", "11 CONTROL: store only a drill the agent really took",
                  [add_record("store_drill", "dojo_drills",
                              {"drill_id": pp("drill_id"), "created": pp("created"), "level": pp("level"), "area": pp("area"),
                               "rounds_json": fo("rounds_json"), "status": "ready", "job_id": JOB},
                              "11a ACTION: add the drill to dojo_drills (the scorer marks against the newest ready one)"),
                   if_eq("if_send", rp("send"), "yes", "11b CONTROL: send the talk link only when a chat was given",
                         [call_vps("send_link", "/dojo/notify", rp("notify_body_json"),
                                   "11c ACTION: send Alf the talk link on Telegram (chat 1 = test, never sent)")])])
    ret = BR.api_return(0, "200", "ok", DRILL_OUT,
                        {"status": rp("status"), "drill_id": pp("drill_id"), "level": pp("level"), "rounds": pp("rounds"),
                         "brief": fo("brief"), "talk_url": rp("talk_url"), "error": rp("error")},
                        "12 RESPONSE: the talk link, or the reason it failed")
    ret.update(**{"as": "return_ok"}, uuid="dj-d-return-ok")
    msg = "_dp('{\"pill_type\":\"output\",\"provider\":\"catch\",\"line\":\"catch_errors\",\"path\":[\"message\"]}')"
    bad = BR.api_return(0, "200", "ok", DRILL_OUT, {"status": "failed", "error": "=" + msg + ".to_s[0, 500]"},
                        "On error: answer 200 failed + the reason (G29), then fail the job")
    bad.update(**{"as": "return_failed"}, uuid="dj-d-return-failed")
    catch = {"keyword": "catch", "as": "catch_errors", "uuid": "dj-d-catch-errors", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [bad, stop("stop_failed", "=('Dojo drill failed: ' + " + msg + ".to_s)[0, 900]",
                                 "Then fail the job so the daily Health check sees it")]}
    tryb = {"keyword": "try", "as": "try_pipeline", "uuid": "dj-d-try-pipeline", "skip": False, "input": {},
            "comment": "Monitor the pipeline; on an unexpected error answer 200 failed with the reason.",
            "extended_input_schema": [], "extended_output_schema": [], "block": [rc, rs, prep, ok, resp, store, ret, catch]}
    trig["block"] = [tryb]
    number(trig)
    return {"name": DRILL[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Disco Dojo drill: POST /drill {level, area?, rounds?}. Python picks Workato products from the docs-based "
                           "catalogue (spaced repetition); one AI call writes a buyer scenario per product; Python drops give-aways and "
                           "loads a quizmaster into the ElevenLabs voice agent; returns the talk link. Source: ~/workato/discovery-dojo.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_api_platform"},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
                       ledger.FN_CONFIG]}


# ---------------------------------------------------------------- [DJ] WH | Disco Dojo | Score call
def webhook_trigger():
    turn = {"name": "transcript", "type": "array", "of": "object", "optional": True, "label": "Transcript", "properties": [
        {"name": "role", "type": "string", "optional": True, "control_type": "text", "label": "Role"},
        {"name": "message", "type": "string", "optional": True, "control_type": "text", "label": "Message"},
        {"name": "time_in_call_secs", "type": "number", "optional": True, "control_type": "number", "label": "Time in call secs"}]}
    meta = {"name": "metadata", "type": "object", "optional": True, "label": "Metadata", "properties": [
        {"name": "call_duration_secs", "type": "number", "optional": True, "control_type": "number", "label": "Call duration secs"},
        {"name": "start_time_unix_secs", "type": "number", "optional": True, "control_type": "number", "label": "Start time"}]}
    data = {"name": "data", "type": "object", "optional": True, "label": "Data", "properties": [
        {"name": "agent_id", "type": "string", "optional": True, "control_type": "text", "label": "Agent ID"},
        {"name": "conversation_id", "type": "string", "optional": True, "control_type": "text", "label": "Conversation ID"},
        {"name": "status", "type": "string", "optional": True, "control_type": "text", "label": "Status"}, turn, meta]}
    payload = [{"name": "type", "type": "string", "optional": True, "control_type": "text", "label": "Type"},
               {"name": "event_timestamp", "type": "number", "optional": True, "control_type": "number", "label": "Event timestamp"}, data]
    params = [{"name": "s", "type": "string", "optional": True, "control_type": "text", "label": "Secret"},
              {"name": "chat", "type": "string", "optional": True, "control_type": "text", "label": "Chat (tests: 1)"}]

    def eos(p):
        out = dict(p, extends_schema=False)
        if "properties" in p:
            out["properties"] = [eos(q) for q in p["properties"]]
        return out
    return {"keyword": "trigger", "provider": "workato_webhooks", "name": "new_event", "as": "call_ended", "number": 0,
            "uuid": "dj-call-ended", "skip": False, "wizardFinished": True,
            "comment": "ElevenLabs sends the transcript here when Alf hangs up (workspace post-call webhook, ?s=<secret>)",
            "input": {"request": {"webhook_type": "json", "payload_schema": json.dumps(payload), "query_params": json.dumps(params)},
                      "webhook_suffix": "dojo_call"},
            "extended_input_schema": [], "extended_output_schema": [
                {"extends_schema": False, "label": "Payload", "name": "payload", "type": "object", "properties": [eos(p) for p in payload]},
                {"extends_schema": False, "label": "Params", "name": "params", "type": "object", "properties": [eos(p) for p in params]}],
            "visible_config_fields": ["request", "request.webhook_type", "webhook_suffix", "request.payload_schema", "request.query_params"]}


def score_recipe():
    wh = lambda *p: dp("workato_webhooks", "call_ended", *p)
    rr = read_table("read_rubric", "dojo_rubric", "1 ACTION: read the house-style rubric (dojo_rubric; edit the rules there)")
    rp = read_table("read_prospects", "dojo_prospects", "2 ACTION: read the prospects (the newest ready one is this call's buyer)")
    rd = read_table("read_drills", "dojo_drills", "2b ACTION: read the drills (a drill call is marked against the newest ready one)")
    prep = py_step("prep", "3 DETERMINISTIC: guard (secret, transcript event, our agent), pick the prospect, count talk ratio, open vs "
                   "closed, stacked questions, first product mention, longest monologue; build the ONE judging request", "score_prep.py",
                   {"params_json": "=" + wh("params") + ".to_json", "secret": SECRET, "event_type": "#{" + wh("payload", "type") + "}",
                    "agent_id": "#{" + wh("payload", "data", "agent_id") + "}", "our_agent": ST["agent_id"], "default_chat": ALF,
                    "conversation_id": "#{" + wh("payload", "data", "conversation_id") + "}",
                    "transcript_json": "=" + wh("payload", "data", "transcript") + ".to_json",
                    "duration": "#{" + wh("payload", "data", "metadata", "call_duration_secs") + "}",
                    "prospects_json": "=" + dp("workato_db_table", "read_prospects", "records") + ".to_json",
                    "prospects_cols_json": json.dumps(cols("dojo_prospects")),
                    "rubric_json": "=" + dp("workato_db_table", "read_rubric", "records") + ".to_json",
                    "rubric_cols_json": json.dumps(cols("dojo_rubric")),
                    "drills_json": "=" + dp("workato_db_table", "read_drills", "records") + ".to_json",
                    "drills_cols_json": json.dumps(cols("dojo_drills"))},
                   ["allowed", "reason", "test", "mode", "rounds_json", "chat", "conversation_id", "prospect_id", "company", "persona", "duration",
                    "metrics_json", "metrics_text", "request_json", "transcript_text", "pains_json", "created"])
    p = lambda k: py("prep", k)
    gw = gateway_step("ask_gateway", dp("py_eval", "prep", "output", "request_json"),
                      "5 JUDGEMENT ONLY: score the call against the house rules; pains uncovered, best and worst moment, 3 fixes",
                      "Score the Dojo call (Model Gateway)")
    fin = py_step("finish", "6 DETERMINISTIC: parse the scores, drop any quote not in the transcript, overall score, write the scorecard",
                  "score_finish.py",
                  {"gateway_body": "=" + dp("rest", "ask_gateway", "body") + ".to_json", "transcript_text": p("transcript_text"),
                   "pains_json": p("pains_json"), "metrics_json": p("metrics_json"), "metrics_text": p("metrics_text"),
                   "persona": p("persona"), "company": p("company"), "chat": p("chat"), "mode": p("mode"),
                   "rounds_json": p("rounds_json")},
                  ["ok", "error", "scores_json", "overall", "pains_uncovered", "fixes", "best_quote", "worst_quote", "scorecard",
                   "notify_body_json", "steps_json"])
    fo = lambda k: py("finish", k)
    store = add_record("store_session", "dojo_sessions",
                       {"conversation_id": p("conversation_id"), "created": p("created"), "prospect_id": p("prospect_id"),
                        "company": p("company"), "duration_secs": p("duration"), "metrics_json": p("metrics_json"),
                        "scores_json": fo("scores_json"), "overall": fo("overall"), "pains_uncovered": fo("pains_uncovered"),
                        "fixes": fo("fixes"), "best_quote": fo("best_quote"), "worst_quote": fo("worst_quote"),
                        "scorecard": fo("scorecard"), "transcript": "=" + dp("py_eval", "prep", "output", "transcript_text") + "[0, 9900]",   # data table text max 10,000 (G: 17 Dec, a 19-min call failed the store)
                        "chat": p("chat"), "job_id": JOB},
                       "7 ACTION: store the session in dojo_sessions (metrics, scores, fixes, transcript)")
    notify = call_vps("send_scorecard", "/dojo/notify", fo("notify_body_json"),
                      "8 ACTION: send Alf the scorecard on Telegram (Bob's bot, on the VPS; chat 1 = test, never sent)")
    lg = ledger.ledger_step("discovery-dojo", SCORE[0], fo("steps_json"), "dj-s-log-to-ledger",
                            "9 ACTION: log this job to the Build Ledger (async)")
    gate = if_eq("if_allowed", p("allowed"), "yes", "4 CONTROL: only a real transcript from our agent, with the secret, gets scored",
                 [gw, fin, notify, store, lg])   # notify BEFORE store: Alf gets his scorecard even if the store fails
    trig = webhook_trigger()
    trig["block"] = [rr, rp, rd, prep, gate]
    number(trig)
    return {"name": SCORE[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Disco Dojo: ElevenLabs post-call webhook in. Drill calls (17 Dec) are marked round by round against the hidden answers. Python counts what has one right answer (talk ratio, "
                           "questions, stacking, first product mention); one AI call scores the call against Alf's house-style rules; "
                           "Python checks the quotes and sends the scorecard on Telegram. Source: ~/workato/discovery-dojo.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "workato_webhooks", "skip_validation": False},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
                       ledger.FN_CONFIG]}


# ---------------------------------------------------------------- [DJ] SCH | Disco Dojo | Weekly progress
def weekly_recipe():
    ref = json.load(open(os.path.join(DEV, "Operations", "ops_rec_dock_quiet_hours.recipe.json")))["code"]
    trig = {k: copy.deepcopy(v) for k, v in ref.items() if k != "block"}
    trig.update(**{"as": "every_friday"}, uuid="dj-every-friday", comment="Fridays 17:00 UK time")
    trig["input"] = {"cron_expression": "0 17 * * 5", "time_unit": "custom_schedule", "timezone": "Europe/London"}
    rs = read_table("read_sessions", "dojo_sessions", "1 ACTION: read the practice sessions")
    wk = py_step("trend", "2 DETERMINISTIC: this week vs before, per rule; nothing if there were no real sessions this week", "weekly.py",
                 {"sessions_json": "=" + dp("workato_db_table", "read_sessions", "records") + ".to_json",
                  "sessions_cols_json": json.dumps(cols("dojo_sessions")), "chat": ALF},
                 ["has_text", "notify_body_json", "sessions"])
    send = call_vps("send_weekly", "/dojo/notify", py("trend", "notify_body_json"), "4 ACTION: send the weekly progress on Telegram")
    steps = json.dumps([{"n": 1, "name": "Read sessions and work out the trend (Python)", "role": "WORKFLOW"},
                        {"n": 2, "name": "Send the weekly progress on Telegram", "role": "ACTION"}])
    lg = ledger.ledger_step("discovery-dojo", WEEKLY[0], steps, "dj-w-log-to-ledger", "5 ACTION: log this job to the Build Ledger")
    gate = if_eq("if_any", py("trend", "has_text"), "yes", "3 CONTROL: skip silently when there were no sessions this week", [send, lg])
    trig["block"] = [rs, wk, gate]
    number(trig)
    return {"name": WEEKLY[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Disco Dojo: Fridays 17:00 UK, a plain-text trend per house rule from dojo_sessions to Telegram. No AI.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "clock", "skip_validation": False},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       ledger.FN_CONFIG]}


def gateway_watch_recipe():
    """17 Dec 2026 (Alf: 'stop asking me about this, just check it every 24 hours until it's back'). Lives in the Dojo project to
    reuse its VPS call function and Bob's bot; it watches the gateway for every build. NOT wrapped by ai_fallback: the probe must
    see the real answer. Blueprint: recipe-recipe/runs/20261217-114052-daily-model-gateway-status-check-once-ev.json"""
    ref = json.load(open(os.path.join(DEV, "Operations", "ops_rec_dock_quiet_hours.recipe.json")))["code"]
    trig = {k: copy.deepcopy(v) for k, v in ref.items() if k != "block"}
    trig.update(**{"as": "every_day"}, uuid="gw-every-day", comment="Every day 09:00 UK time")
    trig["input"] = {"cron_expression": os.environ.get("GW_CRON", "0 9 * * *"), "time_unit": "custom_schedule", "timezone": "Europe/London"}   # GW_CRON: test override
    rd = read_table("read_watch", "gateway_watch", "1 ACTION: read the watch state (a row means the gateway already came back)")
    st = py_step("state", "2 DETERMINISTIC: already told Alf? build the one 'it's back' message", "gateway_watch.py",
                 {"rows_json": "=" + dp("workato_db_table", "read_watch", "records") + ".to_json", "chat": ALF},
                 ["already_back", "notify_body_json", "steps_json"])
    probe = gateway_step("probe_gateway", "{'model' => 'alf-builds', 'max_tokens' => 20, 'messages' => [{'role' => 'user', "
                         "'content' => 'Reply with the single word OK'}]}",
                         "4 ACTION: one tiny call to the Model Gateway (alf-builds key). Down = an error, which the catch swallows",
                         "Gateway watch probe")
    send = call_vps("tell_alf", "/dojo/notify", py("state", "notify_body_json"), "5 ACTION: tell Alf once that the gateway is back")
    rec = add_record("record_back", "gateway_watch", {"back_at": NOW, "status_code": "200", "job_id": JOB},
                     "6 ACTION: record it, so every later run stops at step 3")
    lg = ledger.ledger_step("gateway-watch", GWATCH[0], py("state", "steps_json"), "gw-log-to-ledger", "7 ACTION: Build Ledger")
    quiet = {"keyword": "stop", "as": "still_down", "uuid": "gw-still-down", "skip": False,
             "comment": "Still down: end the job quietly (success, no message)",
             "input": {"stop_with_error": "false"}, "extended_input_schema": [], "extended_output_schema": [],
             "visible_config_fields": ["stop_with_error"]}
    catch = {"keyword": "catch", "as": "catch_down", "uuid": "gw-catch-down", "skip": False,
             "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [], "extended_output_schema": [],
             "block": [quiet]}
    tryb = {"keyword": "try", "as": "try_probe", "uuid": "gw-try-probe", "skip": False, "input": {}, "extended_input_schema": [],
            "extended_output_schema": [], "comment": "A 401 or any error = still down = silence",
            "block": [probe, send, rec, lg, catch]}
    gate = if_eq("if_not_back", py("state", "already_back"), "no", "3 CONTROL: once it's back and Alf's been told, do nothing", [tryb])
    trig["block"] = [rd, st, gate]
    number(trig)
    return {"name": GWATCH[0], "private": True, "concurrency": 1, "version": 1,
            "description": "Daily 09:00 UK: one tiny Model Gateway call. Silent while it's down (Dec key leak; recipes use the AI by "
                           "Workato fallback). The first success tells Alf once on Telegram and records it; then it stays quiet. No AI judgement.",
            "code": trig,
            "config": [{"account_id": None, "keyword": "application", "provider": "clock", "skip_validation": False},
                       {"account_id": None, "keyword": "application", "provider": "py_eval"},
                       {"keyword": "application", "name": "workato_db_table", "provider": "workato_db_table", "skip_validation": False, "account_id": None},
                       {"account_id": GW_CONN, "keyword": "application", "provider": "rest", "skip_validation": False},
                       ledger.FN_CONFIG]}


if __name__ == "__main__":
    import ai_fallback as AIF   # Model Gateway first, AI by Workato if it fails (16 Dec 2026)
    w = lambda n, o: json.dump(o, open(os.path.join(OUT, n), "w"), indent=2)
    w(VPS[1], vps_recipe())
    w(PROSPECT[1], AIF.wrap(prospect_recipe()))
    w(SCORE[1], AIF.wrap(score_recipe()))
    w(WEEKLY[1], weekly_recipe())
    w(DRILL[1], AIF.wrap(drill_recipe()))
    w(GWATCH[1], gateway_watch_recipe())   # deliberately not AIF.wrap: the probe must see the gateway's real answer
    grp = {"folder": "", "name": GROUP[0], "zip_name": GROUP[1]}
    w(GROUP[1], {"description": "Bob: Disco Dojo (practice discovery calls)", "handle": "dojo-v1", "name": GROUP[0], "soap": False,
                 "soap_config": None, "use_prefix": True, "version": "1.0"})
    w("new_prospect.api_endpoint.json", {"api_group_id": grp, "legacy": False, "method": "POST", "name": "New prospect", "path": "prospect",
                                         "recipe_id": {"folder": "", "name": PROSPECT[0], "zip_name": PROSPECT[1]}, "validate_request": False})
    w("new_drill.api_endpoint.json", {"api_group_id": grp, "legacy": False, "method": "POST", "name": "New drill", "path": "drill",
                                       "recipe_id": {"folder": "", "name": DRILL[0], "zip_name": DRILL[1]}, "validate_request": False})
    print("wrote", OUT, VPS[1], PROSPECT[1], SCORE[1], WEEKLY[1])
