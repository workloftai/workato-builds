import json

# Judge calibration, Run step 6, DETERMINISTIC: keep the labels, then build the ONE request for the Judge call (H02).
# The judge sees Bob's offer and similar PAST cases only. The new pair's reply is never put in this request (checked below).
SYSTEM = ("You predict how Alfred, a one-person AI consultancy owner, will answer his assistant Bob. Each item is the end of a Bob "
          "Telegram message that ends with an offer, plus past cases: similar earlier offers with what Alfred actually replied. Predict "
          "whether Alfred accepts the offer AS MADE (ACCEPT) or not (NOT: he says no, or redirects to something materially different). "
          "Return ONLY JSON: {\"preds\": [{\"i\": <item number>, \"pred\": \"ACCEPT|NOT\", \"p_accept\": <0 to 1>, \"why\": \"<15 words>\"}]} "
          "with one entry per item.")
LABELS = ("ACCEPT", "CHANGE", "REJECT", "OTHER")


def _list(v, key):
    for _ in range(3):
        if isinstance(v, str):
            try:
                v = json.loads(v or "[]")
            except Exception:
                return []
    if isinstance(v, dict):
        v = v.get(key) or []
    return v if isinstance(v, list) else []


def main(input):
    out = {"ok": "no", "has_judge": "no", "n_judge": "0", "error": "", "labelled_json": "[]", "judge_request_json": ""}
    pairs = _list(input.get("pairs_json"), "pairs")
    labels = {}
    for l in _list(input.get("labels_json"), "labels"):
        try:
            labels[int(l.get("i"))] = l
        except Exception:
            pass
    if pairs and not labels:
        out["error"] = "the Label call returned no labels"
        return out
    for i, p in enumerate(pairs):
        l = labels.get(i) or {}
        lab = str(l.get("label") or "").upper().strip()
        p["label"] = lab if lab in LABELS else "OTHER"   # unreadable = OTHER, dropped from the metrics, never guessed
        p["label_why"] = str(l.get("why") or "")[:200]
    out["labelled_json"] = json.dumps(pairs)
    todo = [(i, p) for i, p in enumerate(pairs) if p["label"] != "OTHER"]
    out.update(ok="yes", has_judge="yes" if todo else "no", n_judge=str(len(todo)))
    if not todo:
        return out
    items = []
    for i, p in todo:
        ex = [{"bob": e.get("offer", "")[-250:], "alfred_replied": e.get("reply", "")[:120],
               "outcome": "ACCEPT" if e.get("label") == "ACCEPT" else "NOT"} for e in (p.get("examples") or [])[:6]]
        items.append({"i": i, "bob": p["offer"][-500:], "past_cases": ex})
    user = json.dumps(items)
    for (i, p), it in zip(todo, items):   # blindness check: the pair being judged must not appear in its own request
        r = str(p.get("reply") or "").strip()
        own = any(e["bob"] and e["bob"] == p["offer"][-250:] for e in it["past_cases"])
        if (len(r) >= 12 and r[:120] in it["bob"]) or own:
            out.update(ok="no", error=f"blindness check failed: item {i} or its reply is in its own judge request")
            return out
    req = {"model": "judge-sonnet", "max_tokens": 8000, "reasoning_effort": "low",   # 28 Dec: Sonnet 5.6 (Alf OK; rerun kappa 0.09 -> ~0.47); thinking stays on, so headroom
           "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    out["judge_request_json"] = json.dumps(req)
    return out
