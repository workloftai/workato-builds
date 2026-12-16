import json
import re


def main(input):
    """DETERMINISTIC: take the model's pick only if it names a real recipe in the library; otherwise keep the keyword pick.
    Return the recipe row plus the dazzle check, and list steps and AI tokens for the Build Ledger."""
    reg = {r["slug"]: r for r in json.loads(input.get("registry_json") or "[]")}
    kp = str(input.get("keyword_pick") or "")
    try:
        g = json.loads(input.get("gateway_body") or "{}")
        if isinstance(g, str):
            g = json.loads(g)
    except Exception:
        g = {}
    g = g or {}
    u = g.get("usage") or {}
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        content = ""
    m = re.search(r"\{.*\}", content, re.S)
    try:
        p = json.loads(m.group(0)) if m else {}
    except Exception:
        p = {}
    ai_slug = str(p.get("recipe_slug") or "")
    slug = ai_slug if ai_slug in reg else (kp if kp in reg else "")
    matched_by = "ai" if ai_slug in reg and ai_slug != kp else ("keyword" if slug else "none")
    r = reg.get(slug, {})
    clean = lambda s: re.sub(r"\s+,", ",", str(s or "").replace("—", ",").replace("–", ",")).strip()
    steps = [
        {"n": 1, "name": "Read recipe library", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 2, "name": "Keyword match", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 3, "name": "Model Gateway: pick + dazzle check", "role": "AI", "ai_prompt_tokens": int(u.get("prompt_tokens") or 0),
         "ai_completion_tokens": int(u.get("completion_tokens") or 0)},
        {"n": 4, "name": "Validate pick against the library", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
    ]
    return {"found": "true" if slug else "false", "slug": slug, "name": r.get("name", ""), "project": r.get("project", ""),
            "for_what": r.get("for", ""), "run": r.get("run", ""), "wow": r.get("wow", ""), "matched_by": matched_by,
            "audience": clean(p.get("audience")), "dazzle_how": clean(p.get("dazzle_how")), "format": clean(p.get("format") or r.get("wow")),
            "steps_json": json.dumps(steps)}
