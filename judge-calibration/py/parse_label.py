import json
import re

# Judge calibration, Label step 2, DETERMINISTIC: read the Label call's JSON (labels), count tokens for the Build Ledger.


def _dec(v):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "{}")
            except Exception:
                return {}
    return v if isinstance(v, dict) else {}


def _json(content):
    if isinstance(content, (dict, list)):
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


def main(input):
    body = _dec(input.get("gateway_body"))
    usage = body.get("usage") or {}
    try:
        content = body["choices"][0]["message"]["content"]
    except Exception:
        content = ""
    got = _json(content)
    items = got.get("labels") if isinstance(got, dict) else got
    items = items if isinstance(items, list) else []
    return {"ok": "yes" if items else "no", "result_json": json.dumps(items),
            "error": "" if items else ("empty or unreadable answer: " + str(content)[:200]),
            "prompt_tokens": str(usage.get("prompt_tokens") or 0), "completion_tokens": str(usage.get("completion_tokens") or 0)}
