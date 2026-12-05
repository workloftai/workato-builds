import json
import re

LIMITS = {"hook_title": 12, "title": 8, "body": 35}   # words; Alfred's defaults, 5 Dec 2026
MIN_CONTENT, MAX_CONTENT = 4, 8
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def words(s):
    return len(str(s or "").split())


def nums(s):
    """Numbers as written, normalised (no thousands commas, no trailing .0)."""
    out = set()
    for m in NUM_RE.findall(str(s or "")):
        v = m.replace(",", "")
        out.add(v[:-2] if v.endswith(".0") else v)
    return out


def dashes(s):
    s = re.sub(r"(\d)\s?(?:per ?cent|percent)\b", r"\1%", str(s or ""))   # 42 percent -> 42%
    s = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 to \2", s)
    s = re.sub(r"\s*[—–]\s*", ", ", s)
    return re.sub(r"\s+--\s+", ", ", s).strip()


def trim_body(s, limit):
    """Keep whole sentences up to the word limit; cut at a word boundary only if the first sentence is too long."""
    if words(s) <= limit:
        return s, False
    out = ""
    for sent in re.split(r"(?<=[.!?])\s+", s):
        if words(out + " " + sent) > limit:
            break
        out = (out + " " + sent).strip()
    return (out or " ".join(s.split()[:limit]).rstrip(",;:") + "."), True


def main(input):
    """DETERMINISTIC: parse the gateway answer, fix dashes, enforce word limits, drop any number not in the source,
    and build the carousel JSON for the renderer. ok=false only when too little survives to make a carousel."""
    out = {"ok": "false", "carousel_json": "", "checks": "", "slide_count": "0", "model": "",
           "prompt_tokens": "", "completion_tokens": ""}
    try:
        g = json.loads(input.get("gateway_body") or "{}")
        if isinstance(g, str):
            g = json.loads(g)
    except Exception:
        g = {}
    u = g.get("usage") or {}
    out.update(model=str(g.get("model") or ""), prompt_tokens=str(u.get("prompt_tokens", "")),
               completion_tokens=str(u.get("completion_tokens", "")))
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        content = ""
    m = re.search(r"\{.*\}", content, re.S)
    try:
        ai = json.loads(m.group(0)) if m else {}
    except Exception:
        ai = {}
    slides = [s for s in (ai.get("slides") or []) if isinstance(s, dict)]
    if not slides:
        out["checks"] = "FAILED: the model returned no slides. Raw: " + content[:300]
        return out
    src = nums(input.get("source_text")) | nums(input.get("topic"))
    checks, kept = [], []
    for i, s in enumerate(slides, 1):
        kind = s.get("type") if s.get("type") in ("hook", "content", "cta") else "content"
        s = {k: dashes(s.get(k)) for k in ("kicker", "title", "body", "stat", "stat_label")}
        s["type"] = kind
        if s["stat"] and not (nums(s["stat"]) <= src):
            checks.append(f"Slide {i}: stat '{s['stat']}' is not in the source, removed.")
            s["stat"] = s["stat_label"] = ""
        bad = nums(" ".join([s["kicker"], s["title"], s["body"]])) - src
        if bad:
            if kind == "content":
                checks.append(f"Slide {i} dropped: number(s) {', '.join(sorted(bad))} not in the source.")
                continue
            # hook / cta: drop the sentence carrying the number instead of the slide
            for k in ("body", "kicker"):
                s[k] = " ".join(x for x in re.split(r"(?<=[.!?])\s+", s[k]) if not (nums(x) - src))
            if nums(s["title"]) - src:
                checks.append(f"FAILED: the {kind} title uses a number not in the source ({', '.join(sorted(nums(s['title']) - src))}).")
                out["checks"] = "\n".join(checks)
                return out
            checks.append(f"Slide {i} ({kind}): removed a sentence with a number not in the source.")
        lim = LIMITS["hook_title"] if kind == "hook" else LIMITS["title"]
        if words(s["title"]) > lim + 2:
            checks.append(f"Slide {i}: title is {words(s['title'])} words (limit {lim}).")
        s["body"], cut = trim_body(s["body"], LIMITS["body"])
        if cut:
            checks.append(f"Slide {i}: body trimmed to {LIMITS['body']} words.")
        kept.append(s)
    hooks = [s for s in kept if s["type"] == "hook"][:1]
    ctas = [s for s in kept if s["type"] == "cta"][-1:]
    content_s = [s for s in kept if s["type"] == "content"]
    if len(content_s) > MAX_CONTENT:
        # protect the honest-limits slide and the number slides; drop the plainest slides from the middle first
        protect = lambda x: bool(x["stat"]) or bool(re.search(r"(?i)\blimit|caveat|did not|didn.t|not prove|honest", " ".join([x["kicker"], x["title"], x["body"]])))
        order = sorted(range(1, len(content_s) - 1), key=lambda i: (protect(content_s[i]), -i))
        gone = set(order[:len(content_s) - MAX_CONTENT])
        checks.append(f"{len(content_s)} content slides, dropped: " + "; ".join(content_s[i]["title"] for i in sorted(gone)) + ".")
        content_s = [x for i, x in enumerate(content_s) if i not in gone]
    if not hooks:
        checks.append("No hook slide: the first content slide became the hook.")
        if content_s:
            hooks = [dict(content_s.pop(0), type="hook")]
    if len(content_s) < MIN_CONTENT or not hooks:
        checks.append(f"FAILED: only {len(content_s)} content slides survived the checks (need {MIN_CONTENT}).")
        out["checks"] = "\n".join(checks)
        return out
    final = hooks + content_s + ctas
    car = {"topic": str(input.get("topic") or ""), "handle": str(input.get("handle") or ""), "slides": final}
    out.update(ok="true", carousel_json=json.dumps(car, ensure_ascii=False), slide_count=str(len(final)),
               checks="\n".join(checks) or "All checks passed.")
    return out
