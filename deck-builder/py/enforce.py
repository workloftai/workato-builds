import json
import re

LAYOUTS = ["title", "quote_facts", "cards3", "table_rows", "gif_points", "timeline", "questions"]
CHUNK = 9000  # data table text columns: keep each slides_N under ~9,000 characters (video-script overflow, 7 Dec)
LIMITS = {"headline": 8, "accent": 6, "eyebrow": 8, "sub": 16, "title": 7, "head": 6, "body": 32, "meaning": 10, "quote": 28,
          "label": 7, "num": 3, "when": 4, "proves": 8, "ask": 16, "band": 22, "tag": 2, "cell": 6, "lens": 7}
SLIDE_CAP = 40   # total words on a slide, headline included (Alf 14 Dec: sparse slides, the talk track carries the detail)
PDF_CAP = 110    # 16 Dec 2026: delivery pdf/both, the deck is read with nobody talking, so the slide itself must carry the point
NEEDS = {"cards3": "cards", "timeline": "steps", "gif_points": "points", "questions": "agree", "table_rows": "rows", "quote_facts": "facts"}
TRIM_FIRST = ("body", "sub", "band", "quote", "meaning", "proves", "ask")   # cut these before titles, labels and numbers
NUM = r"\d+(?:[.,:]\d+)*"
PRICE = re.compile(r"(list price|discount of|per credit|per seat|price per|pricing is|costs? (?:€|\$|£))", re.I)
ROADMAP = re.compile(r"(\b[QH][1-4]\s?20\d\d\b|\broadmap\b|\bcoming (?:soon|in)\b|\bwill (?:launch|ship|be available)\b|\bGA (?:in|by)\b)", re.I)


def words(s, n):
    w = str(s or "").split()
    return " ".join(w[:n]).rstrip(",;:") if len(w) > n else " ".join(w)


def norm_nums(txt):
    out = set()
    for n in re.findall(NUM, txt or ""):
        out.add(n)
        out.add(n.replace(",", ""))
    return out


class Rules:
    def __init__(self, sources, never):
        self.ok = norm_nums(sources)
        self.never = [x for x in never if isinstance(x, str) and x.strip()]
        self.dropped = 0

    def clean(self, text, limit):
        t = re.sub(r"\s*[\u2014\u2013]\s*", ", ", str(text or "")).strip()
        t = re.sub(r"[*_`#]+", "", t).strip()  # markdown emphasis leaks into slides (8 Dec: *accent*)
        for name in self.never:
            t = re.sub(re.escape(name), "your client", t, flags=re.I)
        sents = [s for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()] or ([t] if t else [])
        kept = []
        for s in sents:
            nums = [n for n in re.findall(NUM, s) if not re.fullmatch(r"0?[1-9]", n)]  # list ordinals 1-9 are fine
            if any(n not in self.ok and n.replace(",", "") not in self.ok for n in nums) or PRICE.search(s) or ROADMAP.search(s):
                self.dropped += 1
                continue
            kept.append(s)
        return words(" ".join(kept), limit)

    def num(self, text):
        t = str(text or "").strip()
        nums = re.findall(NUM, t)
        if nums and any(n not in self.ok and n.replace(",", "") not in self.ok for n in nums):
            self.dropped += 1
            return ""
        return words(t, LIMITS["num"])


def cap_slide(out, cap=SLIDE_CAP):
    """DETERMINISTIC: keep the whole slide at SLIDE_CAP words. Whole detail groups come off, largest first (all card bodies together,
    the band, the sub...), never half a sentence; every word taken off goes to the speaker notes (returned), so nothing is lost."""
    groups = {}   # (field, key) -> [(container, key, label)]
    for k, v in out.items():
        if k in ("layout", "notes", "source"):
            continue
        if isinstance(v, str):
            groups.setdefault((k, k), []).append((out, k, k))
        elif isinstance(v, dict):
            for kk, vv in v.items():
                if isinstance(vv, str):
                    groups.setdefault((k, kk), []).append((v, kk, f"{k} {kk}"))
        elif isinstance(v, list):
            for i, it in enumerate(v):
                if isinstance(it, dict):
                    for kk, vv in it.items():
                        if isinstance(vv, str):
                            groups.setdefault((k, kk), []).append((it, kk, f"{k} {i + 1} {kk}"))
    size = lambda refs: sum(len(c[k].split()) for c, k, _ in refs)
    total = lambda: sum(size(r) for r in groups.values())
    moved = []
    for g in sorted((g for g in groups if g[1] in TRIM_FIRST), key=lambda g: -size(groups[g])):
        if total() <= cap:
            break
        for c, k, label in groups[g]:
            if c[k].strip():
                moved.append(f"{label}: {c[k]}")
                c[k] = ""
    return moved


def fix_slide(s, R, cap=SLIDE_CAP):
    lay = s.get("layout") if s.get("layout") in LAYOUTS else "cards3"
    c = R.clean
    out = {"layout": lay, "eyebrow": c(s.get("eyebrow"), LIMITS["eyebrow"]), "headline": c(s.get("headline"), LIMITS["headline"]),
           "accent": c(s.get("accent"), LIMITS["accent"]), "source": c(s.get("source"), 24)}
    if re.search(r"\b(internal|confidential)\b", out["source"], re.I):  # a source line never points at internal material
        out["source"] = ""
    if len(out["headline"]) + len(out["accent"]) > 58:  # headline + accent must fit one line at a readable size
        out["accent"] = ""
    if lay == "title":
        out["sub"] = c(s.get("sub"), LIMITS["sub"])
    elif lay == "quote_facts":
        out["quotes"] = [{"quote": c(q.get("quote"), LIMITS["quote"]), "meaning": c(q.get("meaning"), LIMITS["meaning"])}
                         for q in (s.get("quotes") or [])[:3] if isinstance(q, dict)]
        out["quotes"] = [q for q in out["quotes"] if q["quote"]]
        facts = []
        for f in (s.get("facts") or [])[:5]:
            if isinstance(f, dict):
                n = R.num(f.get("num"))
                if n:
                    facts.append({"num": n, "label": c(f.get("label"), LIMITS["label"])})
        out["facts"] = facts
    elif lay == "cards3":
        out["cards"] = [{"tag": c(k.get("tag"), LIMITS["tag"]), "title": c(k.get("title"), LIMITS["title"]), "body": c(k.get("body"), LIMITS["body"])}
                        for k in (s.get("cards") or [])[:3] if isinstance(k, dict)]
        out["band"] = c(s.get("band"), LIMITS["band"])
    elif lay == "table_rows":
        cols = [c(x, 3) for x in (s.get("columns") or [])[:3]]
        out["columns"] = cols + [""] * (3 - len(cols))
        out["rows"] = [{"title": c(r.get("title"), LIMITS["title"]), "sub": c(r.get("sub"), 10),
                        "cells": [c(x, LIMITS["cell"]) for x in (r.get("cells") or [])[:3]]} for r in (s.get("rows") or [])[:5] if isinstance(r, dict)]
    elif lay == "gif_points":
        out["ask"] = c(s.get("ask"), LIMITS["ask"])
        out["statement"] = c(s.get("statement"), 14)
        out["points"] = [{"head": c(p.get("head"), LIMITS["head"]), "body": c(p.get("body"), 24)} for p in (s.get("points") or [])[:4] if isinstance(p, dict)]
        lens = s.get("lens") if isinstance(s.get("lens"), dict) else {}
        out["lens"] = {k: c(lens.get(k), LIMITS["lens"]) for k in ("made", "saved", "risk")}
        out["takeaway"] = c(s.get("takeaway"), 14)
    elif lay == "timeline":
        out["steps"] = [{"when": c(t.get("when"), LIMITS["when"]), "title": c(t.get("title"), LIMITS["title"]), "body": c(t.get("body"), 26),
                         "proves": c(t.get("proves"), LIMITS["proves"])} for t in (s.get("steps") or [])[:3] if isinstance(t, dict)]
    elif lay == "questions":
        out["sub"] = c(s.get("sub"), LIMITS["sub"])
        out["agree"] = [{"title": c(a.get("title"), LIMITS["title"]), "body": c(a.get("body"), 10)} for a in (s.get("agree") or [])[:3] if isinstance(a, dict)]
    moved = cap_slide(out, cap)
    notes = re.sub(r"\s*[\u2014\u2013]\s*", ", ", str(s.get("notes") or "")).strip()
    if len(notes.split()) < 12:  # notes are required: if the model skipped them, build a talk track from the slide itself
        parts = ["OPEN: " + (out["headline"] + " " + out["accent"]).strip() + "."]
        for key, a, b in (("cards", "title", "body"), ("steps", "title", "body"), ("points", "head", "body"), ("rows", "title", "sub"),
                          ("quotes", "quote", "meaning"), ("facts", "num", "label"), ("agree", "title", "body")):
            for it in out.get(key) or []:
                parts.append((it.get(a, "") + ": " + it.get(b, "")).strip(": ") + ".")
        if out.get("band"):
            parts.append("CLOSE: " + out["band"].rstrip(".") + ".")
        parts.append("Ask the room which part matters most to them.")
        notes = " ".join(parts)
    if moved:   # detail that came off the slide leads the notes, so it survives the 1,800-character cut
        notes = "DETAIL (moved off the slide): " + " | ".join(moved) + "\n\n" + notes
    out["notes"] = notes[:1800]
    return out


def main(input):
    """DETERMINISTIC: parse the ONE AI answer and enforce the house rules in code: fixed layout set, per-layout word limits, exact slide
    count, no em dashes, numbers only from the sources, no internal pricing or roadmap dates, never-name list -> 'your client', notes on
    every slide. Splits the result across slides_1..4 for the run row and lists the steps for the Build Ledger."""
    try:
        b = json.loads(input.get("brief_json") or "{}")
    except Exception:
        b = {}
    n = int(input.get("n_slides") or 8)
    cap = PDF_CAP if str(b.get("delivery") or "present") in ("pdf", "both") else SLIDE_CAP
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
    raw = p.get("slides") if isinstance(p, dict) else None
    blank = {"slides_1": "", "slides_2": "", "slides_3": "", "slides_4": "", "slide_count": "0", "dropped": "0"}
    steps = [{"n": 1, "name": "Read the Slides playbook (Drive)", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
             {"n": 2, "name": "Trim the brief and fix the slide plan", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
              "chars_in": int(input.get("chars_in") or 0), "chars_out": int(input.get("chars_in") or 0)},
             {"n": 3, "name": "Model Gateway: draft every slide", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct}]
    if not isinstance(raw, list) or not raw:
        steps.append({"n": 4, "name": "Enforce house rules", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
                      "chars_in": len(content), "chars_out": 0})
        return {"ok": "false", "error": "the model returned no slides (completion tokens %d; raise max_tokens if near the cap, G34)" % ct,
                "steps_json": json.dumps(steps), **blank}
    R = Rules(str(b.get("sources") or "") + " " + json.dumps(b.get("slides") or []) + " " + str(b.get("goal") or ""), b.get("never_name") or [])
    slides = [fix_slide(s, R, cap) for s in raw if isinstance(s, dict)]
    if len(slides) > n:  # exact count (G17): keep the first and the last, trim from the middle
        slides = slides[:n - 1] + [slides[-1]]
    plan = [x.get("layout") for x in (b.get("slides") or []) if isinstance(x, dict)]
    for i, lay in enumerate(plan[:len(slides)]):  # the brief's layout plan wins over the model
        if lay in LAYOUTS and slides[i]["layout"] != lay:
            slides[i] = fix_slide({**raw[i], "layout": lay}, R, cap) if i < len(raw) and isinstance(raw[i], dict) else slides[i]
    if slides and slides[0]["layout"] != "title":
        slides[0] = fix_slide({**raw[0], "layout": "title"}, R, cap)
    if len(slides) > 1 and not plan and slides[-1]["layout"] != "questions":
        slides[-1] = fix_slide({**raw[-1], "layout": "questions"}, R, cap)
    out = json.dumps({"slides": slides, "requested": n, "made": len(slides)}, ensure_ascii=False)
    if len(out) > CHUNK * 4:
        return {"ok": "false", "error": "deck JSON too long for the run row (%d chars)" % len(out), "steps_json": json.dumps(steps), **blank}
    chunks = [out[i:i + CHUNK] for i in range(0, CHUNK * 4, CHUNK)]
    steps += [{"n": 4, "name": "Enforce house rules", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
               "chars_in": len(content), "chars_out": len(out)},
              {"n": 5, "name": "Save the run row", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0}]
    err = "" if len(slides) == n else "made %d of %d slides" % (len(slides), n)
    # 16 Dec 2026: the AI by Workato fallback wrote full notes but left every layout field empty, and the run said done.
    # A slide whose layout has nothing to show is a failed draft, not a sparse one: flag it so nobody renders an empty deck.
    empty = [str(i + 1) for i, sl in enumerate(slides) if NEEDS.get(sl["layout"]) and not any(
        any(str(v).strip() for v in (it.values() if isinstance(it, dict) else [it])) for it in sl.get(NEEDS[sl["layout"]]) or [])]
    if empty:
        err = ("needs review: empty layout content on slide(s) " + ", ".join(empty) + ". " + err).strip()
    return {"ok": "true", "error": err, "slides_1": chunks[0], "slides_2": chunks[1], "slides_3": chunks[2], "slides_4": chunks[3],
            "slide_count": str(len(slides)), "dropped": str(R.dropped), "steps_json": json.dumps(steps)}
