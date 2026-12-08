"""Shared Build Ledger step for builders (G25). ledger_step(build, recipe_name, steps_json_value, uuid, comment, number=0)
returns a call_recipe_async step to 'Build Ledger | Log run'. steps_json_value is a datapill/formula string."""
import json

LEDGER = {"zip_name": "build_ledger_log_run.recipe.json", "name": "Build Ledger | Log run", "folder": ""}
PARAMS = ["build", "recipe_name", "job_ref", "started_at", "duration_ms", "steps_json"]
JOB_ID = "#{_dp('{\"pill_type\":\"job_context\",\"path\":[\"job_id\"]}')}"


def _f(name):
    return {"control_type": "text", "label": name.replace("_", " ").capitalize(), "name": name, "type": "string", "optional": True}


def ledger_step(build, recipe_name, steps_json_value, uuid, comment, number=0, alias="log_to_ledger"):
    vals = {"build": build, "recipe_name": recipe_name, "job_ref": JOB_ID, "started_at": "", "duration_ms": "", "steps_json": steps_json_value}
    return {"number": number, "keyword": "action", "provider": "workato_recipe_function", "name": "call_recipe_async", "as": alias,
            "uuid": uuid, "skip": False, "comment": comment,
            "dynamicPickListSelection": {"flow_id": LEDGER["name"]}, "input": {"flow_id": LEDGER, "parameters": vals},
            "extended_input_schema": [{"extends_schema": False, "label": "Parameters", "name": "parameters", "type": "object",
                                       "properties": [dict(_f(p), extends_schema=False) for p in PARAMS]}],
            "extended_output_schema": [], "visible_config_fields": ["flow_id", "parameters"] + [f"parameters.{p}" for p in PARAMS]}


FN_CONFIG = {"account_id": None, "keyword": "application", "provider": "workato_recipe_function", "skip_validation": False}
