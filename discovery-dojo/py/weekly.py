import json
from datetime import datetime, timedelta, timezone

# Disco Dojo, recipe 3 step 2, DETERMINISTIC: this week's sessions vs everything before, per rule, as plain text.
# No AI. Skips (has_text = no) when there were no sessions in the last 7 days or only test sessions.
NAMES = {"short_open": "Short, open questions", "where_before_how": "Where before how",
         "conversation_not_survey": "Conversation, not survey", "confirm_then_open": "Confirm, then open",
         "one_then_silence": "One question, then silence", "pain_before_product": "Pain before product",
         "listen_and_play_back": "Listen and play it back", "use_their_facts": "Use their facts", "bridge": "Bridge into the demo",
         "honest_numbers": "Honest numbers", "indirect_not_blunt": "Indirect, never blunt",
         "gate_intended_outcomes": "Gate: their outcomes first", "gate_upfront_contract": "Gate: set up the call",
         "gate_mandate": "Gate: mandate", "gate_team": "Gate: team", "gate_reporting_line": "Gate: who they take it to",
         "gate_business_pain": "Gate: business pain", "gate_quantified": "Gate: quantified", "gate_implicated": "Gate: who else",
         "gate_tried_why_now": "Gate: tried / why now", "gate_desired_state": "Gate: desired state",
         "gate_requirements": "Gate: requirements, indirectly", "gate_budget_path": "Gate: budget path",
         "gate_mantra": "Gate: the Mantra", "gate_next_step": "Gate: next step booked"}


def _rows(rows_json, cols_json):
    try:
        rows = json.loads(rows_json or "[]") or []
        cols = json.loads(cols_json or "{}") or {}
    except Exception:
        return []
    back = {v: k for k, v in cols.items()}
    return [{back.get(k, k): v for k, v in r.items()} for r in rows if isinstance(r, dict)]


def _avg(xs):
    return round(sum(xs) / len(xs)) if xs else None


def main(input):
    rows = [r for r in _rows(input.get("sessions_json"), input.get("sessions_cols_json")) if r.get("chat") != "1" and r.get("overall")
            and not str(r.get("prospect_id") or "").startswith("d-")]   # drills (d-) have their own scores, not house rules
    cut = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    week = [r for r in rows if (r.get("created") or "") >= cut]
    before = [r for r in rows if (r.get("created") or "") < cut]
    out = {"has_text": "no", "notify_body_json": "", "sessions": str(len(week))}
    if not week:
        return out

    def per_rule(rs):
        acc = {}
        for r in rs:
            try:
                for k, v in json.loads(r.get("scores_json") or "{}").items():
                    acc.setdefault(k, []).append(int(v))
            except Exception:
                pass
        return {k: _avg(v) for k, v in acc.items()}
    now, then = per_rule(week), per_rule(before)
    ov_now = _avg([int(r["overall"]) for r in week if str(r.get("overall")).isdigit()])
    ov_then = _avg([int(r["overall"]) for r in before if str(r.get("overall")).isdigit()])
    lines = [f"🥋 Disco Dojo: your week",
             f"{len(week)} practice call{'s' if len(week) != 1 else ''} this week. Average score {ov_now}/100"
             + (f" (before: {ov_then}, {'+' if ov_now - ov_then >= 0 else ''}{ov_now - ov_then})." if ov_then is not None else "."),
             "", "Per rule, this week" + (" vs before" if then else "")]
    for k, v in sorted(now.items(), key=lambda kv: kv[1]):
        t = then.get(k)
        lines.append(f"- {NAMES.get(k, k)}: {v}" + (f" ({'+' if v - t >= 0 else ''}{v - t})" if t is not None else ""))
    weakest = min(now.items(), key=lambda kv: kv[1])[0]
    lines += ["", f"Focus next week: {NAMES.get(weakest, weakest)}. Start a call with /dojo when you're ready."]
    out.update(has_text="yes", notify_body_json=json.dumps({"chat_id": input.get("chat") or "", "text": "\n".join(lines)}))
    return out
