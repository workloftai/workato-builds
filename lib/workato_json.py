"""Helpers that emit Workato recipe JSON (the bits every builder here shares).
Templates in lib/templates are steps exported from a real workspace, stripped of names and content."""
import copy
import json
import os

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


def template(name):
    return json.load(open(os.path.join(TEMPLATES, name)))


def f(name, label=None, typ="string", ctl="text", optional=True, hint=None):
    d = {"name": name, "label": label or name.replace("_", " ").capitalize(), "type": typ, "control_type": ctl, "optional": optional}
    if hint:
        d["hint"] = hint
    return d



def api_trigger(alias, req_fields, responses, pick):
    trig = copy.deepcopy(template("api_trigger.json"))
    trig.update(**{"as": alias}, uuid=f"cf-{alias.replace('_', '-')}"[:36])
    trig["input"] = {"request": {"content_type": "json", "schema": json.dumps(req_fields)},
                     "response": {"content_type": "json", "responses": responses}}
    trig["dynamicPickListSelection"] = {"request.content_type": "JSON", "response.content_type": "JSON",
                                        "response.responses.0.http_status_code": pick}
    trig["extended_output_schema"] = [e for e in trig["extended_output_schema"] if e["name"] == "context"] + [
        {"extends_schema": False, "label": "Request parameters", "name": "request", "type": "object",
         "properties": [dict(p, extends_schema=False) for p in req_fields]}]
    return trig



def api_return(num, code, name, fields, values, comment):
    sel = {"change_on_blur": True, "control_type": "select", "extends_schema": True, "label": "Response",
           "name": "http_status_code", "pick_list": [[name, code]], "type": "string"}
    body = {"extends_schema": False, "label": "Response body", "name": "response", "type": "object",
            "properties": [{"control_type": "text", "extends_schema": False, "label": k.replace("_", " ").capitalize(),
                            "name": k, "optional": k != "status", "type": "string"} for k in fields]}
    return {"number": num, "keyword": "action", "provider": "workato_api_platform", "name": "return_response",
            "as": "return_response", "uuid": "cf-api-return-response", "skip": False, "comment": comment,
            "input": {"http_status_code": code, "response": values},
            "extended_input_schema": [sel, body], "extended_output_schema": [sel, body],
            "visible_config_fields": ["http_status_code", "response"] + [f"response.{k}" for k in fields]}
