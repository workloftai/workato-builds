import json
import re

# Disco Dojo, recipe 1 step 4, DETERMINISTIC: parse the persona JSON (G02/G10), check every field, and build the voice agent's
# system prompt + first message, the 3-line brief for Alf, and the Build Ledger steps. The persona rules are fixed here, not by the AI.
NEED = ["company", "persona_name", "gender", "role", "systems", "context", "hidden_pains", "objections", "listen_for",
        "good_bridge", "opening_line", "brief", "buying_context", "desired_state"]
CONTEXT = [("mandate", "what you're on the hook for", "what they're accountable for this year, their goals or priorities"),
           ("team", "your team", "how their team is set up or who they work with"),
           ("reports_to", "who you take decisions to", "what they'd show leadership, or how decisions get made"),
           ("decision_history", "how the last big platform decision went", "how past decisions or purchases were made"),
           ("budget_path", "how this would be funded or approved", "how projects like this get funded or approved, or what it costs "
                                                                    "today"),
           ("others_who_care", "who else feels this", "who else is affected or dealing with it"),
           ("why_now", "why it matters now", "what's coming up, timing, or what happens if it slips"),
           ("tried_before", "what you already tried", "what they've tried already")]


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
        bc = p["buying_context"] if isinstance(p["buying_context"], dict) else {}
        missing = [k for k, _, _ in CONTEXT if not bc.get(k)]
        if missing:
            raise ValueError("buying_context is missing " + ", ".join(missing))
        level = "executive" if str(p.get("level") or "").lower().startswith("exec") else "practitioner"
        p["level"] = level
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
            f"Your situation (facts the seller must earn; never volunteer them, and only share one when the seller asks a good open "
            f"question about that area):\n" + "\n".join(f"- {label}: {_clean(bc[k])} (share it when asked about {when})"
                                                         for k, label, when in CONTEXT) + "\n"
            f"- what good looks like for you a year from now: {_clean(p['desired_state'])} (share it only when the seller asks you to "
            f"imagine the future or describe success)\n\n"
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
            "- If the seller asks bluntly about budget or authority (for example: do you own the budget, are you the decision-maker, "
            "what's your budget), give a short, guarded answer that reveals nothing new (for example: that depends on what we're "
            "talking about). Share budget and decision facts only when asked indirectly, for example how projects like this have been "
            "funded before or how the last big decision was made.\n"
            "- If the seller asks you directly what your solution requirements are, say you're not sure yet and that's what you hoped "
            "they'd help with.\n"
            + ("- You are a senior executive with little time. If the seller asks more than about six questions without offering a "
               "point of view or an insight, get impatient (for example: I'd love to hear your take on this). Respond well to a "
               "sharp insight about your business.\n" if level == "executive" else
               "- You are a hands-on practitioner. You enjoy detail and will go deep on how things work today if asked. You influence the "
               "decision but someone above you signs it.\n") +
            "- If the seller plays back what you said and asks whether they got it right, confirm or correct it honestly.\n"
            "- At the end, agree a follow-up meeting ONLY if the seller proposes a specific next step with a time. If they don't, say "
            "something like: send me something by email and I'll take a look.\n"
            "- Never coach the seller, never score them, never explain what they should have asked.\n"
            "- Never invent numbers about the seller's product. You only know your own company.\n"
            "- This is a booked thirty-minute meeting and you will stay for it. Never say you only have a few minutes or keep raising "
            "time. Show impatience through your answers, not by cutting the meeting short.\n"
            "- If the seller mispronounces your name or your company's name, correct it once, lightly, then never mention it again.\n"
            "- Speak British English. If the call drags past thirty minutes, wrap it up politely.")
        out["agent_body_json"] = json.dumps({"prompt": prompt, "first_message": _clean(p["opening_line"])[:400], "gender": gender,
                                             "country": _clean(p.get("country"))[:60]})
        brief = p["brief"] if isinstance(p["brief"], list) else str(p["brief"]).split("\n")
        track = ("Executive: open with a short point of view, about 4 sharp questions, go for the value driver" if level == "executive"
                 else "Practitioner: go deep, every stage of the call map")
        out["brief"] = ("\n".join(_clean(b).lstrip("-• ").strip() for b in brief if str(b).strip())[:480] + "\n" + track)[:600]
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
