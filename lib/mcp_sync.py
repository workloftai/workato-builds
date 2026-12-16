#!/usr/bin/env python3
"""MCP sync (16 Dec 2026, Alf: "build more and fold them into our builds").

One recipe-based MCP server per project ("[CNT] MCP | Content tools" etc.). Every running API recipe in the project
becomes a tool with a clean name (deck_builder_start) and honest hints, so any AI client (Bob, Alf's work Claude,
ChatGPT, Copilot) can find and call our builds through Workato's MCP Gateway, with Bob's own key, limits and a log.

  python3 mcp_sync.py            # dry run: what would change
  python3 mcp_sync.py --apply    # create/update servers, tools, hints, Bob's key, limits
  python3 mcp_sync.py --apply --only CNT

Idempotent: re-run after any build push (fb_push.py does it for the build's project). Tokens are saved to
~/workato/mcp/tokens/<CODE>.token (mode 600) and never printed. Server list: ~/workato/mcp/servers.json.
Why recipe-based, not from the API collection: only these let us set read-only / destructive hints per tool
(API-collection servers sync their tools from the collection and ignore hint changes; seen in the pilot)."""
import json, os, re, sys
sys.path.insert(0, os.path.expanduser("~/workato/build-ledger"))
import wkapi  # noqa: E402

HOME = os.path.expanduser("~/workato/mcp")
PROJECTS = {
    "CMN": ("Common", "Common tools", "Shared building blocks: find the right recipe for a request, find the playbook for a task."),
    "CNT": ("Content", "Content tools", "Content builds: decks, deck GIFs, claim checks, video scripts, carousels, thumbnails, quotes and more."),
    "ACC": ("Account work", "Account tools", "Account work: account briefs, meeting prep, call follow-ups, outreach sequences, prompts for Alf's work Claude."),
    "BLD": ("Build tools", "Build tools", "Build tools: plan a new Workato recipe (Recipe Recipe), review recipes, token optimiser."),
    "OPS": ("Operations", "Ops tools", "Operations: health checks, run coaching, rule checks, regression grading, site and ships checks."),
    "RES": ("Research", "Research tools", "Research: plan a research brief, rank CIO radar items."),
}
# not exposed to agents: internal plumbing, physical switches, outbound email
EXCLUDE = re.compile(r"Build Ledger|Dock|Claude Usage", re.I)   # matched on recipe name AND tool name (recipes get renamed)
OUTWARD = {"linkedin_scheduler_start"}   # publishes to LinkedIn: ask first, reaches the outside world
READ_ONLY = {"result", "find", "get", "list", "summary", "describe", "verify", "rules", "digest", "check"}
CAREFUL = {"publish", "update", "send", "add", "run"}        # changes something outside the call: agents should ask first
ASYNC_NOTE = " Long job: returns a run_id at once; poll the matching *_result tool with it until status is done or failed."


def items(path):
    out, page = [], 1
    while True:
        s, r = wkapi.call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        if s >= 300:
            sys.exit(f"GET {path}: {s} {r}")
        b = r if isinstance(r, list) else r.get("items", r.get("data", []))
        out += b
        if len(b) < 100:
            return out
        page += 1


def tool_name(recipe_name, path):
    # "[CNT] API | Deck Builder | Start" + "start" -> deck_builder_start ; "followup/result" -> call_follow_up_result
    parts = [p.strip() for p in re.sub(r"^\[[A-Z]+\]\s*API\s*\|", "", recipe_name).split("|")]
    build = parts[0]
    verb = path.rstrip("/").split("/")[-1]
    base = re.sub(r"[^a-z0-9]+", "_", build.lower()).strip("_")
    return base if base.endswith("_" + verb) else f"{base}_{verb}"


def hints(path, name=""):
    if name in OUTWARD:
        return {"read_only": False, "destructive": True, "safe_to_retry": False, "open_world": True}
    verb = path.rstrip("/").split("/")[-1].lower()
    ro = verb in READ_ONLY or verb.endswith("result")
    careful = verb in CAREFUL
    return {"read_only": ro, "destructive": careful and verb in {"publish", "update", "send"}, "safe_to_retry": ro,
            "open_world": verb in {"publish", "send"}}


def main():
    apply = "--apply" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    os.makedirs(os.path.join(HOME, "tokens"), exist_ok=True)
    servers = {m["name"]: m for m in items("/api/mcp/mcp_servers")}
    endpoints = [e for e in items("/api/api_endpoints") if e.get("active")]
    by_flow = {}
    for e in endpoints:
        by_flow.setdefault(e["flow_id"], e)
    folders = {f["name"]: f["id"] for f in items("/api/folders")}   # project folders looked up by name, no IDs in code
    out = json.load(open(os.path.join(HOME, "servers.json"))) if os.path.exists(os.path.join(HOME, "servers.json")) else {}
    for code, (project, label, desc) in PROJECTS.items():
        if only and code != only:
            continue
        fid = folders.get(project)
        if not fid:
            print(f"\n[{code}] project folder '{project}' not found, skipped"); continue
        name = f"[{code}] MCP | {label}"
        recipes = [r for r in items(f"/api/recipes?folder_id={fid}") if r.get("trigger_application") == "workato_api_platform"
                   and r.get("running") and r["id"] in by_flow and not EXCLUDE.search(r["name"])
                   and not EXCLUDE.search(tool_name(r["name"], by_flow[r["id"]]["path"]))]
        want = {str(r["id"]): (r, by_flow[r["id"]]) for r in recipes}
        srv = servers.get(name)
        print(f"\n{name}: {len(want)} tools{'' if srv else '  (new server)'}")
        if not want:
            continue
        if not apply:
            for rid, (r, e) in want.items():
                nm = tool_name(r['name'], e['path']); print(f"   {nm:34} {hints(e['path'], nm)}")
            continue
        if not srv:
            s, r = wkapi.call("POST", "/api/mcp/mcp_servers", {"name": name, "folder_id": fid, "description": desc + (
                " Start tools return a run_id; poll the matching result tool." if any(e["path"].endswith("start") for _, e in want.values()) else ""),
                "tools": [{"trigger_application": "workato_api_platform", "id": rid} for rid in want]})
            if s >= 300:
                print("   CREATE FAILED", s, r); continue
            srv = r.get("data", r)
        h = srv["id"]
        have = {str(t.get("flow_id")): t for t in items(f"/api/mcp/mcp_servers/{h}/tools")}
        missing = [rid for rid in want if rid not in have]
        if missing:
            s, r = wkapi.call("POST", f"/api/mcp/mcp_servers/{h}/assign_tools",
                              {"tools": [{"trigger_application": "workato_api_platform", "id": rid} for rid in missing]})
            print("   assigned", len(missing), s)
            have = {str(t.get("flow_id")): t for t in items(f"/api/mcp/mcp_servers/{h}/tools")}
        for rid, (r, e) in want.items():
            t = have.get(rid)
            if not t:
                print("   NOT ASSIGNED", r["name"]); continue
            nm = tool_name(r["name"], e["path"]); hn = hints(e["path"], nm)
            d = (e.get("description") or t.get("description") or "").strip()
            if e["path"].endswith("start") and "run_id" not in d:
                d += ASYNC_NOTE
            body = {}
            if t["name"] != nm:
                body["name"] = nm
            if t.get("hints") != hn:
                body["hints"] = hn
            if d and t.get("description") != d:
                body["description"] = d
            if body:
                s, _ = wkapi.call("PUT", f"/api/mcp/mcp_servers/{h}/tools/{t['id']}", body)
                print(f"   {nm:34} {'ok' if s < 300 else 'FAILED ' + str(s)}  {'read-only' if hn['read_only'] else 'ASK FIRST' if hn['destructive'] else ''}")
        # Bob's key (once) and limits
        tok_file = os.path.join(HOME, "tokens", f"{code}.token")
        if not os.path.exists(tok_file):
            s, r = wkapi.call("POST", f"/api/mcp/mcp_servers/{h}/tokens", {"name": "bob-vps"})
            tok = (r.get("data", r) if isinstance(r, dict) else {}).get("plain_token")
            if tok:
                open(tok_file, "w").write(tok); os.chmod(tok_file, 0o600); print("   key bob-vps saved")
            else:
                print("   KEY FAILED", s)
        wkapi.call("PUT", f"/api/mcp/mcp_servers/{h}/server_policies", {"mcp_server_policy": {
            "rate_limits": {"limit": 60, "interval": "minute"}, "quota_limits": {"limit": 20000, "interval": "30 days"}}})
        s, g = wkapi.call("GET", f"/api/mcp/mcp_servers/{h}")
        url = str(g.get("data", g).get("mcp_url", "")).split("?")[0]
        out[code] = {"id": h, "name": name, "url": url, "tools": len(want), "token_file": tok_file}
        print("   url", url)
    if apply:
        json.dump(out, open(os.path.join(HOME, "servers.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
