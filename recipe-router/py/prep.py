import json

# Recipe router, Route step 2, DETERMINISTIC: the recipe catalogue from the library table and the ONE request for the model (H02).
# Kept small so the answer comes back in a few seconds: name, what it's for, and nothing else. The run instructions are attached
# afterwards from the table (step 4), never taken from the model.
SYSTEM = ("You route requests from Alfred to his assistant Bob. Bob builds things with a library of Workato recipes. Decide BEFORE Bob acts: "
          "USE = an existing recipe in the catalogue does this job as it is; CHANGE = an existing recipe is the right home but needs changing "
          "to do this; NEW = it is a job Bob will build or produce (a tool, asset, automation, deliverable) and no recipe fits, so the Recipe "
          "Recipe must plan a new one first; NONE = not a recipe job (a question, chat, an opinion, a decision, a status check, a quick fix "
          "to something already running). recipe_name must be a name copied exactly from the catalogue for USE and CHANGE, empty otherwise. "
          "reason is one short line. Return ONLY JSON: {\"verdict\": \"USE|CHANGE|NEW|NONE\", \"recipe_name\": \"...\", \"reason\": \"...\"}")


def _rows(rows_json, cols_json):
    try:
        rows = json.loads(rows_json or "[]") or []
        cols = json.loads(cols_json or "{}") or {}
    except Exception:
        return []
    back = {v: k for k, v in cols.items()}
    return [{back.get(k, k): v for k, v in (r or {}).items()} for r in rows if isinstance(r, dict)]


def main(input):
    out = {"ok": "no", "error": "", "request_json": "", "n_recipes": "0", "text": ""}
    text = " ".join(str(input.get("text") or "").split())[:1500]
    if text.startswith("[test-raise]") and str(input.get("source") or "") == "test":   # test only: a real error, to prove the catch
        raise RuntimeError("forced failure (test)")
    if not text:
        out["error"] = "text is empty"
        return out
    lib = [r for r in _rows(input.get("rows_json"), input.get("cols_json")) if r.get("name")]
    if not lib:
        out["error"] = "the recipe library is empty"
        return out
    cat = "\n".join(f"- {r['name']}: {str(r.get('for') or '')[:160]}" for r in lib)
    req = {"model": "alf-builds", "max_tokens": 800, "reasoning_effort": "low",   # ~60 tokens out; G34 headroom for hidden reasoning
           "messages": [{"role": "system", "content": SYSTEM + "\n\nCATALOGUE:\n" + cat},
                        {"role": "user", "content": text}]}
    out.update(ok="yes", request_json=json.dumps(req), n_recipes=str(len(lib)), text=text[:300])
    return out
