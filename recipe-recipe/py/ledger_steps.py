import json


def main(input):
    """DETERMINISTIC: list this job's steps for the Build Ledger (role, real AI tokens from the gateway, chars through the Python steps)."""
    n = lambda k: len(str(input.get(k) or ""))
    i = lambda k: int(str(input.get(k) or "0") or 0) if str(input.get(k) or "0").isdigit() else 0
    sel_in, sel_out = n("rows_json") + n("job"), n("rules_json") + n("signals_json")
    fin_in, fin_out = n("blueprint_json"), n("blueprint_md")
    steps = [
        {"n": 1, "name": "Read guidance table", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 2, "name": "Select guidance", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": sel_in, "chars_out": sel_out},
        {"n": 3, "name": "Model Gateway: blueprint", "role": "AI", "ai_prompt_tokens": i("prompt_tokens"), "ai_completion_tokens": i("completion_tokens")},
        {"n": 4, "name": "Check rules and render", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": fin_in, "chars_out": fin_out},
        {"n": 5, "name": "Return blueprint", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": fin_out, "chars_out": fin_out},
    ]
    return {"steps_json": json.dumps(steps)}
