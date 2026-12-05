import json
import re


def main(input):
    """DETERMINISTIC: parse the gateway reply, extract order_id + refund_amount by regex, apply the priority/escalate rules."""
    out = {"parse_ok": "false", "category": "", "sentiment": "", "reply": "", "order_id": "", "refund_amount": "",
           "priority": "", "escalate": "", "model": "", "prompt_tokens": "", "completion_tokens": "",
           "reasoning_tokens": "", "gateway_latency_ms": ""}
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
    content = ""
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        pass
    m = re.search(r"\{.*\}", content, re.S)
    try:
        ai = json.loads(m.group(0)) if m else {}
        out["parse_ok"] = "true" if m else "false"
    except Exception:
        ai = {}
    cat = str(ai.get("category") or "").strip().lower()
    sen = str(ai.get("sentiment") or "").strip().lower()
    out.update(category=cat, sentiment=sen, reply=str(ai.get("reply") or ""))
    subject, body, tier = input.get("subject") or "", input.get("body") or "", (input.get("tier") or "").lower()
    o = re.search(r"ORD-\d{6}", subject) or re.search(r"ORD-\d{6}", body)
    out["order_id"] = o.group(0) if o else ""
    a = re.search(r"£([\d,]+(?:\.\d+)?)", body)
    amt = float(a.group(1).replace(",", "")) if a else None
    out["refund_amount"] = "" if amt is None else str(amt)
    if tier == "enterprise" and (sen == "angry" or cat == "technical"):
        pr = "urgent"
    elif sen == "angry" or tier == "enterprise":
        pr = "high"
    elif cat in ("billing", "shipping", "returns") or tier == "business":
        pr = "normal"
    else:
        pr = "low"
    out["priority"] = pr
    out["escalate"] = "true" if ((amt is not None and amt >= 500) or (tier == "enterprise" and sen == "angry")) else "false"
    return out
