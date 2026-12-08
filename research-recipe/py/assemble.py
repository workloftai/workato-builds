import json
import re

OUTLINE = ["Summary: the answer in one line", "What changed (since our last version)", "Strongest stories and proof",
           "Be careful with (do not say)", "Gaps and could not verify", "Next steps"]
SEARCH = "Search Slack, Gong, Highspot, Confluence and Google Docs/Slides."
ITEM_RULE = "For every item give: the source with link and date, who to ask, and whether it is approved for external use or confidential."


def clean(s):
    s = re.sub(r"\s*[—–]\s*", ", ", str(s or "")).strip()
    return re.sub(r"^\s*\d+\s*[.)]\s*", "", s).strip()


def exact(lst, n, fill):
    lst = [clean(x) for x in (lst if isinstance(lst, list) else []) if clean(x)]
    return lst[:n] if lst else fill[:n]


def main(input):
    """DETERMINISTIC: parse the one AI answer, enforce counts (G17), and build the Otto prompt and Rhea brief from fixed templates,
    so the house rules (systems to search, source/date/approval, what not to say, public-only) never depend on the model."""
    try:
        g = json.loads(input.get("gateway_body") or "{}")
        if isinstance(g, str):
            g = json.loads(g)
    except Exception:
        g = {}
    g = g or {}
    u = g.get("usage") or {}
    pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        content = ""
    m = re.search(r"\{.*\}", content, re.S)
    try:
        p = json.loads(m.group(0)) if m else {}
    except Exception:
        p = {}
    topic, audience, have = str(input.get("topic") or ""), str(input.get("audience") or ""), str(input.get("have") or "")
    if not p:
        return {"ok": "false", "error": "the model did not return a plan", "scope_line": "", "rhea_brief": "", "otto_prompt": "",
                "plaud_terms": "", "slug": "", "report_outline": "", "plan_json": "", "steps_json": "[]"}
    scope_is = clean(p.get("scope_is")) or topic
    scope_not = clean(p.get("scope_is_not")) or "anything Alfred did not ask about"
    purpose = clean(p.get("purpose")) or ("Research for " + (audience or "Alfred"))
    rq = exact(p.get("rhea_questions"), 6, ["What changed recently, with dates?"])
    oa = exact(p.get("otto_asks"), 5, ["Best internal talk track or deck on this, with owner and date."])
    pl = exact(p.get("plaud_terms"), 6, [w for w in re.findall(r"[A-Za-z]{4,}", topic)][:6] or ["research"])
    ds = exact(p.get("dont_say_prompts"), 3, ["roadmap items presented as available", "pricing or rates", "overlaps with partners"])
    slug = re.sub(r"[^a-z0-9]+", "-", str(input.get("slug") or p.get("slug") or "research").lower()).strip("-")[:48]

    scope_line = "IS: " + scope_is + " IS NOT: " + scope_not
    otto = "\n".join(
        [purpose, "Question: " + scope_is, "Not in scope: " + scope_not]
        + (["We already have: " + have.rstrip(".") + ". Skip those."] if have else [])
        + ["", SEARCH, ""]
        + [f"{i}. {x}" for i, x in enumerate(oa, 1)]
        + [f"{len(oa) + 1}. What NOT to say: " + "; ".join(x.rstrip(".") for x in ds) + "."]
        + ["", ITEM_RULE, "Tell me which systems you could not search."])
    rhea = "\n".join(
        ["Research brief: " + scope_is, "", "Context: " + purpose, "Not in scope: " + scope_not,
         "Read local prior work first (grep ~/workato/*.md and ~/workato/*/research/ for the topic) and say what changed since.",
         "Public sources only. Internal files are context only: no internal content, customer names or pricing in any search or outbound claim.", ""]
        + [f"{i}. {x}" for i, x in enumerate(rq, 1)]
        + ["", "Every claim tagged measured / claimed / illustrative, with source, date and safe for outbound yes/no.",
           "Give a verdict, don't-say lines and a couldn't verify list. British English, no em dashes.",
           "Save to ~/workato/" + slug + "/research/" + slug + ".md"])
    plan = {"scope_line": scope_line, "purpose": purpose, "rhea_questions": rq, "otto_asks": oa, "plaud_terms": pl,
            "dont_say_prompts": ds, "slug": slug, "report_outline": OUTLINE, "model": str(g.get("model") or "")}
    out_chars = len(otto) + len(rhea)
    steps = [
        {"n": 1, "name": "Validate request", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
         "chars_in": int(input.get("chars_in") or 0), "chars_out": int(input.get("chars_in") or 0)},
        {"n": 2, "name": "Read Research playbook (Drive)", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
        {"n": 3, "name": "Model Gateway: plan", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
        {"n": 4, "name": "Enforce counts, build Otto prompt and Rhea brief", "role": "WORKFLOW", "ai_prompt_tokens": 0,
         "ai_completion_tokens": 0, "chars_in": len(content), "chars_out": out_chars},
        {"n": 5, "name": "Return plan", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0, "chars_in": out_chars, "chars_out": out_chars},
    ]
    return {"ok": "true", "error": "", "scope_line": scope_line, "rhea_brief": rhea, "otto_prompt": otto,
            "plaud_terms": ", ".join(pl), "slug": slug, "report_outline": " | ".join(OUTLINE),
            "plan_json": json.dumps(plan), "steps_json": json.dumps(steps)}
