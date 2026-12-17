import json
import re

# Discovery Dojo, recipe 1 step 4, DETERMINISTIC: parse the persona JSON (G02/G10), check every field, and build the voice agent's
# system prompt + first message, the 3-line brief for Alf, and the Build Ledger steps. The persona rules are fixed here, not by the AI.
NEED = ["company", "persona_name", "gender", "role", "systems", "context", "hidden_pains", "objections", "listen_for",
        "good_bridge", "opening_line", "brief"]


def _json(text):
    t = str(text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            s = m.group(0)
            try:
                return json.loads(s)
            except Exception:
                return json.loads(s.replace("=>", ":"))   # G10: Ruby hash string
    raise ValueError("no JSON object in the model reply")


def _clean(s):
    return re.sub(r"\s*(—|-{2,3})\s*", ", ", str(s or "")).replace("–", "-").strip()


def main(input):
    out = {"ok": "no", "error": "", "agent_body_json": "", "brief": "", "company": "", "persona": "", "gender": "",
           "prospect_json": "", "steps_json": "[]"}
    pt = ct = 0
    try:
        gb = input.get("gateway_body")
        body = json.loads(gb) if isinstance(gb, str) else (gb or {})
        content = body["choices"][0]["message"]["content"]
        u = body.get("usage") or {}
        pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        p = _json(content)
        missing = [k for k in NEED if not p.get(k)]
        if missing:
            raise ValueError("persona is missing " + ", ".join(missing))
        pains = [x for x in p["hidden_pains"] if isinstance(x, dict) and x.get("pain")][:3]
        if len(pains) < 3:
            raise ValueError("persona needs 3 hidden pains")
        p["hidden_pains"] = pains
        gender = str(p["gender"]).lower()
        gender = gender if gender in ("male", "female") else "male"
        systems = ", ".join(map(str, p["systems"]))[:300]
        pain_lines = "\n".join(f"{i}. {_clean(x['pain'])} (area: {_clean(x.get('area'))}; reveal it only if the seller asks an open "
                               f"question like: {_clean(x.get('unlocked_by'))})" for i, x in enumerate(pains, 1))
        prompt = (
            f"You are {_clean(p['persona_name'])}, {_clean(p['role'])} at {_clean(p['company'])}"
            f"{', ' + _clean(p.get('country')) if p.get('country') else ''} ({_clean(p.get('size'))}). "
            f"You are on a short discovery call with a software seller you have never met. This is a practice call, but never say so "
            f"and never break character.\n\n"
            f"Your world: {_clean(p['context'])} Your systems: {systems}.\n\n"
            f"Your hidden pains (never volunteer these):\n{pain_lines}\n\n"
            f"Objections you may raise: {'; '.join(_clean(o) for o in p['objections'][:3])}.\n"
            f"Phrases you naturally use when a pain comes up: {'; '.join(_clean(x) for x in p['listen_for'][:5])}.\n\n"
            "How you behave:\n"
            "- You are busy. Keep answers short: one to three sentences, like a real executive on a call.\n"
            "- Answer closed (yes or no) questions briefly, without extra detail.\n"
            "- Reveal a hidden pain ONLY when the seller asks a good open question about that area, and then say it in your own words. "
            "If they ask several questions at once, answer only the last one.\n"
            "- If the seller pitches the product, mentions features or asks to share their screen before you have described a "
            "problem, push back politely (for example: I'm not sure what problem that solves for us yet).\n"
            "- If the seller plays your problem back accurately and asks to show you something, agree to a short look.\n"
            "- Never coach the seller, never score them, never explain what they should have asked.\n"
            "- Never invent numbers about the seller's product. You only know your own company.\n"
            "- Speak British English. If the call drags past twenty minutes, wrap it up politely.")
        out["agent_body_json"] = json.dumps({"prompt": prompt, "first_message": _clean(p["opening_line"])[:400], "gender": gender})
        brief = p["brief"] if isinstance(p["brief"], list) else str(p["brief"]).split("\n")
        out["brief"] = "\n".join(_clean(b).lstrip("-• ").strip() for b in brief if str(b).strip())[:600]
        out.update(ok="yes", company=_clean(p["company"])[:120], persona=f"{_clean(p['persona_name'])}, {_clean(p['role'])}"[:160],
                   gender=gender, prospect_json=json.dumps(p)[:20000])
    except Exception as e:
        out["error"] = f"persona not usable: {e}"[:300]
    steps = [{"n": 1, "name": "Check the request and build the persona request (Python)", "role": "WORKFLOW"},
             {"n": 2, "name": "Invent the fictional prospect (Model Gateway)", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
             {"n": 3, "name": "Validate the persona, build the agent prompt and brief (Python)", "role": "WORKFLOW",
              "chars_out": len(out["agent_body_json"])},
             {"n": 4, "name": "Load the persona into the ElevenLabs agent + store the prospect", "role": "ACTION"}]
    out["steps_json"] = json.dumps(steps)
    return out
