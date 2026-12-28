import json

# Judge calibration, Run step 4, DETERMINISTIC: the new pairs from the VPS, and the ONE request for the Label call (H02).
# The labeller is the only step that sees Alfred's reply. Offers are cut from the front (the offer sits at the end of Bob's message).
SYSTEM = ("You label how a person answered an offer from their assistant. For each item you get the end of the assistant message "
          "(it ends with an offer or question) and the person's reply. label is one of: ACCEPT (yes to the offer as made; small tweaks "
          "still count), CHANGE (engaged but wanted something materially different), REJECT (no, skip, not now, dismissed), OTHER (the "
          "reply is about something else, a new topic, a voice message, or cannot be read as an answer). Return ONLY JSON: "
          "{\"labels\": [{\"i\": <item number>, \"label\": \"ACCEPT|CHANGE|REJECT|OTHER\", \"why\": \"<10 words>\"}]} with one entry per item.")


def _dec(v):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "{}")
            except Exception:
                return {}
    return v if isinstance(v, dict) else {}


def main(input):
    out = {"ok": "no", "has_new": "no", "n_new": "0", "n_found": "0", "error": "", "pairs_json": "[]", "label_request_json": ""}
    if str(input.get("test") or "").strip().lower() == "fail":   # forced-fail test: proves the catch block runs (alert route, no page)
        out["error"] = "forced failure (test=fail)"
        return out
    vps = _dec(input.get("vps_json"))
    ctx = _dec(vps.get("result_json")) if "result_json" in vps else vps
    if ctx.get("status") != "ok":
        out["error"] = "no pairs from the VPS: " + str(ctx.get("error") or vps.get("error") or "empty answer")[:200]
        return out
    pairs = [p for p in ctx.get("pairs") or [] if isinstance(p, dict) and p.get("offer") and p.get("pair_key")]
    out.update(ok="yes", has_new="yes" if pairs else "no", n_new=str(len(pairs)), n_found=str(ctx.get("n_found") or len(pairs)), pairs_json=json.dumps(pairs))
    if not pairs:
        return out
    items = [{"i": i, "assistant": p["offer"][-600:], "reply": str(p.get("reply") or "")[:300]} for i, p in enumerate(pairs)]
    req = {"model": "alf-builds", "max_tokens": 3000, "reasoning_effort": "low",   # G31 low effort, G34 headroom for hidden reasoning
           "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(items)}]}
    out["label_request_json"] = json.dumps(req)
    return out
