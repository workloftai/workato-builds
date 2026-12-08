import json
import re


def main(input):
    """DETERMINISTIC: check the request, cap sizes, derive a fallback slug. One right answer, so Python, not the model."""
    topic = str(input.get("topic") or "").strip()
    if len(topic) < 8:
        return {"ok": "false", "error": "topic is required (at least 8 characters)", "topic": "", "audience": "", "have": "",
                "slug": "", "user_json": "", "chars_in": 0}
    audience = str(input.get("audience") or "").strip()[:500]
    have = str(input.get("have") or "").strip()[:2000]
    topic = topic[:1500]
    slug = str(input.get("slug") or "").strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:48]
    if not slug:
        words = [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if w not in {"the", "a", "an", "how", "does", "do", "what", "why", "is", "of", "for", "and", "to", "in", "on", "with", "our", "we"}]
        slug = "-".join(words[:4]) or "research"
    playbook = str(input.get("playbook_text") or "")[:9000]
    user = {"topic": topic, "audience": audience or "Alfred", "have": have or "nothing yet", "playbook": playbook}
    return {"ok": "true", "error": "", "topic": topic, "audience": audience, "have": have, "slug": slug,
            "user_json": json.dumps(user), "chars_in": len(topic) + len(audience) + len(have) + len(playbook)}
