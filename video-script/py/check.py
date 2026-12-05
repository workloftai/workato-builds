import json
import re

WPM = 150
TRAILER = r"(?i)nobody in the room|stopped the room|horror story|game[- ]?changer|revolutionar|imagine a world|buckle up|let that sink in|mind[- ]?blow|you won.t believe|changes everything"
LINK_PROMISE = r"(?i)link (?:is )?in (?:the )?comments?|comment below for|link below|see comments"
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def dashes(s):
    s = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 to \2", str(s or ""))
    return re.sub(r"\s*[—–]\s*", ", ", s).strip()


def nums(s):
    return {m.replace(",", "") for m in NUM_RE.findall(str(s or ""))}


def secs(t):
    m = re.match(r"^\s*(\d+):(\d{2})\s*$", str(t or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def main(input):
    """DETERMINISTIC: parse the stage answer, fix dashes, check UI labels / trailer lines / money / length / numbers,
    render markdown, and say what Bob must ask Alfred next."""
    out = {"status": "failed", "script_md": "", "script_json": "", "versions_json": input.get("prev_versions_json") or "[]",
           "post_text": "", "questions": "", "checks": "", "model": "", "tokens": ""}
    try:
        g = json.loads(input.get("gateway_body") or "{}")
        if isinstance(g, str):
            g = json.loads(g)
    except Exception:
        g = {}
    u = g.get("usage") or {}
    out["model"] = str(g.get("model") or "")
    out["tokens"] = f"{u.get('prompt_tokens', '')} in / {u.get('completion_tokens', '')} out"
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        content = ""
    m = re.search(r"\{.*\}", content, re.S)
    try:
        ai = json.loads(m.group(0)) if m else None
    except Exception:
        ai = None
    if not isinstance(ai, dict):
        out["checks"] = "FAILED: the model answer did not parse as JSON. Raw: " + content[:300]
        return out
    stage = input.get("stage") or "script"
    ctx = json.loads(input.get("context_json") or "{}")
    checks = []
    if stage == "post":
        title, hook, post = dashes(ai.get("title")), dashes(ai.get("hook")), dashes(ai.get("post"))
        full = hook + "\n\n" + post
        bad = nums(full + " " + title) - nums(input.get("transcript"))
        if bad:
            checks.append("Numbers not in the transcript (fix before posting): " + ", ".join(sorted(bad)))
        if re.search(LINK_PROMISE, full):
            checks.append("Promises a link in the comments: put the link in the body instead (posts ledger rule).")
        if re.search(TRAILER, full):
            checks.append("Trailer-style line found: " + re.search(TRAILER, full).group(0))
        tags = re.findall(r"(?<!\w)#[A-Za-z]\w*", full)   # "#3" is not a hashtag
        if len(tags) > 3:
            checks.append(f"{len(tags)} hashtags (max 3).")
        if len(full) > 1300:
            checks.append(f"{len(full)} characters (aim for 1,300 or less).")
        out.update(status="done", post_text=f"TITLE: {title}\n\n{full}",
                   checks="\n".join(checks) or "All checks passed.",
                   questions="Tick off the post copy, or send edits.")
        return out
    labels = {str(x).strip().lower() for x in ctx.get("ui_labels", []) if str(x).strip()}
    beats = [b for b in (ai.get("beats") or []) if isinstance(b, dict)]
    if not beats:
        out["checks"] = "FAILED: no beats in the script."
        return out
    unknown, money, words, prev = set(), [], 0, -1
    for i, b in enumerate(beats, 1):
        b["line"] = dashes(b.get("line"))
        for lab in re.findall(r"\[\[(.+?)\]\]", b["line"]):
            if labels and lab.strip().lower() not in labels:
                unknown.add(lab.strip())
        on_dash = str(b.get("still") or "").lower() not in ("", "story", "-", "chat", "slack", "invoice")
        if on_dash and re.search(r"[£$€]\s?\d|\b\d[\d,.]*\s?(?:pounds|dollars|euros)\b", b["line"], re.I):
            money.append(i)
        if re.search(TRAILER, b["line"]):
            checks.append(f"Beat {i}: trailer-style line ('{re.search(TRAILER, b['line']).group(0)}').")
        words += len(re.sub(r"\[\[|\]\]", "", b["line"]).split())
        s, e = secs(b.get("start")), secs(b.get("end"))
        if s is None or e is None or e <= s or s < prev:
            checks.append(f"Beat {i}: timings {b.get('start')} to {b.get('end')} are missing or out of order.")
        prev = e if e is not None else prev
    if unknown:
        checks.append("UI not in your stills (confirm or cut): " + ", ".join(sorted(unknown)))
    if money:
        checks.append("Money on a dashboard beat (dashboards show tokens): beats " + ", ".join(map(str, money)))
    target = int(ctx.get("target_seconds") or 210)
    est = round(words / WPM * 60)
    if abs(est - target) > target * 0.15:
        checks.append(f"Length: {words} words is about {est // 60}:{est % 60:02d} at {WPM} wpm; target {target // 60}:{target % 60:02d}.")
    fc = ai.get("fact_check") or {}
    versions = json.loads(out["versions_json"] or "[]")
    versions.append({"version": len(versions) + 1, "stage": stage, "script": ai})
    L = [f"# {dashes(ai.get('title')) or ctx.get('topic', 'Script')} (v{len(versions)})", "",
         f"Scope: {ctx.get('scope', '')}", f"About {est // 60}:{est % 60:02d} spoken ({words} words)", "",
         "| Time | Still | Line |", "|---|---|---|"]
    for b in beats:
        plain = re.sub(r"\[\[|\]\]", "", b["line"])
        L.append(f"| {b.get('start')} to {b.get('end')} | {b.get('still', '')} | {plain} |")
    for k, lab in (("safe", "SAFE"), ("careful", "CAREFUL"), ("dont_say", "DON'T SAY")):
        if fc.get(k):
            L += ["", f"**{lab}**"] + ["- " + re.sub(r"\[\[|\]\]", "", dashes(x)) for x in fc[k]]
    qs = [re.sub(r"\[\[|\]\]", "", dashes(q)) for q in (ai.get("questions") or []) if str(q).strip()]
    if checks:
        L += ["", "**Checks (deterministic)**"] + [f"- {c}" for c in checks]
    out.update(status="needs_input", script_md="\n".join(L), script_json=json.dumps(ai, ensure_ascii=False),
               versions_json=json.dumps(versions, ensure_ascii=False), checks="\n".join(checks) or "All checks passed.",
               questions="\n".join(qs + ["Approve this script, or send edit notes (stage revise)."]))
    return out
