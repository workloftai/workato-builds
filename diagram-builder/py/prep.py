import json
import re

# Diagram Builder, Run step 1, DETERMINISTIC: check the job can run (brief, brand), pick the format, trim the brief, build the ONE
# Model Gateway request (H02). The layout rules the model follows are here; the ones with one right answer are enforced in enforce.py.
ICONS = ["inbox", "rules", "ai", "check", "output", "log", "clock", "coin", "person", "data", "chat", "doc"]
BRANDS = ["workloft"]   # only the Workloft renderer exists so far (Workato and ReferRoute palettes are next)
SYSTEM = ("You draft the content of ONE simple diagram as JSON. It is drawn by code in a fixed house style; you only choose the words, "
          "the order and the icons. The user message is the brief. Rules: "
          "title: at most 8 words, says the point, not the topic. subtitle: at most 14 words, optional. "
          "stages: 3 to 6 steps in the order things happen, each {\"label\": at most 3 words, \"caption\": 4 to 8 words, aim for 6 or fewer, "
          "the caption says what happens or why it matters and never repeats the label's words (label Rules: caption 'formulas do anything "
          "with one right answer', not 'formulas handle the rules'), "
          "\"icon\": one of " + ", ".join(ICONS) + "}. "
          "band: optional, at most 12 words, for something that runs under every step (for example a log or a guarantee). "
          "chips: optional, up to 3 one- or two-word outcomes. "
          "thread: \"band\" if every step feeds the band, otherwise the 0-based number of the one connection that matters most. "
          "Use only facts in the brief: no numbers, names, prices or claims it does not contain. British English. No dashes as punctuation. "
          "Plain words a busy reader takes in within five seconds on a phone. "
          "Return ONLY JSON: {\"title\": \"\", \"subtitle\": \"\", \"stages\": [], \"band\": \"\", \"chips\": [], \"thread\": \"band\"}.")


def main(input):
    out = {"ok": "no", "error": "", "request_json": "", "format": "portrait", "brief": "", "is_test": "no", "finish_json": ""}
    res = _run(input, out)
    if res["ok"] != "yes":   # what /diagram/finish stores for a refused job (Result shows it)
        res["finish_json"] = json.dumps({"run_id": str(input.get("run_id") or ""), "status": "refused", "error": res["error"]})
    return res


def _run(input, out):
    test = str(input.get("test") or "").strip().lower()
    out["is_test"] = "yes" if test in ("yes", "fail") else "no"
    brief = " ".join(str(input.get("brief") or "").split())[:1500]
    if len(brief) < 10:
        out["error"] = "brief is empty or too short"
        return out
    brand = str(input.get("brand") or "workloft").strip().lower()
    if brand not in BRANDS:
        out["error"] = f"brand '{brand}' is not supported yet (have: {', '.join(BRANDS)})"
        return out
    fmt = str(input.get("format") or "").strip().lower()
    aud = " ".join(str(input.get("audience") or "").split())[:200]
    if fmt not in ("portrait", "landscape"):   # phones read portrait; a deck or a screen reads landscape
        fmt = "landscape" if any(w in aud.lower() for w in ("deck", "slide", "screen", "presentation")) else "portrait"
    notes = " ".join(str(input.get("redraft_notes") or "").split())[:800]   # one redraft at most is enforced by the VPS at start
    user = f"Brief: {brief}\nAudience: {aud or 'busy readers'}\nFormat: {fmt}"
    if notes:
        user += f"\nThe last draft failed the graphics check. Fix these: {notes}"
        if re.search(r"legib|small|phone|wordy|too much|crowd|read", notes, re.I):   # the check said it is hard to read: fewer, shorter steps
            user += ("\nThis time keep every step the brief names (do not merge or drop any), and make every caption at most 6 words; "
                     "drop the subtitle. The layout enlarges the type to fit.")
    req = {"model": "alf-builds", "max_tokens": 3000, "reasoning_effort": "low",   # G31 low effort, G34 headroom for hidden reasoning
           "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    out.update(ok="yes", request_json=json.dumps(req), format=fmt, brief=brief)
    return out
