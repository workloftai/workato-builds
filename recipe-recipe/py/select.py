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
    today = str(input.get("today") or "")[:10]
    # Cap on rules sent to the AI (28 Dec, from Silk Data's 151 KB rulebook): row build=recipe-recipe key=max_ai_rules in the shared
    # build_settings table (H07); house rules never count against it and are always sent.
    cap = 30
    try:
        srows = json.loads(input.get("settings_rows_json") or "[]") or []
        scols = json.loads(input.get("settings_cols_json") or "{}") or {}
        sget = lambda r, k: r.get(scols.get(k, k), r.get(k))
        for r in srows:
            if str(sget(r, "build")) == "recipe-recipe" and str(sget(r, "key")) == "max_ai_rules":
                cap = max(5, int(float(str(sget(r, "value")))))
    except Exception:
        pass
    picked, expired = [], 0
    total_active = total_stale = 0
    for r in rows:
        if str(get(r, "active")).lower() in ("false", "0"):
            continue
        kind, rb = str(get(r, "kind") or ""), str(get(r, "review_by") or "")[:10]
        stale = kind != "house" and bool(rb) and bool(today) and rb < today   # past review date: kept, ranked last (M2)
        total_active += 1
        total_stale += stale
        kws = [k.strip().lower() for k in str(get(r, "keywords") or "").split(",") if k.strip()]
        n_hit = sum(1 for k in kws if k != "*" and re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", text))
        if "*" in kws or n_hit:
            expired += stale
            picked.append({"id": str(get(r, "rule_id") or ""), "area": str(get(r, "area") or ""), "kind": kind,
                           "rule": str(get(r, "rule") or ""), "why": str(get(r, "why") or ""), "hits": n_hit,
                           "always": "*" in kws, "stale": stale})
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
            rb = str(get(r, "review_by") or "")[:10]
            stale = str(get(r, "kind") or "") != "house" and bool(rb) and bool(today) and rb < today
            if str(get(r, "rule_id")) not in seen and str(get(r, "active")).lower() not in ("false", "0"):
                picked.append({"id": str(get(r, "rule_id") or ""), "area": str(get(r, "area") or ""), "kind": str(get(r, "kind") or ""),
                               "rule": str(get(r, "rule") or ""), "why": str(get(r, "why") or ""), "hits": 1,
                               "always": False, "stale": stale})
        picked.sort(key=lambda p: (p["kind"] != "gotcha", p["id"]))
    # Cap the design rules the AI reads: house rules always; the rest ranked by keyword hits, then gotchas before best practice,
    # then newer rules first (higher number). Tools rules go to the checklist, not the AI, so they are never capped.
    num = lambda i: int(re.sub(r"\D", "", i) or 0)
    # Always-apply ('*') rules sit outside the cap like house rules (M1, 28 Dec check). Expired rules stay in, ranked after live ones.
    house = [p for p in picked if (p["kind"] == "house" or p.get("always")) and p["area"] != "tools"]
    rest = [p for p in picked if not (p["kind"] == "house" or p.get("always")) and p["area"] != "tools"]
    rest.sort(key=lambda p: (bool(p.get("stale")), -p.get("hits", 0), p["kind"] != "gotcha", -num(p["id"])))
    keep, dropped = rest[:cap], rest[cap:]
    kept_ids = {p["id"] for p in house + keep}
    picked = [p for p in picked if p["id"] in kept_ids or p["area"] == "tools"]
    picked.sort(key=lambda p: (p["kind"] != "gotcha", p["id"]))
    for p in picked:
        for k in ("hits", "always", "stale"):
            p.pop(k, None)
    # build-process rules (area tools) go straight to the checklist; the model only needs design rules
    rules_for_ai = "\n".join(f"[{p['id']}] ({p['area']}) {p['rule']}" for p in picked if p["area"] != "tools")
    return {"rules_for_ai": rules_for_ai, "rules_json": json.dumps(picked), "rule_count": str(len(picked)),
            "rules_capped": str(len(dropped)), "rules_expired": str(expired), "rule_cap": str(cap),
            "expired_share": str(round(total_stale / total_active, 3) if total_active else 0),
            "signals_json": json.dumps(signals), "trigger_hint": trigger}
