import json
import re

# Diagram Builder, Run step 4, DETERMINISTIC: read the model's JSON and enforce every rule with one right answer (H01):
# word caps (captions 4 to 8 words), 3-6 stages, icons from the fixed set, British spelling, no dashes or '--', no number or number
# word the brief doesn't contain (whole tokens), no caption repeating its label.
# Small things are fixed (spelling, dashes, unknown icon); anything else rejects the draft with the reasons (status needs_review).
ICONS = {"inbox", "rules", "ai", "check", "output", "log", "clock", "coin", "person", "data", "chat", "doc"}
UK_WORDS = {"color": "colour", "colors": "colours", "colored": "coloured", "center": "centre", "centers": "centres", "centered": "centred",
            "behavior": "behaviour", "behaviors": "behaviours", "favor": "favour", "favorite": "favourite", "favorites": "favourites",
            "honor": "honour", "labor": "labour", "neighbor": "neighbour", "humor": "humour", "flavor": "flavour", "rumor": "rumour",
            "catalog": "catalogue", "dialog": "dialogue", "analog": "analogue", "license": "licence", "defense": "defence", "offense": "offence",
            "judgment": "judgement", "labeled": "labelled", "labeling": "labelling", "modeling": "modelling", "modeled": "modelled",
            "canceled": "cancelled", "canceling": "cancelling", "traveled": "travelled", "traveling": "travelling", "fulfill": "fulfil",
            "enroll": "enrol", "program": "programme", "gray": "grey", "aluminum": "aluminium", "math": "maths", "check-in": "check-in"}
UK_WORDS.pop("program")   # 'program' is correct British English for software; keep it
# -ize / -ise families (verb, past, -ing, -s, -ation): utilize, realize, organize, optimize, prioritize, ...
for stem in ("util", "real", "organ", "optim", "priorit", "standard", "summar", "recogn", "visual", "special", "minim", "maxim",
             "categor", "custom", "author", "central", "normal", "final", "emphas", "apolog", "critic", "author", "synchron",
             "monet", "capital", "character", "modern", "personal", "stabil", "digit", "automat", "operational", "industrial"):
    for us_end, uk_end in (("ize", "ise"), ("ized", "ised"), ("izes", "ises"), ("izing", "ising"), ("ization", "isation"), ("izations", "isations")):
        UK_WORDS[stem + us_end] = stem + uk_end
UK_WORDS.pop("check-in")
NUM_WORDS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
             "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
             "hundred", "hundreds", "thousand", "thousands", "million", "millions", "billion", "percent", "per cent", "dozen", "dozens",
             "half", "double", "triple", "twice", "tenfold"}   # 'one' is left out on purpose: "one call", "one right answer" are not claims


STOP = {"the", "and", "for", "with", "from", "into", "your", "our", "its", "are", "was", "all", "any", "one"}


def _stem(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    return w[:5] if len(w) > 5 else w


def _echo(label, caption):
    """The label's MAIN word (its longest word of 4+ letters, first on a tie) showing up again in the caption, matched on the first five
    letters: 'Request' / 'A request comes in', 'Checks' / 'Checks run first', 'AI judgement' / 'One call for judgement'. Other shared
    words are allowed ('Meet at cafe' / 'Riders gather at the cafe')."""
    ws = [w for w in (re.sub(r"[^a-z]", "", x.lower()) for x in label.split()) if len(w) >= 4 and w not in STOP]
    if not ws:
        return ""
    main = _stem(max(ws, key=len))
    for w in caption.split():
        if _stem(w) == main:
            return re.sub(r"[^A-Za-z]", "", w)
    return ""


def _dec(v):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "null")
            except Exception:
                return None
    return v


def _content(body):
    b = _dec(body) or {}
    try:
        txt = b["choices"][0]["message"]["content"]
    except Exception:
        return None, 0, 0
    u = b.get("usage") or {}
    return txt, int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)


def _spec_from(txt):
    m = re.search(r"\{.*\}", txt or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def main(input):
    out = {"ok": "no", "error": "", "spec_json": "", "render_body_json": "", "fixes": "0", "prompt_tokens": "0", "completion_tokens": "0",
           "finish_json": "", "raw_chars": "0"}
    res = _run(input, out)
    if res["ok"] != "yes":   # a draft that breaks the rules is a result (needs_review), not a job failure
        res["finish_json"] = json.dumps({"run_id": str(input.get("run_id") or ""), "status": "needs_review", "error": res["error"],
                                         "spec_json": res.get("spec_json") or ""})
    return res


def _run(input, out):
    txt, pt, ct = _content(input.get("gateway_body"))
    out.update(prompt_tokens=str(pt), completion_tokens=str(ct), raw_chars=str(len(txt or "")))
    spec = _spec_from(txt)
    if not isinstance(spec, dict):
        out["error"] = "the model's answer was not readable JSON"
        return out
    brief = str(input.get("brief") or "")
    fixes, errs = 0, []

    def clean(s):
        nonlocal fixes
        s = " ".join(str(s or "").replace("\n", " ").split())
        t = re.sub(r"\s*[—–]\s*", ", ", s)   # em and en dashes as punctuation -> comma
        t = re.sub(r"\s+-\s+", ", ", t)
        def uk(m):
            w = m.group(0)
            rep = UK_WORDS.get(w.lower())
            if not rep:
                return w
            return rep.upper() if w.isupper() else rep.capitalize() if w[0].isupper() else rep
        t = re.sub(r"[A-Za-z][A-Za-z-]*", uk, t)
        t = t.strip(" ,")
        if t != s:
            fixes += 1
        return t

    def words(s):
        return len(s.split())

    brief_nums = {n.strip(",.").replace(",", "") for n in re.findall(r"\d[\d,.]*", brief)}
    brief_low = " " + re.sub(r"[^a-z ]", " ", brief.lower()) + " "

    def nums_ok(s, where):
        for n in re.findall(r"\d[\d,.]*", s):   # whole tokens: '20' does not pass because the brief says '2026'
            if n.strip(",.").replace(",", "") not in brief_nums:
                errs.append(f"{where}: '{n}' is not in the brief")
        low = " " + re.sub(r"[^a-z% ]", " ", s.lower()) + " "
        for w in NUM_WORDS:
            if f" {w} " in low and f" {w} " not in brief_low:
                errs.append(f"{where}: '{w}' is not in the brief")
        if "%" in s and "%" not in brief and "percent" not in brief_low and "per cent" not in brief_low:
            errs.append(f"{where}: a percentage the brief does not give")

    raw = json.dumps(spec, ensure_ascii=False)
    if "--" in raw:
        errs.append("'--' used as punctuation")
    title, sub, band = clean(spec.get("title")), clean(spec.get("subtitle")), clean(spec.get("band"))
    if not title:
        errs.append("title missing")
    if words(title) > 8:
        errs.append(f"title has {words(title)} words (max 8)")
    if words(sub) > 14:
        errs.append(f"subtitle has {words(sub)} words (max 14)")
    if words(band) > 12:
        errs.append(f"band has {words(band)} words (max 12)")
    for s, w in ((title, "title"), (sub, "subtitle"), (band, "band")):
        nums_ok(s, w)
    stages = spec.get("stages") if isinstance(spec.get("stages"), list) else []
    if not 3 <= len(stages) <= 6:
        errs.append(f"{len(stages)} stages (need 3 to 6)")
    st_out = []
    for i, s in enumerate(stages[:6]):
        s = s if isinstance(s, dict) else {}
        lab, cap = clean(s.get("label")), clean(s.get("caption"))
        ic = str(s.get("icon") or "").strip().lower()
        if ic not in ICONS:
            ic, fixes = "doc", fixes + 1
        if not lab or words(lab) > 3:
            errs.append(f"stage {i + 1} label '{lab}' (1 to 3 words)")
        if not 4 <= words(cap) <= 8:
            errs.append(f"stage {i + 1} caption has {words(cap)} words (4 to 8)")
        nums_ok(lab + " " + cap, f"stage {i + 1}")
        echo = _echo(lab, cap)
        if echo:
            errs.append(f"stage {i + 1} caption repeats the label ('{echo}'): say what happens or why it matters")
        st_out.append({"label": lab, "caption": cap, "icon": ic})
    chips = [clean(c) for c in (spec.get("chips") or []) if str(c).strip()][:3]
    for c in chips:
        if words(c) > 2:
            errs.append(f"chip '{c}' (1 or 2 words)")
        nums_ok(c, "chip")
    thread = str(spec.get("thread") if spec.get("thread") is not None else "band").strip()
    if thread != "band" and not (thread.isdigit() and int(thread) < max(len(st_out) - 1, 1)):
        thread, fixes = ("band" if band else "0"), fixes + 1
    if thread == "band" and not band:
        thread = "0"
    final = {"format": str(input.get("format") or "portrait"), "title": title, "subtitle": sub, "stages": st_out, "band": band,
             "chips": chips, "thread": thread}
    out["spec_json"] = json.dumps(final)
    out["fixes"] = str(fixes)
    if errs:
        out["error"] = "draft rejected: " + "; ".join(errs)[:700]
        return out
    out["ok"] = "yes"
    out["render_body_json"] = json.dumps({"run_id": str(input.get("run_id") or ""), "spec": final, "brief": brief,
                                          "notes": str(input.get("redraft_notes") or "")[:800],
                                          "audience": str(input.get("audience") or ""), "brand": "workloft",
                                          "test": str(input.get("test") or "no")})
    return out
