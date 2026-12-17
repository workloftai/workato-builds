import json
import re
from datetime import datetime, timezone

# Disco Dojo, recipe 2 step 3, DETERMINISTIC: guard the webhook, pick the prospect, count everything with one right answer
# (talk ratio, questions, open vs closed, stacked questions, first product mention, longest monologue), and build the ONE
# Model Gateway request that judges the call against Alf's house-style rubric. In ElevenLabs, "user" is Alf (the seller) and
# "agent" is the prospect.
OPEN = ("what", "how", "why", "where", "when", "who", "which", "tell me", "walk me", "talk me", "take me", "describe", "explain",
        "help me understand", "paint me", "what's", "how's", "where's", "who's", "why's")
CLOSED = ("is", "are", "do", "does", "did", "can", "could", "would", "will", "have", "has", "had", "should", "shall", "may", "might",
          "was", "were", "am", "isn't", "aren't", "don't", "doesn't", "didn't", "can't", "couldn't", "wouldn't", "won't",
          "haven't", "hasn't", "any", "so is", "so are", "so do", "and is", "and are", "and do", "can i confirm")
PRODUCT = re.compile(r"\b(workato|mcp|model gateway|gateway|genie|agent studio|our platform|our product|recipes?|demo|share my screen|"
                     r"show you|control plane)\b", re.I)


def _rows(rows_json, cols_json):
    try:
        rows = json.loads(rows_json or "[]") or []
        cols = json.loads(cols_json or "{}") or {}
    except Exception:
        return []
    back = {v: k for k, v in cols.items()}
    out = []
    for r in rows:
        if isinstance(r, dict):
            out.append({back.get(k, k): v for k, v in r.items()})
    return out


def _mmss(s):
    s = int(round(float(s or 0)))
    return f"{s // 60}:{s % 60:02d}"


def _qtype(sentence):
    s = re.sub(r"^(and|so|ok|okay|right|great|thanks|got it|interesting|sure|well|um|uh)[,\s]+", "", sentence.strip().lower())
    if any(s.startswith(w + " ") or s.startswith(w + ",") or s == w for w in OPEN):
        return "open"
    if any(s.startswith(w + " ") for w in CLOSED):
        return "closed"
    return "other"


def _drill(input, turns, out):
    """The newest drill loaded before this call; one request that marks every round against the hidden answers."""
    drills = sorted(_rows(input.get("drills_json"), input.get("drills_cols_json")), key=lambda d: d.get("created") or "", reverse=True)
    drills = [d for d in drills if d.get("status") == "ready"]
    if not drills:
        out["reason"] = "drill call but no drill on file"
        return out
    d = drills[0]
    try:
        rounds = json.loads(d.get("rounds_json") or "[]")
    except Exception:
        rounds = []
    if not rounds:
        out["reason"] = "drill has no rounds"
        return out
    dur = float(input.get("duration") or 0) or float(turns[-1].get("time_in_call_secs") or 0)
    lines = [f"[{_mmss(t.get('time_in_call_secs'))}] {'SELLER' if t.get('role') == 'user' else 'QUIZMASTER'}: "
             f"{' '.join(str(t['message']).split())}" for t in turns]
    transcript = "\n".join(lines)
    key = "\n".join(f"Round {r['round']}: correct product = {r['product']} ({r.get('what_it_does', '')[:300]})"
                     + (f"; a close alternative that earns at most partly = {r['near_miss']}" if r.get("near_miss") else "")
                     + f"\n  Scenario: {r['scenario']}" for r in rounds)
    system = (
        "You mark a sales practice drill. A QUIZMASTER read scenarios aloud; after each one the SELLER named the Workato product they "
        "think fits and why. Mark only the SELLER's answers, only from the transcript. For each round: right = the seller named the "
        "correct product (or an unmistakable description of it, allowing for speech-to-text mangling of product names); partly = "
        "the right product family or a close alternative, or the right product with a wrong reason; missed = wrong, no answer or "
        "skipped. If a round was never reached, mark it missed with answer \"not reached\".\n\n"
        f"Answer key:\n{key}\n\n"
        "Return ONLY a JSON object, no code fences: {\"rounds\": [{\"round\": number, \"answer\": the seller's answer in at most "
        "12 words, \"verdict\": \"right\" or \"partly\" or \"missed\", \"why\": one sentence on why the correct product fits, in plain "
        "words}], \"summary\": two sentences, direct and encouraging, naming the pattern in what they missed}. British English, no "
        "em-dashes.")
    req = {"model": "alf-builds", "max_tokens": 2500, "reasoning_effort": "low",
           "messages": [{"role": "system", "content": system}, {"role": "user", "content": "Transcript:\n" + transcript[:30000]}]}
    out.update(allowed="yes", mode="drill", prospect_id=d.get("drill_id") or "", company="Solution drill",
               persona=f"Level {d.get('level') or '?'}", duration=str(int(dur)), rounds_json=json.dumps(rounds),
               metrics_json=json.dumps({"duration": _mmss(dur), "duration_secs": int(dur), "rounds": len(rounds),
                                        "level": d.get("level") or ""}),
               metrics_text=f"{len(rounds)} rounds, level {d.get('level')}, {_mmss(dur)}", transcript_text=transcript,
               request_json=json.dumps(req))
    return out


def main(input):
    out = {"allowed": "no", "reason": "", "test": "no", "mode": "prospect", "rounds_json": "[]", "chat": "", "conversation_id": "", "prospect_id": "", "company": "",
           "persona": "", "duration": "0", "metrics_json": "{}", "metrics_text": "", "request_json": "", "transcript_text": "",
           "pains_json": "[]", "created": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")}
    try:
        params = json.loads(input.get("params_json") or "{}") or {}
    except Exception:
        params = {}
    if not input.get("secret") or str(params.get("s") or "") != input.get("secret"):
        out["reason"] = "secret missing or wrong"
        return out
    if str(input.get("event_type") or "") != "post_call_transcription":
        out["reason"] = "not a transcript event: " + str(input.get("event_type"))[:40]
        return out
    if str(input.get("agent_id") or "") != input.get("our_agent"):
        out["reason"] = "another agent"
        return out
    chat = str(params.get("chat") or input.get("default_chat") or "")
    out.update(chat=chat, test="yes" if chat == "1" else "no", conversation_id=str(input.get("conversation_id") or "")[:80])
    try:
        turns = json.loads(input.get("transcript_json") or "[]") or []
    except Exception:
        turns = []
    turns = [t for t in turns if isinstance(t, dict) and str(t.get("message") or "").strip()]
    if len([t for t in turns if t.get("role") == "user"]) < 2:
        out["reason"] = "call too short to score (fewer than 2 seller turns)"
        return out
    # 17 Dec: a solution-matching drill (the quizmaster's first words always start "Disco Dojo drill") is marked, not coached
    first_agent = next((str(t["message"]) for t in turns if t.get("role") != "user"), "")
    if first_agent.strip().lower().startswith("disco dojo drill"):
        return _drill(input, turns, out)
    # the prospect: the newest one loaded into the agent before this call started
    pros = _rows(input.get("prospects_json"), input.get("prospects_cols_json"))
    pros = [p for p in pros if p.get("status") == "ready"]
    pros.sort(key=lambda p: p.get("created") or "", reverse=True)
    if not pros:
        out["reason"] = "no prospect on file"
        return out
    pr = pros[0]
    try:
        pj = json.loads(pr.get("prospect_json") or "{}")
    except Exception:
        pj = {}
    pains = [x.get("pain") for x in (pj.get("hidden_pains") or []) if isinstance(x, dict)][:3]
    out.update(prospect_id=pr.get("prospect_id") or "", company=pr.get("company") or "", persona=pr.get("persona") or "",
               pains_json=json.dumps(pains))
    # metrics
    dur = float(input.get("duration") or 0) or float(turns[-1].get("time_in_call_secs") or 0)
    words = {"user": 0, "agent": 0}
    secs = {"user": 0.0, "agent": 0.0}
    q_total = q_open = q_closed = q_other = stacked = 0
    first_product = None
    longest = 0
    seller_turn = 0
    lines = []
    for i, t in enumerate(turns):
        role = "user" if t.get("role") == "user" else "agent"
        msg = re.sub(r"\s+", " ", str(t["message"])).strip()
        n = len(msg.split())
        words[role] += n
        start = float(t.get("time_in_call_secs") or 0)
        end = float(turns[i + 1].get("time_in_call_secs") or start) if i + 1 < len(turns) else dur
        # speaking time = the gap to the next turn, capped by a generous speaking rate (2 words/s + 2 s), so a silent tail
        # (the last turn runs until hang-up) doesn't count as talking
        secs[role] += max(0.0, min(end - start, n / 2.0 + 2))
        lines.append(f"[{_mmss(start)}] {'SELLER' if role == 'user' else 'BUYER'}: {msg}")
        if role != "user":
            continue
        seller_turn += 1
        longest = max(longest, n)
        sentences = [s for s in re.split(r"(?<=[.?!])\s+", msg) if s.strip()]
        prompts = ("tell me", "walk me", "talk me", "take me", "describe", "explain", "help me understand", "paint me")
        qs = [s for s in sentences if s.strip().endswith("?") or _qtype(s) == "open" and
              re.sub(r"^(and|so|ok|okay|right|great|thanks|well)[,\s]+", "", s.strip().lower()).startswith(prompts)]
        q_total += len(qs)
        for s in qs:
            k = _qtype(s)
            q_open += k == "open"
            q_closed += k == "closed"
            q_other += k == "other"
        if len(qs) >= 2:
            stacked += 1
        if first_product is None and PRODUCT.search(msg):
            first_product = {"turn": seller_turn, "at": _mmss(start), "secs": round(start)}
    tw = words["user"] + words["agent"] or 1
    ts = secs["user"] + secs["agent"] or 1
    m = {"duration": _mmss(dur), "duration_secs": round(dur), "seller_turns": seller_turn,
         "talk_ratio_words": round(100 * words["user"] / tw), "talk_ratio_time": round(100 * secs["user"] / ts),
         "questions": q_total, "open": q_open, "closed": q_closed, "other": q_other, "stacked_turns": stacked,
         "first_product_mention": first_product, "longest_monologue_words": longest}
    out["metrics_json"] = json.dumps(m)
    out["duration"] = str(round(dur))
    fp = f"{first_product['at']} (your turn {first_product['turn']})" if first_product else "never"
    out["metrics_text"] = (f"You talked {m['talk_ratio_time']}% of the time ({m['talk_ratio_words']}% of the words). "
                           f"{q_total} questions: {q_open} open, {q_closed} closed, {q_other} other. Stacked questions in {stacked} "
                           f"turn{'s' if stacked != 1 else ''}. First product mention: {fp}. Longest monologue: {longest} words.")
    transcript = "\n".join(lines)
    out["transcript_text"] = transcript[:60000]
    # the ONE judgement request. dojo_rubric holds two kinds of row (17 Dec v2): house-style rules, and call-map gates (key
    # "gate_...", rule "<Label> | <what counts>", position g01..g14 in call order; ~/workato/discovery-framework/CALL-MAP.md)
    rows = _rows(input.get("rubric_json"), input.get("rubric_cols_json"))
    rows.sort(key=lambda r: r.get("position") or "")
    rub = [r for r in rows if r.get("key") and not str(r["key"]).startswith("gate_")]
    gates = [r for r in rows if str(r.get("key") or "").startswith("gate_")]
    rubric = "\n".join(f"- {r.get('key')}: {r.get('rule')} Good looks like: {r.get('good_looks_like')}" for r in rub)
    keys = [r.get("key") for r in rub]
    glist = []
    for r in gates:
        label, _, what = str(r.get("rule") or "").partition(" | ")
        glist.append({"key": r["key"], "label": label.strip() or r["key"], "what": (what or label).strip()})
    gate_text = "\n".join(f"- {g['key']} ({g['label']}): {g['what']}" for g in glist)
    bc = pj.get("buying_context") if isinstance(pj.get("buying_context"), dict) else {}
    level = pj.get("level") or "practitioner"
    m["level"] = level
    m["_gates"] = [[g["key"], g["label"]] for g in glist]
    m["_context"] = sorted(bc)
    out["metrics_json"] = json.dumps(m)
    context_text = "\n".join(f"- {k}: {v}" for k, v in bc.items())
    if pj.get("desired_state"):
        context_text += f"\n- desired_state: {pj['desired_state']}"
    system = (
        "You are a strict, fair sales coach scoring a practice DISCOVERY call. SELLER is the person practising; BUYER is a role-played "
        "prospect. Judge only the SELLER, only from the transcript. The counts below were measured by code: use them, never recount.\n\n"
        f"House rules (score each 0 to 100):\n{rubric}\n\n"
        + (f"Call-map gates, in call order. For each, decide pass (clearly achieved), partial (attempted or half there) or miss:\n"
           f"{gate_text}\n\n" if glist else "")
        + f"The buyer's hidden pains (the seller did not know them):\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(pains, 1)) + "\n\n"
        + (f"The buyer's hidden situation (the seller had to earn these with indirect questions):\n{context_text}\n\n" if context_text else "")
        + f"Buyer level: {level}. " + ("With an executive, a short point of view and about 4 sharp questions is good practice; judge the "
                                       "gates on whether the information was obtained, not on the number of questions.\n\n"
                                       if level == "executive" else "With a practitioner, going deep through every stage is good practice.\n\n")
        + f"Measured: {out['metrics_text']}\n\n"
        "Return ONLY a JSON object, no code fences, with keys: "
        "scores (object with exactly these keys: " + ", ".join(keys) + "; integer 0 to 100 each), "
        + ("gates (object with exactly these keys: " + ", ".join(g["key"] for g in glist) + "; each value pass, partial or miss), "
           "gate_evidence (object: for each gate that is pass or partial, the SELLER's exact words that earned it, copied from the "
           "transcript), " if glist else "")
        + ("context_uncovered (list of the hidden situation keys the BUYER actually revealed out loud), " if bc else "")
        + "pains_uncovered (list of the numbers 1 to 3 of the hidden pains the buyer actually said out loud), "
        "best_moment (object: quote = the SELLER's exact words copied from the transcript, why = one sentence), "
        "worst_moment (object: quote = the SELLER's exact words copied from the transcript, why = one sentence), "
        "fixes (list of exactly 3 objects: rule = one of the rule or gate keys, instead_of = the seller's exact words, try = a better "
        "question in the house style: short, open, one idea, plain words), "
        "summary (two sentences, direct, encouraging but honest). "
        "Quotes must be copied word for word from SELLER lines. British English, no em-dashes.")
    req = {"model": "alf-builds", "max_tokens": 4000, "reasoning_effort": "low",
           "messages": [{"role": "system", "content": system}, {"role": "user", "content": "Transcript:\n" + transcript[:40000]}]}
    out["request_json"] = json.dumps(req)
    out["allowed"] = "yes"
    return out
