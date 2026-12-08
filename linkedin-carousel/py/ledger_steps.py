import json


def main(input):
    """DETERMINISTIC: list this job's steps for the Build Ledger (role, real AI tokens from the gateway, chars through the Python check)."""
    n = lambda k: len(str(input.get(k) or ""))
    i = lambda k: int(str(input.get(k) or "0")) if str(input.get(k) or "0").isdigit() else 0
    steps = [
        {"n": 1, "name": "Model Gateway: write the slides", "role": "AI", "ai_prompt_tokens": i("prompt_tokens"), "ai_completion_tokens": i("completion_tokens")},
        {"n": 2, "name": "Check copy (dashes, word limits, numbers in source)", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
         "chars_in": n("source_text") + n("carousel_json"), "chars_out": n("carousel_json")},
        {"n": 3, "name": "Render carousel PDF", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 4, "name": "Save run row", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 5, "name": "Return the PDF", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": 0, "chars_out": 0},
    ]
    return {"steps_json": json.dumps(steps)}
