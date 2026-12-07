import json
import re


def main(input):
    """DETERMINISTIC: take the keyword match or the AI pick, map it to a registry row, and list the steps for the Build Ledger."""
    registry = {r["name"].lower(): r for r in json.loads(input.get("registry_json") or "[]")}
    need_ai = str(input.get("need_ai") or "") == "yes"
    name, matched_by, ai_pt, ai_ct, model = str(input.get("match_name") or ""), "keyword", 0, 0, ""
    if need_ai:
        try:
            g = json.loads(input.get("gateway_body") or "{}")
            if isinstance(g, str):
                g = json.loads(g)
        except Exception:
            g = {}
        g = g or {}
        u = g.get("usage") or {}
        ai_pt, ai_ct, model = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0), str(g.get("model") or "")
        try:
            content = g["choices"][0]["message"]["content"] or ""
        except Exception:
            content = ""
        m = re.search(r"\{.*\}", content, re.S)
        try:
            pick = str((json.loads(m.group(0)) if m else {}).get("playbook") or "none")
        except Exception:
            pick = "none"
        name, matched_by = ("", "none") if pick.lower() in ("", "none") else (pick, "ai")
    row = registry.get(name.lower()) if name else None
    if name and not row:
        name, matched_by = "", "none"
    text = str(input.get("text") or "")
    reg_chars = len(input.get("registry_json") or "")
    summary = (row["name"] + " " + row["gdoc_id"]) if row else "none"
    steps = [
        {"n": 1, "name": "Read playbooks registry", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 2, "name": "Keyword match", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
         "chars_in": len(text) + reg_chars, "chars_out": len(str(input.get("match_name") or ""))},
    ]
    if need_ai:
        steps.append({"n": 3, "name": "Model Gateway: which playbook", "role": "AI", "ai_prompt_tokens": ai_pt, "ai_completion_tokens": ai_ct})
    steps.append({"n": 4, "name": "Resolve to doc", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
                  "chars_in": reg_chars, "chars_out": len(summary)})
    if row:
        steps.append({"n": 5, "name": "Google Drive export doc as text", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0})
    steps.append({"n": 6, "name": "Return response", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
                  "chars_in": len(summary), "chars_out": len(summary)})
    return {"found": "true" if row else "false", "name": row["name"] if row else "", "gdoc_id": row["gdoc_id"] if row else "",
            "matched_by": matched_by if row else "none", "model": model, "steps_json": json.dumps(steps)}
