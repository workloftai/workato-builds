import json
import re


def main(input):
    """DETERMINISTIC: list this stage's steps for the Build Ledger (role, real AI tokens from the gateway, chars through the Python steps)."""
    n = lambda *ks: sum(len(str(input.get(k) or "")) for k in ks)
    m = re.match(r"\s*(\d+)\s*in\s*/\s*(\d+)\s*out", str(input.get("tokens") or ""))
    pt, ct = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    stage = str(input.get("stage") or "script")
    steps = [
        {"n": 1, "name": "Read run state", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 2, "name": f"Build the {stage} request", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
         "chars_in": n("input_text", "context_json", "prev_versions_json", "transcript"), "chars_out": n("request_json")},
        {"n": 3, "name": f"Model Gateway: {stage}", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
        {"n": 4, "name": "Check and render (dashes, UI labels, trailer lines, money, length, numbers)", "role": "WORKFLOW",
         "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": n("script_json", "post_text"),
         "chars_out": n("script_md", "post_text", "questions", "checks")},
        {"n": 5, "name": "Save on the run row", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
    ]
    return {"steps_json": json.dumps(steps)}
