import json
import re


def rows_of(raw, cols):
    cmap = json.loads(cols or "{}")
    rev = {v: k for k, v in cmap.items() if k != "__record_id"}
    return [{rev.get(k, k): v for k, v in (r or {}).items()} for r in (json.loads(raw or "[]") or [])]


def main(input):
    """DETERMINISTIC: validate the box items, drop anything judged in the last 12 weeks, cap, and build the ONE gateway request
    with a compact list of our live assets (the model may only name these). No model here."""
    out = {"ok": "false", "error": "", "has_new": "false", "body_json": "", "new_json": "[]", "assets_json": "[]",
           "n_in": "0", "n_new": "0", "n_dupes": "0"}
    s = {r["key"]: r.get("value") for r in rows_of(input.get("settings_json"), input.get("settings_cols"))
         if r.get("key") and r.get("build") == "practice-radar"}   # shared build_settings table (H07): key/value rows, this build only
    prompt, model = s.get("system_prompt") or "", s.get("model_route") or "alf-builds"
    cap, max_tokens = int(s.get("max_items") or 30), int(s.get("max_tokens") or 6000)
    if not prompt:
        out["error"] = "build_settings has no system_prompt row for practice-radar"
        return out
    try:
        items = json.loads(input.get("items_json") or "[]")
        assert isinstance(items, list)
    except Exception:
        out["error"] = "items_json is not a JSON list"
        return out
    seen = {r.get("item_id") for r in rows_of(input.get("seen_json"), input.get("seen_cols"))}
    new, dupes = [], 0
    for i in items:
        if not isinstance(i, dict) or not i.get("id") or not i.get("title"):
            continue
        if i["id"] in seen:
            dupes += 1
            continue
        new.append({k: str(i.get(k) or "")[:600] for k in ("id", "source", "title", "date", "url", "summary")})
    new = new[:cap]
    assets = []
    for a in rows_of(input.get("register_json"), input.get("register_cols")):
        if a.get("status") in ("gone", "disabled", "stopped"):
            continue
        try:
            d = json.loads(a.get("details_json") or "{}")
        except Exception:
            d = {}
        facts = {k: d[k] for k in ("sdk_version", "transport", "endpoint", "ours", "calls_claude", "trigger", "apps", "claude_code_version", "mcp_clients") if d.get(k) not in (None, "", [], False)}
        assets.append({"id": a.get("asset_id"), "type": a.get("type"), "name": a.get("name"), **facts})
    out.update(ok="true", n_in=str(len(items)), n_new=str(len(new)), n_dupes=str(dupes), new_json=json.dumps(new),
               assets_json=json.dumps([a["id"] for a in assets]))
    if not new:
        return out
    user = json.dumps({"items": new, "assets": assets}, separators=(",", ":"))
    body = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": user}]}
    out.update(has_new="true", body_json=json.dumps(body))
    return out
