import json
import re

SECRET = re.compile(r"(?i)(bearer\s+[a-z0-9._-]{20,}|\bsk-[a-z0-9_-]{16,}|(api[_-]?key|token|secret|password)\"?\s*[:=]\s*\"[a-z0-9._-]{16,}\")")
# Workato-native providers: actions on these are not "external apps" for RCP-01
NATIVE = {"workato_api_platform", "workato_db_table", "workato_recipe_function", "workato_variable", "py_eval", "clock",
          "workato_webhooks", "logger", "workato_list", "workato_pub_sub", "workato_files", "lookup_table", "workato_custom_code",
          "ruby_eval", "javascript", "email", "workato_genie", "workato_app"}


def code_facts(code):
    """Walk the recipe code: step count, external actions outside a try, empty catches, retry settings, AI inside loops, secrets."""
    facts = {"steps": 0, "unprotected": [], "empty_catch": 0, "bad_retry": [], "ai_in_loop": 0, "secret_hits": 0, "first_if_stop": False}
    raw = json.dumps(code)
    facts["secret_hits"] = len(SECRET.findall(raw))

    def walk(blocks, in_try, in_loop):
        for b in blocks or []:
            facts["steps"] += 1
            kw, prov = b.get("keyword"), b.get("provider")
            if kw == "catch":
                if not b.get("block"):
                    facts["empty_catch"] += 1
                inp = b.get("input") or {}
                try:
                    r, i = int(inp.get("max_retry_count") or 0), int(inp.get("retry_interval") or 0)
                    if r > 3 or (r and not 1 <= i <= 10):
                        facts["bad_retry"].append(f"{r} retries every {i}s")
                except Exception:
                    pass
            if kw == "action" and prov and prov not in NATIVE and not in_try:
                facts["unprotected"].append(prov)
            if kw == "action" and in_loop and prov in ("open_ai_utility", "workato_ai", "ai_by_workato") :
                facts["ai_in_loop"] += 1
            walk(b.get("block"), in_try or kw == "try", in_loop or kw in ("foreach", "repeat", "while"))

    walk(code.get("block"), False, False)
    first = (code.get("block") or [{}])[0] if code.get("block") else {}
    facts["first_if_stop"] = first.get("keyword") == "if" and [c.get("keyword") for c in first.get("block") or []] == ["stop"]
    return facts




def main(input):
    """DETERMINISTIC: one page of recipes WITH code -> small facts per recipe (no code leaves this step)."""
    v = json.loads(input.get("page") or "{}")
    while isinstance(v, str):
        v = json.loads(v) if v.strip() else {}
    items = v.get("items") if isinstance(v, dict) else v
    out = {}
    for r in items or []:
        code = r.get("code")
        if isinstance(code, str):
            try:
                code = json.loads(code)
            except Exception:
                code = None
        if isinstance(code, dict):
            f = code_facts(code)
            f["unprotected"] = sorted(set(f["unprotected"]))
            out["rcp:" + str(r.get("id"))] = f
    return {"facts_json": json.dumps(out, separators=(",", ":")), "n": str(len(out)), "full": "true" if len(items or []) >= 50 else "false"}
