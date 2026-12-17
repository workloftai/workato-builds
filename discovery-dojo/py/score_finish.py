import json
import re

# Discovery Dojo, recipe 2 step 6, DETERMINISTIC: parse the coach's JSON (G02/G10), keep only quotes that really appear in the
# transcript, clamp the scores, work out the overall score, and write the Telegram scorecard + the notify body + Build Ledger steps.
NAMES = {"short_open": "Short, open questions", "where_before_how": "Where before how",
         "conversation_not_survey": "Conversation, not survey", "confirm_then_open": "Confirm, then open",
         "one_then_silence": "One question, then silence", "pain_before_product": "Pain before product",
         "listen_and_play_back": "Listen and play it back", "use_their_facts": "Use their facts", "bridge": "Bridge into the demo",
         "honest_numbers": "Honest numbers"}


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


def main(input):
    out = {"ok": "no", "error": "", "scores_json": "{}", "overall": "", "pains_uncovered": "", "fixes": "", "best_quote": "",
           "worst_quote": "", "scorecard": "", "notify_body_json": "", "steps_json": "[]"}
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
        overall = round(sum(scores.values()) / len(scores))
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
            fixes.append({"rule": NAMES.get(fx.get("rule"), ""), "instead_of": was, "try": _clean(fx["try"])[:240]})
        m = json.loads(input.get("metrics_json") or "{}")
        lines = [f"🥋 Discovery Dojo scorecard",
                 f"{input.get('persona') or 'Prospect'}, {input.get('company') or ''}",
                 "",
                 f"Overall: {overall}/100. Pains uncovered: {len(got)} of {len(pains)}. Call length: {m.get('duration', '?')}.",
                 "",
                 "The numbers (counted, not judged)",
                 f"- You talked {m.get('talk_ratio_time', '?')}% of the time (aim for under 40%)",
                 f"- {m.get('questions', 0)} questions: {m.get('open', 0)} open, {m.get('closed', 0)} closed, {m.get('other', 0)} other",
                 f"- Stacked questions: {m.get('stacked_turns', 0)} turn{'s' if m.get('stacked_turns') != 1 else ''}",
                 f"- First product mention: " + (f"{m['first_product_mention']['at']}" if m.get("first_product_mention") else "never"),
                 f"- Longest monologue: {m.get('longest_monologue_words', 0)} words",
                 "",
                 "Per rule, weakest first"]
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
        out.update(ok="yes", scores_json=json.dumps(scores), overall=str(overall), pains_uncovered=f"{len(got)}/{len(pains)}",
                   fixes=json.dumps(fixes), best_quote=bq, worst_quote=wq, scorecard=card)
    except Exception as e:
        out["error"] = f"scoring failed: {e}"[:300]
        out["scorecard"] = ("🥋 Discovery Dojo: I got your call but couldn't score it this time (" + out["error"] + "). "
                            "The counts: " + str(input.get("metrics_text") or ""))[:3900]
    out["notify_body_json"] = json.dumps({"chat_id": input.get("chat") or "", "text": out["scorecard"]})
    out["steps_json"] = json.dumps([
        {"n": 1, "name": "Guard, pick the prospect, count talk ratio and questions (Python)", "role": "WORKFLOW",
         "chars_in": len(str(input.get("transcript_text") or ""))},
        {"n": 2, "name": "Judge the call against the house rules (Model Gateway)", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
        {"n": 3, "name": "Check quotes, score, write the scorecard (Python)", "role": "WORKFLOW", "chars_out": len(out["scorecard"])},
        {"n": 4, "name": "Store the session + send the scorecard on Telegram", "role": "ACTION"}])
    return out
