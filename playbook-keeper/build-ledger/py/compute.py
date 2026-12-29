import json
import math


def main(input):
    """DETERMINISTIC: count steps by role, sum the real AI tokens, and estimate the tokens the workflow steps avoided
    (ESTIMATE: an LLM doing that step would read its input and write its output; ~4 characters per token)."""
    try:
        steps = json.loads(input.get("steps_json") or "[]")
        if isinstance(steps, str):
            steps = json.loads(steps)
    except Exception:
        steps = []
    steps = [s for s in steps if isinstance(s, dict)]
    role = lambda s: str(s.get("role") or "").upper()
    num = lambda v: int(float(v or 0)) if str(v or "0").replace(".", "", 1).isdigit() else 0
    wf = [s for s in steps if role(s) == "WORKFLOW"]
    avoided = sum(math.ceil((num(s.get("chars_in")) + num(s.get("chars_out"))) / 4) for s in wf)
    compact = json.dumps(steps, separators=(",", ":"))
    return {"steps_total": sum(1 for s in steps if role(s) != "REVIEW"), "steps_workflow": len(wf),
            "steps_ai": sum(1 for s in steps if role(s) == "AI"), "steps_action": sum(1 for s in steps if role(s) == "ACTION"),
            # REVIEW steps (independent-check rounds, 28 Dec) are counted on their own so check loops are visible, not hidden in AI
            "ai_prompt_tokens": sum(num(s.get("ai_prompt_tokens")) for s in steps if role(s) != "REVIEW"),
            "ai_completion_tokens": sum(num(s.get("ai_completion_tokens")) for s in steps if role(s) != "REVIEW"),
            "review_tokens": sum(num(s.get("ai_prompt_tokens")) + num(s.get("ai_completion_tokens")) + num(s.get("tokens"))
                                 for s in steps if role(s) == "REVIEW"),
            "est_tokens_avoided": avoided, "steps_json": compact[:4000]}
