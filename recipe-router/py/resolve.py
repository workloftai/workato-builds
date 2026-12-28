import json
import re

# Recipe router, Route step 4, DETERMINISTIC (H01): never trust a generated identifier. The verdict must be one of four; for USE and
# CHANGE the recipe must exist in the library (exact name or slug, case-insensitive), else it is downgraded to NEW with the reason.
# Run instructions come from the library row, never from the model.
VERDICTS = ("USE", "CHANGE", "NEW", "NONE")


def _dec(v):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "{}")
            except Exception:
                return {}
    return v if isinstance(v, dict) else {}


def _json(content):
    if isinstance(content, dict):
        return content
    s = re.sub(r"^```(json)?|```$", "", str(content or "").strip()).strip()
    try:
        return json.loads(s)
    except Exception:
        m = re.search(r"\{.*\}", s, re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except Exception:
            return {}


def _rows(rows_json, cols_json):
    try:
        rows = json.loads(rows_json or "[]") or []
        cols = json.loads(cols_json or "{}") or {}
    except Exception:
        return []
    back = {v: k for k, v in cols.items()}
    return [{back.get(k, k): v for k, v in (r or {}).items()} for r in rows if isinstance(r, dict)]


def _clean(s, n):
    return re.sub(r"\s+", " ", re.sub(r"[*_`#]", "", str(s or "")).replace("—", ", ")).strip()[:n]


def main(input):
    out = {"ok": "no", "error": "", "verdict": "NONE", "recipe": "", "slug": "", "project": "", "run": "", "reason": "",
           "model_verdict": "", "model_recipe": "", "downgraded": "no", "prompt_tokens": "0", "completion_tokens": "0", "steps_json": "[]"}
    body = _dec(input.get("gateway_body"))
    usage = body.get("usage") or {}
    out.update(prompt_tokens=str(usage.get("prompt_tokens") or 0), completion_tokens=str(usage.get("completion_tokens") or 0))
    try:
        got = _json(body["choices"][0]["message"]["content"])
    except Exception:
        got = {}
    forced = re.match(r"^\[test-model-says: (USE|CHANGE|NEW|NONE) ?(.*?)\]", str(input.get("text") or ""))
    if forced and str(input.get("source") or "") == "test":   # test only: stand in for the model, to prove the checks below live
        got = {"verdict": forced.group(1), "recipe_name": forced.group(2), "reason": "test: forced model answer"}
    v = str(got.get("verdict") or "").upper().strip()
    if v not in VERDICTS:
        out["error"] = "unreadable model answer"
        return out
    name = _clean(got.get("recipe_name"), 120)
    reason = _clean(got.get("reason"), 200) or "no reason given"
    out.update(model_verdict=v, model_recipe=name)
    lib = _rows(input.get("rows_json"), input.get("cols_json"))
    key = name.lower()
    row = next((r for r in lib if key and (str(r.get("name") or "").lower() == key or str(r.get("slug") or "").lower() == key)), None)
    if v in ("USE", "CHANGE") and not row:
        out.update(downgraded="yes", reason=f"{v} named '{name or '(none)'}', which is not in the library, so this is a new recipe job: {reason}"[:300])
        v = "NEW"
    else:
        out["reason"] = reason
    if v in ("USE", "CHANGE"):
        out.update(recipe=row["name"], slug=row.get("slug") or "", project=row.get("project") or "", run=str(row.get("run") or "")[:1200])
    elif v == "NEW":
        out["run"] = "Run the Recipe Recipe first (/recipe, ~/workato/recipe-recipe/plan.py), show Alfred the blueprint, then build."
    out.update(ok="yes", verdict=v)
    out["steps_json"] = json.dumps([{"n": 1, "name": "Read the recipe library", "role": "ACTION"},
                                    {"n": 2, "name": "Route the request (Model Gateway)", "role": "AI",
                                     "ai_prompt_tokens": int(out["prompt_tokens"]), "ai_completion_tokens": int(out["completion_tokens"])},
                                    {"n": 3, "name": "Validate the verdict and the recipe (Python)", "role": "WORKFLOW"},
                                    {"n": 4, "name": "Log the decision", "role": "ACTION"}])
    return out
