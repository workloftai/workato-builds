import json
import re

LAYOUTS = ["title", "quote_facts", "cards3", "table_rows", "gif_points", "timeline", "questions"]


def main(input):
    """DETERMINISTIC: parse the brief, cap sizes, fix the exact slide count and layout plan, and build the one model input
    (brief + sources + the Slides playbook text). The playbook doc is the rulebook, so editing it changes the next deck."""
    try:
        b = json.loads(input.get("brief_json") or "{}")
    except Exception:
        return {"ok": "false", "error": "brief_json is not valid JSON", "user_json": "", "n_slides": "0", "chars_in": "0", "title": ""}
    title = str(b.get("title") or "").strip()[:160]
    sources = str(b.get("sources") or "").strip()[:24000]
    if not title or len(sources) < 200:
        return {"ok": "false", "error": "brief needs a title and sources (200+ characters)", "user_json": "", "n_slides": "0",
                "chars_in": "0", "title": title}
    plan = b.get("slides") or []
    if isinstance(plan, list) and plan:
        plan = [{"layout": (p.get("layout") if isinstance(p, dict) and p.get("layout") in LAYOUTS else ""),
                 "topic": str(p.get("topic") if isinstance(p, dict) else p)[:300]} for p in plan][:20]
        n = len(plan)
    else:
        n = max(3, min(20, int(b.get("n_slides") or 8)))
        plan = []
    playbook = str(input.get("playbook_text") or "")[:8000]
    user = {"title": title, "customer": str(b.get("customer") or "")[:80], "audience": str(b.get("audience") or "")[:400],
            "goal": str(b.get("goal") or "")[:600], "meeting_date": str(b.get("date") or "")[:40],
            "presenters": b.get("presenters") or [{"name": "Alfred Churchill", "role": "AI Lead, DACH and Nordics"}],
            "exact_slide_count": n, "slide_plan": plan, "layouts_allowed": LAYOUTS, "delivery": str(b.get("delivery") or "present")[:10],
            "never_name": b.get("never_name") or [], "sources": sources, "playbook": playbook}
    chars = len(sources) + len(playbook) + len(json.dumps(plan))
    return {"ok": "true", "error": "", "user_json": json.dumps(user), "n_slides": str(n), "chars_in": str(chars), "title": title}
