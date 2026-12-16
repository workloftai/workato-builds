"""AI fallback for every Model Gateway call (16 Dec 2026, Alf's idea while the gateway returned 401 for every key).

wrap(recipe) rewrites a built recipe dict:
  1. every HTTP step that calls the Model Gateway (ai.workato.com/v1) goes inside its own try; the catch (no retries)
     asks AI by Workato, Workato's built-in AI step, with the same chat request. No provider key of ours in Workato.
  2. every Python step that reads that call's body (input 'gateway_body') also gets 'fallback_text' and a small adapter:
     when the gateway answered, nothing changes; when it failed, the AI by Workato answer is shaped like a gateway reply,
     so the build's own parsing and checks run unchanged. The Build Ledger steps get ai_path and fallback tokens are
     estimated (chars / 4), because AI by Workato reports none.
  3. the recipe config gains the AI by Workato application.
When the gateway works again, jobs use it straight away; no rebuild needed. Proven on Run Coach first (G107, G108).

Builders call it from their writer: w = lambda n, o: json.dump(ai_fallback.wrap(o) if n.endswith(".recipe.json") else o, ...)."""
import copy
import json
import re

GATEWAY = "ai.workato.com/v1"
QUESTION = ("The text is a chat request in JSON (OpenAI format). Act as the assistant: follow the system message exactly and "
            "answer the last user message. Fill in every field the system message asks for, never leave one empty or fold it into "
            "another field. Reply with only the assistant's answer, nothing else.")
APP = {"account_id": None, "keyword": "application", "provider": "open_ai_utility", "skip_validation": False}

ADAPTER = '''

def main(input):
    """AI fallback adapter (16 Dec 2026): if the Model Gateway call failed, use the AI by Workato answer shaped like a gateway reply."""
    import json as _j
    gb, fb = input.get("gateway_body"), input.get("fallback_text")
    path = "gateway"
    if str(gb or "").strip() in ("", "null", "{}") and str(fb or "").strip() not in ("", "null"):
        try:
            v = _j.loads(fb) if isinstance(fb, str) else fb
        except Exception:
            v = fb
        content = _j.dumps(v) if isinstance(v, (dict, list)) else str(v)
        input = dict(input, gateway_body=_j.dumps({"choices": [{"message": {"content": content}}],
                                                   "usage": {"prompt_tokens": 0, "completion_tokens": len(content) // 4}}))
        path = "ai_by_workato"
    out = _main(input)
    if isinstance(out, dict):
        out["ai_path"] = path
        if path != "gateway" and out.get("steps_json"):
            try:
                steps = _j.loads(out["steps_json"])
                for s in steps:
                    if s.get("role") == "AI":
                        s["ai_path"] = path
                        s["name"] = "AI by Workato (fallback, gateway failed): " + str(s.get("name", ""))
                out["steps_json"] = _j.dumps(steps)
            except Exception:
                pass
    return out
'''


def _is_gateway(s):
    return s.get("provider") == "rest" and GATEWAY in json.dumps((s.get("input") or {}).get("request", {}))


def _pill(provider, line, path):
    return "_dp('" + json.dumps({"pill_type": "output", "provider": provider, "line": line, "path": path}) + "')"


def _fallback_step(gw):
    alias = gw["as"] + "_fb"
    return {"number": 0, "keyword": "action", "provider": "open_ai_utility", "name": "analyse_document", "as": alias,
            "uuid": (gw.get("uuid") or gw["as"]) + "-fb", "skip": False,
            "comment": f"FALLBACK (AI by Workato): only runs if '{gw['as']}' (Model Gateway) failed. Same chat request.",
            "input": {"question": QUESTION, "text": gw["input"]["request"]["body"]},
            "extended_input_schema": [], "extended_output_schema": [], "visible_config_fields": ["question", "text"]}


def _guard(gw):
    catch = {"number": 0, "keyword": "catch", "as": gw["as"] + "_failed", "uuid": (gw.get("uuid") or gw["as"]) + "-failed",
             "skip": False, "input": {"max_retry_count": 0, "retry_interval": 2}, "extended_input_schema": [],
             "extended_output_schema": [], "block": [_fallback_step(gw)]}
    return {"number": 0, "keyword": "try", "uuid": (gw.get("uuid") or gw["as"]) + "-try", "skip": False, "input": {},
            "comment": "Model Gateway first, AI by Workato if it fails (ai_fallback.py)",
            "extended_input_schema": [], "extended_output_schema": [], "block": [gw, catch]}


def _walk(block, aliases):
    out = []
    for s in block:
        if s.get("block"):
            s["block"] = _walk(s["block"], aliases)
        if _is_gateway(s) and s.get("keyword") == "action":
            aliases.append(s["as"])
            out.append(_guard(s))
        else:
            out.append(s)
    return out


def _patch_python(s, aliases):
    if s.get("provider") != "py_eval":
        return
    data = ((s.get("input") or {}).get("code_input") or {}).get("data") or {}
    gb = str(data.get("gateway_body") or "")
    src = next((a for a in aliases if f'\\"line\\": \\"{a}\\"' in json.dumps(gb) or f'"line": "{a}"' in gb), None)
    if not src or "fallback_text" in data:
        return
    data["fallback_text"] = "=" + _pill("open_ai_utility", src + "_fb", ["response"]) + ".to_json"
    for f in s.get("extended_input_schema") or []:
        for p in f.get("properties") or []:
            if p.get("name") == "data":
                p["properties"].append({"control_type": "text", "label": "Fallback text", "name": "fallback_text", "optional": True,
                                        "parent": ["code_input", "data"], "type": "string"})
    code = s["input"].get("code") or ""
    if "def _main(input)" not in code:
        s["input"]["code"] = re.sub(r"^def main\(input\):", "def _main(input):", code, count=1, flags=re.M) + ADAPTER
    for f in s.get("extended_output_schema") or []:
        if f.get("name") == "output" and not any(p.get("name") == "ai_path" for p in f.get("properties") or []):
            f["properties"].append({"control_type": "text", "label": "Ai path", "name": "ai_path", "optional": True, "type": "string"})


def _each(step, fn):
    fn(step)
    for b in step.get("block") or []:
        _each(b, fn)


def wrap(recipe):
    r = copy.deepcopy(recipe)
    aliases = []
    r["code"]["block"] = _walk(r["code"].get("block") or [], aliases)
    if not aliases:
        return recipe
    _each(r["code"], lambda s: _patch_python(s, aliases))
    if not any(c.get("provider") == "open_ai_utility" for c in r.get("config") or []):
        r["config"].append(dict(APP))
    n = iter(range(1, 10000))
    def renum(b):
        for s in b:
            s["number"] = next(n)
            renum(s.get("block") or [])
    renum(r["code"]["block"])
    return r
