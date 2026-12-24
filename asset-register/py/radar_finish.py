import json
import re


def parse(body):
    v = json.loads(body or "{}")
    while isinstance(v, str):
        v = json.loads(v)
    content = ""
    try:
        content = v["choices"][0]["message"]["content"]
    except Exception:
        content = v.get("content") or v.get("output") or "" if isinstance(v, dict) else ""
    if isinstance(content, list):
        content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    m = re.search(r"\{.*\}", content or "", re.S)
    return json.loads(m.group(0)) if m else {}, v


def main(input):
    """DETERMINISTIC: keep only judgements for items we sent and assets that exist in the register (the model may not invent
    either), clamp relevance to 0-3, top 5 by relevance then date, digest, and one seen-row per judged item."""
    sent = {i["id"]: i for i in json.loads(input.get("new_json") or "[]")}
    assets = set(json.loads(input.get("assets_json") or "[]"))
    try:
        got, raw = parse(input.get("gateway_body"))
    except Exception as e:
        return {"ok": "false", "error": f"gateway reply unreadable: {type(e).__name__}", "to_seen": []}
    judged, dropped_assets = {}, 0
    for j in got.get("items") or []:
        iid = str(j.get("id") or "")
        if iid not in sent or iid in judged:
            continue
        named = [a for a in (j.get("assets") or []) if isinstance(a, str)]
        ok_assets = [a for a in named if a in assets]
        dropped_assets += len(named) - len(ok_assets)
        try:
            rel = max(0, min(3, int(j.get("relevance") or 0)))
        except Exception:
            rel = 0
        if not ok_assets:
            rel = min(rel, 1)   # nothing of ours to change: cannot be top relevance
        judged[iid] = {"relevance": rel, "assets": ok_assets, "change": str(j.get("change") or "")[:300], "why": str(j.get("why") or "")[:300]}
    if not judged:
        return {"ok": "false", "error": "the model judged none of the items we sent", "to_seen": []}
    for iid in sent:
        judged.setdefault(iid, {"relevance": 0, "assets": [], "change": "", "why": "not judged"})
    top = sorted([dict(sent[i], **j) for i, j in judged.items() if j["relevance"] >= 2], key=lambda x: x.get("date") or "", reverse=True)
    top = sorted(top, key=lambda x: -x["relevance"])[:5]   # most relevant first, newest first within a level
    lines = [f"Practice radar: {len(sent)} new items judged, {sum(1 for j in judged.values() if j['relevance'] >= 2)} matter to us."]
    for n, t in enumerate(top, 1):
        lines.append(f"{n}. [{t['relevance']}/3] {t['title']} ({t['date']}): change {', '.join(t['assets'])}: {t['change']} {t['url']}")
    if not top:
        lines.append("Nothing this week needs one of our assets to change.")
    if dropped_assets:
        lines.append(f"({dropped_assets} asset names the model made up were dropped.)")
    run_id = input.get("run_id") or ""
    to_seen = [{"item_id": i, "source": sent[i]["source"], "title": sent[i]["title"][:300], "url": sent[i]["url"], "item_date": sent[i]["date"],
                "relevance": str(j["relevance"]), "assets": ", ".join(j["assets"]), "change": j["change"], "run_id": run_id,
                "first_seen": input.get("now") or ""} for i, j in judged.items()]
    usage = raw.get("usage") if isinstance(raw, dict) else {}
    steps = [{"kind": "WORKFLOW", "name": "prepare"}, {"kind": "AI", "name": "judge", "prompt_tokens": (usage or {}).get("prompt_tokens"),
              "completion_tokens": (usage or {}).get("completion_tokens")}, {"kind": "WORKFLOW", "name": "finish"}]
    return {"ok": "true", "error": "", "write": "true" if input.get("mode") != "dry" else "false", "top5_json": json.dumps(top),
            "digest": "\n".join(lines), "steps_json": json.dumps(steps), "to_seen": to_seen}
