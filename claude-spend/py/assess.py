import json

# Claude spend, Run step 2, DETERMINISTIC (H01): thresholds and the doc line. No AI anywhere in this build.
# Day over DAY_LIMIT, or month to date over MONTH_SHARE of MONTH_LIMIT, trips the alert. Unpriced models are flagged, not guessed.
DAY_LIMIT = 10.0      # USD for one day
MONTH_LIMIT = 110.0   # USD, the monthly limit on the account
MONTH_SHARE = 0.8     # alert at 80% of it


def _dec(v):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "{}")
            except Exception:
                return {}
    return v if isinstance(v, dict) else {}


def main(input):
    test = str(input.get("test") or "").strip().lower() in ("yes", "true", "1", "fail")
    out = {"ok": "no", "error": "", "date": "", "line": "", "breach": "no", "reason": "", "doc_body_json": "", "alert_body_json": "",
           "day_usd": "", "month_usd": "", "steps_json": "[]", "is_test": "yes" if test else "no"}
    if str(input.get("test") or "").strip().lower() == "fail":   # forced-fail test: proves the catch block runs (alert route, no page)
        out["error"] = "forced failure (test=fail)"
        return out
    vps = _dec(input.get("vps_json"))
    res = _dec(vps.get("result_json")) if "result_json" in vps else vps
    if res.get("status") != "ok" or not res.get("date"):
        out["error"] = "no spend figures from the VPS: " + str(res.get("error") or vps.get("error") or "empty answer")[:200]
        return out
    day, month = res.get("day") or {}, res.get("month") or {}
    try:
        d_usd, m_usd = float(day.get("usd") or 0), float(month.get("usd") or 0)
    except Exception:
        out["error"] = "spend figures are not numbers"
        return out
    reasons = []
    if d_usd > DAY_LIMIT:
        reasons.append(f"{res['date']} cost ${d_usd:.2f}, over the ${DAY_LIMIT:.0f} day limit")
    if m_usd > MONTH_SHARE * MONTH_LIMIT:
        reasons.append(f"month to date ${m_usd:.2f} is over {MONTH_SHARE:.0%} of ${MONTH_LIMIT:.0f}")
    unpriced = sorted(set((day.get("unpriced_models") or []) + (month.get("unpriced_models") or [])))
    no_model = int(day.get("calls_no_model") or 0)
    if unpriced:   # a call we can't price means the totals are too low: alert, never guess a price
        reasons.append("unpriced models: " + ", ".join(unpriced))
    if no_model:
        reasons.append(f"{no_model} calls with no model name (unpriced)")
    line = str(res.get("line") or "").strip()
    unt = (day.get("by_caller") or {}).get("untagged")   # calls the meter could not tie to a caller
    if unt and "untagged $" not in line:
        line += f" untagged ${float(unt.get('usd') or 0):.2f}."
    line += f" Month to date: ${m_usd:.2f} of ${MONTH_LIMIT:.0f}."
    out.update(ok="yes", date=res["date"], line=line, day_usd=f"{d_usd:.2f}", month_usd=f"{m_usd:.2f}",
               breach="yes" if reasons else "no", reason="; ".join(reasons))
    t = "yes" if test else "no"
    out["is_test"] = t
    out["doc_body_json"] = json.dumps({"date": res["date"], "text": line, "test": t})
    text = ("Claude spend: " + out["reason"]) if reasons else ""
    out["alert_body_json"] = json.dumps({"status": "fail" if reasons else "ok", "text": text, "test": t})
    out["steps_json"] = json.dumps([{"n": 1, "name": "Spend figures from the meter (VPS)", "role": "ACTION"},
                                    {"n": 2, "name": "Thresholds and the line (Python)", "role": "WORKFLOW"},
                                    {"n": 3, "name": "Line into the Google Doc (VPS, once per date)", "role": "ACTION"},
                                    {"n": 4, "name": "Alert or all-clear (VPS, bob-alert)", "role": "ACTION"}])
    return out
