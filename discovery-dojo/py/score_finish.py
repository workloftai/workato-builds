import json
import re

# Disco Dojo, recipe 2 step 6, DETERMINISTIC: parse the coach's JSON (G02/G10), keep only quotes that really appear in the
# transcript, clamp the scores, work out the overall score, and write the Telegram scorecard + the notify body + Build Ledger steps.
NAMES = {"short_open": "Short, open questions", "where_before_how": "Where before how",
         "conversation_not_survey": "Conversation, not survey", "confirm_then_open": "Confirm, then open",
         "one_then_silence": "One question, then silence", "pain_before_product": "Pain before product",
         "listen_and_play_back": "Listen and play it back", "use_their_facts": "Use their facts", "bridge": "Bridge into the demo",
         "honest_numbers": "Honest numbers", "indirect_not_blunt": "Indirect, never blunt"}
GATE_MARK = {"pass": "✅", "partial": "🟡", "miss": "❌"}
GATE_PTS = {"pass": 100, "partial": 50, "miss": 0}
PITCH = ["gate_business_pain", "gate_quantified", "gate_desired_state", "gate_requirements", "gate_mantra"]
CONTEXT_NAMES = {"mandate": "Mandate", "team": "Team", "reports_to": "Who they take it to", "decision_history": "Last big decision",
                 "budget_path": "Budget path", "others_who_care": "Who else cares", "why_now": "Why now",
                 "tried_before": "What they tried"}


def _json(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(text or "").strip())
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise ValueError("no JSON object in the coach reply")
        try:
            return json.loads(m.group(0))
        except Exception:
            return json.loads(m.group(0).replace("=>", ":"))


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", str(s or "").lower())).strip()


def _clean(s):
    return re.sub(r"\s*(—|-{2,3})\s*", ", ", str(s or "")).replace("–", "-").replace("*", "").strip()


VERDICT = {"right": ("✅", 100), "partly": ("🟡", 50), "missed": ("❌", 0)}


def _drill(input, out):
    """17 Dec: solution-matching drill. The AI marks each round; Python checks the rounds, scores, and writes the scorecard.
    scores_json = {card_id: 0|50|100}, which the next drill reads for spaced repetition."""
    pt = ct = 0
    try:
        rounds = json.loads(input.get("rounds_json") or "[]")
        gb = input.get("gateway_body")
        body = json.loads(gb) if isinstance(gb, str) else (gb or {})
        content = body["choices"][0]["message"]["content"]
        u = body.get("usage") or {}
        pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        c = _json(content)
        marks = {}
        for m in c.get("rounds") or []:
            try:
                marks[int(m.get("round"))] = m
            except Exception:
                pass
        scores, lines, missed = {}, [], []
        for r in rounds:
            m = marks.get(int(r["round"])) or {"verdict": "missed", "answer": "not marked", "why": ""}
            v = str(m.get("verdict") or "missed").strip().lower()
            v = v if v in VERDICT else "missed"
            icon, pts = VERDICT[v]
            scores[r["card_id"]] = pts
            if v != "right":
                missed.append(r["product"])
            ans = _clean(m.get("answer"))[:90]
            lines.append(f"{icon} {r['round']}. {r['product']}" + (f" (you said: {ans})" if ans and v != "right" else "")
                         + (f"\n   {_clean(m.get('why'))[:220]}" if m.get("why") else ""))
        right = sum(1 for p in scores.values() if p == 100)
        part = sum(1 for p in scores.values() if p == 50)
        overall = round(sum(scores.values()) / len(scores)) if scores else 0
        meta = json.loads(input.get("metrics_json") or "{}")
        card = ["🥋 Disco Dojo drill scorecard", f"{input.get('persona') or ''}, {len(rounds)} rounds, {meta.get('duration', '?')}", "",
                f"Score: {overall}/100. Right {right}, partly {part}, missed {len(rounds) - right - part}.", ""] + lines
        if missed:
            card += ["", "Coming up more often next time: " + ", ".join(missed)]
        if c.get("summary"):
            card += ["", _clean(c["summary"])]
        text = "\n".join(card)[:3900]
        out.update(ok="yes", scores_json=json.dumps(scores), overall=str(overall), pains_uncovered=f"{right}/{len(rounds)}",
                   fixes=json.dumps([{"round": r["round"], "product": r["product"]} for r in rounds if scores.get(r["card_id"]) != 100]),
                   scorecard=text)
    except Exception as e:
        out["error"] = f"drill marking failed: {e}"[:300]
        out["scorecard"] = "🥋 Disco Dojo: I got your drill but couldn't mark it this time (" + out["error"] + ")."
    out["notify_body_json"] = json.dumps({"chat_id": input.get("chat") or "", "text": out["scorecard"]})
    out["steps_json"] = json.dumps([
        {"n": 1, "name": "Guard, spot the drill, build the marking request (Python)", "role": "WORKFLOW",
         "chars_in": len(str(input.get("transcript_text") or ""))},
        {"n": 2, "name": "Mark each round against the hidden answers (Model Gateway)", "role": "AI", "ai_prompt_tokens": pt,
         "ai_completion_tokens": ct},
        {"n": 3, "name": "Check the rounds, score, write the scorecard (Python)", "role": "WORKFLOW", "chars_out": len(out["scorecard"])},
        {"n": 4, "name": "Store the session + send the scorecard on Telegram", "role": "ACTION"}])
    return out


def main(input):
    out = {"ok": "no", "error": "", "scores_json": "{}", "overall": "", "pains_uncovered": "", "fixes": "", "best_quote": "",
           "worst_quote": "", "scorecard": "", "notify_body_json": "", "steps_json": "[]"}
    if input.get("mode") == "drill":
        return _drill(input, out)
    seller = _norm(" ".join(l.split(": ", 1)[1] for l in str(input.get("transcript_text") or "").splitlines()
                            if "] SELLER: " in l))
    real = lambda q: bool(q) and len(_norm(q)) >= 8 and _norm(q) in seller
    pt = ct = 0
    try:
        gb = input.get("gateway_body")
        body = json.loads(gb) if isinstance(gb, str) else (gb or {})
        content = body["choices"][0]["message"]["content"]
        u = body.get("usage") or {}
        pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
        c = _json(content)
        scores = {}
        for k, v in (c.get("scores") or {}).items():
            if k in NAMES:
                try:
                    scores[k] = max(0, min(100, int(round(float(v)))))
                except Exception:
                    pass
        if len(scores) < 5:
            raise ValueError("the coach scored fewer than 5 rules")
        m = json.loads(input.get("metrics_json") or "{}")
        # call-map gates (17 Dec v2): pass / partial / miss, in call order; evidence quotes must be real SELLER words
        glist = [g for g in (m.get("_gates") or []) if isinstance(g, list) and len(g) == 2]
        graw = c.get("gates") if isinstance(c.get("gates"), dict) else {}
        gates = {k: (str(graw.get(k) or "miss").strip().lower() if str(graw.get(k) or "").strip().lower() in GATE_PTS else "miss")
                 for k, _ in glist}
        gev = c.get("gate_evidence") if isinstance(c.get("gate_evidence"), dict) else {}
        rule_score = round(sum(scores.values()) / len(scores))
        gate_score = round(sum(GATE_PTS[v] for v in gates.values()) / len(gates)) if gates else None
        overall = round((rule_score + gate_score) / 2) if gate_score is not None else rule_score
        ctx_keys = [k for k in CONTEXT_NAMES if k in (m.get("_context") or [])]
        ctx_got = {str(x) for x in (c.get("context_uncovered") or [])} & set(ctx_keys)
        pains = json.loads(input.get("pains_json") or "[]")
        got = sorted({int(x) for x in (c.get("pains_uncovered") or []) if str(x).isdigit() and 1 <= int(x) <= len(pains)})
        best, worst = c.get("best_moment") or {}, c.get("worst_moment") or {}
        bq = _clean(best.get("quote")) if real(best.get("quote")) else ""
        wq = _clean(worst.get("quote")) if real(worst.get("quote")) else ""
        fixes = []
        for fx in (c.get("fixes") or [])[:3]:
            if not isinstance(fx, dict) or not fx.get("try"):
                continue
            was = _clean(fx.get("instead_of")) if real(fx.get("instead_of")) else ""
            fixes.append({"rule": NAMES.get(fx.get("rule"), dict(glist).get(fx.get("rule"), "")), "instead_of": was, "try": _clean(fx["try"])[:240]})
        lines = [f"🥋 Disco Dojo scorecard",
                 f"{input.get('persona') or 'Prospect'}, {input.get('company') or ''}",
                 "",
                 f"Overall: {overall}/100. Pains uncovered: {len(got)} of {len(pains)}. Call length: {m.get('duration', '?')}.",
                 f"Buyer: {'executive (short point of view, about 4 sharp questions)' if m.get('level') == 'executive' else 'practitioner (go deep)'}",
                 "",
                 "The numbers (counted, not judged)",
                 f"- You talked {m.get('talk_ratio_time', '?')}% of the time (aim for under 40%)",
                 f"- {m.get('questions', 0)} questions: {m.get('open', 0)} open, {m.get('closed', 0)} closed, {m.get('other', 0)} other",
                 f"- Stacked questions: {m.get('stacked_turns', 0)} turn{'s' if m.get('stacked_turns') != 1 else ''}",
                 f"- First product mention: " + (f"{m['first_product_mention']['at']}" if m.get("first_product_mention") else "never"),
                 f"- Longest monologue: {m.get('longest_monologue_words', 0)} words",
                 "",
                 ]
        if gates:
            passed = sum(v == "pass" for v in gates.values())
            pitch = [k for k in PITCH if k in gates]
            ready = sum(gates[k] == "pass" for k in pitch)
            lines += [f"The call map: {passed} of {len(gates)} gates passed (gates score {gate_score}, house rules {rule_score})"]
            for k, label in glist:
                ev = _clean(gev.get(k)) if gates[k] != "miss" and real(gev.get(k)) else ""
                lines.append(f"{GATE_MARK[gates[k]]} {label}" + (f": \"{ev[:90]}\"" if ev else ""))
            if pitch:
                lines += ["", f"Earned the screen? {ready} of {len(pitch)} ready-to-pitch checks"
                          + (" ✅" if ready == len(pitch) else " (3 or fewer: keep diagnosing or book another meeting)" if ready <= 3 else "")]
            lines.append("")
        if ctx_keys:
            lines.append("What you learned about them: " + ", ".join(
                f"{'✅' if k in ctx_got else '❌'} {CONTEXT_NAMES.get(k, k)}" for k in ctx_keys))
            lines.append("")
        lines.append("House rules, weakest first")
        for k, v in sorted(scores.items(), key=lambda kv: kv[1]):
            lines.append(f"- {NAMES[k]}: {v}")
        if bq:
            lines += ["", f"Best moment: \"{bq}\"", _clean(best.get("why"))]
        if wq:
            lines += ["", f"Worst moment: \"{wq}\"", _clean(worst.get("why"))]
        if fixes:
            lines += ["", "3 fixes for next time"]
            for i, fx in enumerate(fixes, 1):
                lines.append(f"{i}. " + (f"Instead of \"{fx['instead_of']}\", try: " if fx["instead_of"] else "Try: ") + f"\"{fx['try']}\"")
        lines += ["", "The hidden pains"]
        for i, p in enumerate(pains, 1):
            lines.append(f"{'✅' if i in got else '❌'} {_clean(p)}")
        if c.get("summary"):
            lines += ["", _clean(c["summary"])]
        card = "\n".join(l for l in lines if l is not None)[:3900]
        out.update(ok="yes", scores_json=json.dumps({**scores, **{k: GATE_PTS[v] for k, v in gates.items()}}), overall=str(overall), pains_uncovered=f"{len(got)}/{len(pains)}",
                   fixes=json.dumps(fixes), best_quote=bq, worst_quote=wq, scorecard=card)
    except Exception as e:
        out["error"] = f"scoring failed: {e}"[:300]
        out["scorecard"] = ("🥋 Disco Dojo: I got your call but couldn't score it this time (" + out["error"] + "). "
                            "The counts: " + str(input.get("metrics_text") or ""))[:3900]
    out["notify_body_json"] = json.dumps({"chat_id": input.get("chat") or "", "text": out["scorecard"]})
    out["steps_json"] = json.dumps([
        {"n": 1, "name": "Guard, pick the prospect, count talk ratio and questions (Python)", "role": "WORKFLOW",
         "chars_in": len(str(input.get("transcript_text") or ""))},
        {"n": 2, "name": "Judge the call against the house rules (Model Gateway)", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
        {"n": 3, "name": "Check quotes, score, write the scorecard (Python)", "role": "WORKFLOW", "chars_out": len(out["scorecard"])},
        {"n": 4, "name": "Store the session + send the scorecard on Telegram", "role": "ACTION"}])
    return out
