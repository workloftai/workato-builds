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
    if stage == "proof":
        src = str(input.get("transcript") or "")
        fixes = [f for f in (ai.get("fixes") or []) if isinstance(f, dict) and f.get("from") and f.get("from") != f.get("to")]
        qs = [q for q in (ai.get("questions") or []) if isinstance(q, dict) and q.get("text")]
        corrected = str(ai.get("corrected_transcript") or "")
        # deterministic house-style fixes the model can miss (7 Dec test 4 skipped these)
        have = {f["from"] for f in fixes}
        for w, right in (("percent", "per cent"), ("Percent", "Per cent")):
            if re.search(r"\b" + w + r"\b", src) and w not in have:
                fixes.append({"from": w, "to": right, "why": "British spelling (house rule)"})
        missing = [f["from"] for f in fixes if f["from"] not in src]
        if missing:
            checks.append("Fixes whose 'from' text isn't in the transcript (dropped): " + "; ".join(missing[:5]))
            fixes = [f for f in fixes if f["from"] in src]
        w_in, w_out = len(src.split()), len(corrected.split())
        if w_in and abs(w_out - w_in) / w_in > 0.03:
            checks.append(f"Corrected transcript changes the word count by more than 3% ({w_in} -> {w_out}): possible rewording, use the fix list, not the corrected text.")
        left = sorted(set(re.findall(r"\b(Aero|Arrow|Airo)\b", corrected or src)))
        if left:
            checks.append("Still misspelled after proofing: " + ", ".join(left) + " (should be AIRO).")
        L = [f"# Proof: {ctx.get('topic', 'transcript')}", "", f"**Fixes ({len(fixes)})**"]
        L += [f"- \"{f['from']}\" -> \"{f.get('to', '')}\" ({f.get('why', '')})" for f in fixes] or ["- none"]
        L += ["", f"**Questions for Alfred ({len(qs)})**"]
        L += [f"- \"{q['text']}\": suggest \"{q.get('suggestion', '')}\" ({q.get('why', '')})" for q in qs] or ["- none"]
        if checks:
            L += ["", "**Checks (deterministic)**"] + [f"- {c}" for c in checks]
        md = "\n".join(L)
        if len(md) > 8900:
            md = md[:8850] + "\n...(truncated; full output in Bob's local runs/ file)"
        ask = [f"\"{q['text']}\" -> \"{q.get('suggestion', '')}\"? ({q.get('why', '')})" for q in qs]
        out.update(status="needs_input", post_text=md, checks="\n".join(checks) or "All checks passed.",
                   questions="\n".join(ask + ["Bob applies the fixes in the Descript transcript (text only). Confirm the questions above."]))
        return out
    if stage == "post":
        title, hook, post = dashes(ai.get("title")), dashes(ai.get("hook")), dashes(ai.get("post"))
        # HOUSE RULE (Alf, 21 Dec 2026): short caption in Alf's voice (examples in caption_examples.json) + always "#agentic #ipaas".
        body = re.sub(r"(?<!\w)#[A-Za-z]\w*", "", (hook + "\n\n" + post)).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        words = len(body.split())
        if words > 70:
            checks.append(f"Caption is {words} words: Alf's captions are about 20 to 50. Trim it.")
        if re.search(r"\bI (show|walk through|demonstrate)\b", body):
            checks.append("Describes the video ('I show...'): rewrite as a hook, like his examples.")
        full = body + "\n\n#agentic #ipaas"
        # SPELL CHECK (Alf, 7 Dec): speech-to-text mishears product names; flag them in the transcript AND the post.
        MISHEARD = {r"\b(Aero|Arrow|Airo|Aro)\b": "AIRO", r"\bWokato|Wakato|Okato|Bukato\b": "Workato", r"\bJeanie|Genie's\b": "Genie"}
        for pat, right in MISHEARD.items():
            hits = sorted(set(re.findall(pat, (input.get("transcript") or "") + " " + full)))
            if hits:
                checks.append(f"Spelling: '{', '.join(hits)}' should be '{right}' (fix in the Descript transcript, captions and post).")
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
    present = ctx.get("mode") == "presentation"   # live deck (9 Dec): no sign-off, no UI-label or dashboard-money checks
    SIGNOFF = "if you liked this one, give it a like, and i'll see you on the next one"
    direct = ctx.get("mode") == "direct"   # sent straight to people (14 Dec): the like sign-off must NOT be there
    if beats and not present and not direct and SIGNOFF not in re.sub(r"[\u2018\u2019]", "'", str(beats[-1].get("line", ""))).lower():
        signoff_missing = True
    else:
        signoff_missing = False
    if direct and any(SIGNOFF in re.sub(r"[\u2018\u2019]", "'", str(x.get("line", ""))).lower() for x in beats):
        for x in beats:   # deterministic fix: strip the LinkedIn sign-off from a direct video
            x["line"] = re.sub(r"\s*If you liked this one, give it a like, and I.ll see you on the next one\.?", "", str(x.get("line", ""))).strip()
    if not beats:
        out["checks"] = "FAILED: no beats in the script."
        return out
    unknown, money, words, prev = set(), [], 0, -1
    for i, b in enumerate(beats, 1):
        b["line"] = dashes(b.get("line"))
        for lab in re.findall(r"\[\[(.+?)\]\]", b["line"]):
            if labels and not present and lab.strip().lower() not in labels:
                unknown.add(lab.strip())
        on_dash = not present and str(b.get("still") or "").lower() not in ("", "story", "-", "chat", "slack", "invoice")
        if present and re.search(r"[£$€]\s?\d[\d,.]*\s?(?:m|bn|million|billion)?|\bper (?:rep|year|hour)\b.*[£$€]", b["line"], re.I):
            checks.append(f"Beat {i}: money figure in a live talk track; keep only figures that are on the slides.")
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
    if signoff_missing:
        checks.append("Sign-off missing: the last line must end with 'If you liked this one, give it a like, and I'll see you on the next one.' (house rule, 7 Dec).")
    fc = ai.get("fact_check") or {}
    versions = json.loads(out["versions_json"] or "[]")
    versions.append({"version": len(versions) + 1, "stage": stage, "script": ai})
    # data-table text fields max out at 10,000 chars (7 Dec: the 3rd long revise failed). Older versions roll off to stubs;
    # Bob's client (video.py) keeps every full version locally in runs/<run_id>.json.
    i = 0
    while len(json.dumps(versions, ensure_ascii=False)) > 9000 and i < len(versions) - 1:
        versions[i] = {"version": versions[i].get("version"), "stage": versions[i].get("stage"), "trimmed": True}
        i += 1
    while len(json.dumps(versions, ensure_ascii=False)) > 9000 and len(versions) > 1:
        versions.pop(0)
    L = [f"# {dashes(ai.get('title')) or ctx.get('topic', 'Script')} (v{len(versions)})", "",
         f"Scope: {ctx.get('scope', '')}", f"About {est // 60}:{est % 60:02d} spoken ({words} words)", "",
         "| Time | Still | Line |", "|---|---|---|"]
    for b in beats:
        plain = re.sub(r"\[\[|\]\]", "", b["line"])
        if present:   # tag each line with where Alfred is in the deck (the read-out doc keeps only the line)
            st = str(b.get("still", ""))
            m = re.match(r"slide\s*(\d+)$", st, re.I)
            plain = f"[{'Slide ' + m.group(1) if m else st.replace('_', ' ').capitalize()}]  {plain}"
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
