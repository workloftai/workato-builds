import json
import re

PRICE_IN, PRICE_OUT = 0.25, 2.00          # USD per 1M tokens, gpt-5-mini list price (reasoning bills as output)
TYPICAL_IN, TYPICAL_OUT = 600, 400        # tokens per judgement-only AI step (gateway A/B test, 4 Dec 2026: 173 in / 234 out)
RULE_WORDS = r"\b(?:regex|extract (?:the )?(?:id|number|amount|date|email)|parse|compare|threshold|calculate|sum|count|round|format|lookup|look up|match|map|convert|validate|dedupe|filter|sort|if .* then)\b"


def main(input):
    """DETERMINISTIC: parse the blueprint, enforce the house rules on it, estimate cost, render the guidance for Bob."""
    out = {"parse_ok": "false", "blueprint_md": "", "blueprint_json": "", "checks": "", "model": "",
           "prompt_tokens": "", "completion_tokens": "", "reasoning_tokens": "", "gateway_latency_ms": ""}
    try:
        g = json.loads(input.get("gateway_body") or "{}")
        if isinstance(g, str):
            g = json.loads(g)
    except Exception:
        g = {}
    u = g.get("usage") or {}
    out["model"] = str(g.get("model") or "")
    out["prompt_tokens"] = str(u.get("prompt_tokens", ""))
    out["completion_tokens"] = str(u.get("completion_tokens", ""))
    out["reasoning_tokens"] = str((u.get("completion_tokens_details") or {}).get("reasoning_tokens", ""))
    out["gateway_latency_ms"] = str((g.get("extra_fields") or {}).get("latency", ""))
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        content = ""
    m = re.search(r"\{.*\}", content, re.S)
    try:
        bp = json.loads(m.group(0)) if m else None
    except Exception:
        bp = None
    if not isinstance(bp, dict):
        out["checks"] = "Gateway reply did not parse as JSON. Raw: " + content[:500]
        return out
    out["parse_ok"] = "true"
    rules = {r["id"]: r for r in json.loads(input.get("rules_json") or "[]")}
    steps = [s for s in (bp.get("steps") or []) if isinstance(s, dict)]
    checks = []
    for s in steps:
        s["kind"] = str(s.get("kind") or "ACTION").upper()
        if s["kind"] == "AI" and re.search(RULE_WORDS, (str(s.get("name")) + " " + str(s.get("does"))).lower()):
            checks.append(f"Step {s.get('n')} is AI but reads like a rule ({s.get('name')}). Make it a FORMULA unless the input is free text that needs judgement.")
        if s["kind"] == "AI" and not s.get("why"):
            checks.append(f"Step {s.get('n')} is AI with no reason given. Every AI step must say why a formula cannot do it.")
    ai_steps = [s for s in steps if s["kind"] == "AI"]
    if len(ai_steps) > 1:
        checks.append(f"{len(ai_steps)} AI steps. Merge judgement calls into one gateway call per job where the inputs are the same.")
    eh = " ".join(str(bp.get(k) or "") for k in ("error_handling",)) + " " + " ".join(str(s.get("name")) + " " + str(s.get("does")) for s in steps)
    if not re.search(r"\b(?:on error|monitor|retry|retries|error)\b", eh.lower()):
        checks.append("No error handling. Wrap the actions in a Monitor / On error block and say what happens on failure.")
    if len(steps) > 12:
        checks.append(f"{len(steps)} steps. Split reusable parts into recipe functions so each recipe stays readable.")
    signals = json.loads(input.get("signals_json") or "{}")
    if (signals.get("thresholds") or signals.get("ids_or_patterns")) and not any(s["kind"] == "FORMULA" for s in steps):
        checks.append("The job has thresholds or IDs (" + ", ".join(signals.get("thresholds", []) + signals.get("ids_or_patterns", [])) + ") but no FORMULA step. Those must be formulas, not AI.")
    applied = [r for r in (bp.get("rules_applied") or []) if r in rules]
    unknown = [r for r in (bp.get("rules_applied") or []) if r not in rules]
    if unknown:
        checks.append("Ignored rule ids the model invented: " + ", ".join(map(str, unknown)))
    per_job = len(ai_steps) * (TYPICAL_IN * PRICE_IN + TYPICAL_OUT * PRICE_OUT) / 1e6
    vol = re.search(r"([\d,]+)\s*(?:/|per|a|each)\s*(day|week|month)", str(input.get("volume") or "").lower())
    monthly = ""
    if vol:
        n = float(vol.group(1).replace(",", "")) * {"day": 30, "week": 4.3, "month": 1}[vol.group(2)]
        monthly = f" About ${per_job * n:,.2f}/month in model tokens at {int(n):,} jobs/month."
    tr = bp.get("trigger") or {}
    L = [f"# Blueprint: {bp.get('name') or 'Recipe'}", "", str(bp.get("summary") or ""), "",
         f"**Trigger:** {tr.get('type', '')} ({tr.get('connector', '')}). {tr.get('why', '')}",
         f"_Deterministic trigger hint: {input.get('trigger_hint') or ''}_", "", "## Steps"]
    for s in steps:
        L.append(f"{s.get('n')}. **[{s['kind']}] {s.get('name', '')}** ({s.get('connector') or 'built-in'}): {s.get('does', '')} _Why: {s.get('why', '')}_")
    L += ["", f"**Error handling:** {bp.get('error_handling') or 'MISSING'}"]
    if bp.get("config"):
        L.append(f"**Config (properties, not hardcoded):** {', '.join(map(str, bp['config']))}")
    L += ["", f"**Cost:** {len(ai_steps)} AI call(s) per job, about ${per_job:.5f}/job on gpt-5-mini.{monthly}"]
    if bp.get("open_questions"):
        L += ["", "## Ask Alfred first"] + [f"- {q}" for q in bp["open_questions"]]
    if checks:
        L += ["", "## Coach checks (deterministic)"] + [f"- {c}" for c in checks]
    L += ["", "## Guidance applied"] + [f"- [{r}] {rules[r]['rule']}" for r in applied]
    missed = [r for r in rules.values() if r["kind"] == "gotcha" and r["area"] != "tools" and r["id"] not in applied]
    if missed:
        L += ["", "## Gotchas to keep in mind while building"] + [f"- [{r['id']}] {r['rule']}" for r in missed]
    tools = [r for r in rules.values() if r["area"] == "tools"]
    if tools:
        L += ["", "## Build checklist (wk)"] + [f"- [{r['id']}] {r['rule']}" for r in tools]
    out.update(blueprint_md="\n".join(L), blueprint_json=json.dumps(bp), checks="\n".join(checks))
    return out
