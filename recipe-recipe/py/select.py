import json
import re


def main(input):
    """DETERMINISTIC: pick the guidance rows that apply to this job, read the job for rule-like signals, suggest a trigger."""
    job = " ".join(str(input.get(k) or "") for k in ("job", "systems", "volume", "notes"))
    text = " " + job.lower() + " "
    try:
        rows = json.loads(input.get("rows_json") or "[]")
    except Exception:
        rows = []
    cols = json.loads(input.get("cols_json") or "{}")   # field name -> column id
    get = lambda r, k: r.get(cols.get(k, k), r.get(k))
    picked = []
    for r in rows:
        if str(get(r, "active")).lower() in ("false", "0"):
            continue
        kws = [k.strip().lower() for k in str(get(r, "keywords") or "").split(",") if k.strip()]
        hit = "*" in kws or any(re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", text) for k in kws)
        if hit:
            picked.append({"id": str(get(r, "rule_id") or ""), "area": str(get(r, "area") or ""), "kind": str(get(r, "kind") or ""),
                           "rule": str(get(r, "rule") or ""), "why": str(get(r, "why") or "")})
    picked.sort(key=lambda p: (p["kind"] != "gotcha", p["id"]))
    signals = {
        "thresholds": re.findall(r"(?:over|above|under|below|more than|less than|at least|>=?|<=?)\s*[£$€]?\s*[\d,.]+[kmKM%]?", job),
        "money": re.findall(r"[£$€]\s?[\d,]+(?:\.\d+)?", job),
        "ids_or_patterns": sorted(set(m.lower() for m in re.findall(
            r"\b(?:order|invoice|ticket|case|account|customer|po|reference|ref)\s*(?:id|number|no|ref|reference)\b|\bemail address\b|\bpostcode\b|\bdates?\b|\bphone\b", text))),
        "schedule": sorted(set(re.findall(r"\b(?:every|daily|weekly|monthly|hourly|nightly|each morning|each day|each week|cron)\b", text))),
        "event": sorted(set(re.findall(r"\b(?:when|whenever|as soon as|new|lands|arrives|created|updated|submitted|received)\b", text))),
        "bulk": sorted(set(re.findall(r"\b(?:bulk|batch|all records|export|sync|thousands|backfill|csv|every row)\b", text))),
        "ai_work": sorted(set(re.findall(r"\b(?:summari[sz]e|classify|categori[sz]e|sentiment|tone|draft|write|rewrite|translate|judge|triage|decide|understand|free text|intent)\b", text))),
        "callers": sorted(set(re.findall(r"\b(?:api|endpoint|agent|genie|mcp|slack command|workbot|claude|bob)\b", text))),
    }
    if signals["callers"]:
        trigger = "API Platform endpoint or recipe function (called by an agent, app or another recipe)"
    elif signals["bulk"] and signals["schedule"]:
        trigger = "Scheduled trigger with a batch/bulk action"
    elif signals["schedule"] and not signals["event"]:
        trigger = "Scheduler (Clock) trigger"
    elif signals["event"]:
        trigger = "Real-time / webhook trigger on the source app if it has one, else a polling New/Updated trigger"
    else:
        trigger = "Unclear from the job description: ask"
    if signals["ai_work"]:   # judgement in the job means a Model Gateway call: pull in the AI rules too
        extra = [r for r in rows if any(k.strip().lower() in ("gateway", "llm") for k in str(get(r, "keywords") or "").split(","))]
        seen = {p["id"] for p in picked}
        for r in extra:
            if str(get(r, "rule_id")) not in seen and str(get(r, "active")).lower() not in ("false", "0"):
                picked.append({"id": str(get(r, "rule_id") or ""), "area": str(get(r, "area") or ""), "kind": str(get(r, "kind") or ""),
                               "rule": str(get(r, "rule") or ""), "why": str(get(r, "why") or "")})
        picked.sort(key=lambda p: (p["kind"] != "gotcha", p["id"]))
    # build-process rules (area tools) go straight to the checklist; the model only needs design rules
    rules_for_ai = "\n".join(f"[{p['id']}] ({p['area']}) {p['rule']}" for p in picked if p["area"] != "tools")
    return {"rules_for_ai": rules_for_ai, "rules_json": json.dumps(picked), "rule_count": str(len(picked)),
            "signals_json": json.dumps(signals), "trigger_hint": trigger}
