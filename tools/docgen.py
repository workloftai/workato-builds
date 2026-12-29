#!/usr/bin/env python3
"""Recipe-level documentation for a Workato build, generated from the real recipe JSON (so it cannot drift).

For every recipe: what starts it (API endpoint or recipe function, with its fields), each step in order and nesting
(connector, action, a FORMULA / AI / ACTION / CONTROL tag, and what it does, from the step comment), the connections
it uses, and which recipes it calls. Plus the data tables and a "how the recipes connect" map.
IDs, workspace URLs and connection folders are never emitted.

Usage: docgen.py <manifest.json>
manifest: {"builds": [{"slug", "title", "summary", "date", "dir": "<wk project folder>", "recipes": ["x.recipe.json", ...],
           "tables": ["t.workato_db_table.json"], "html_out": "<page path>", "md_out": "<RECIPES.md path>",
           "code_url": "<github folder url>",
           "showcase": optional {"title", "intro", "items": [{"src": "<mp4 url>", "poster": "<jpg url>", "title", "caption"}]}}]}"""
import glob
import html
import json
import os
import re
import sys

ACTIONS = {
    ("rest", "make_request_v2"): "HTTP request",
    ("py_eval", "invoke_custom_py_code"): "Python code",
    ("workato_db_table", "get_records"): "Data table: read rows",
    ("workato_db_table", "add_record"): "Data table: add row",
    ("workato_db_table", "update_record"): "Data table: update row",
    ("workato_recipe_function", "call_recipe"): "Call recipe function (waits)",
    ("workato_recipe_function", "call_recipe_async"): "Call recipe function (async)",
    ("workato_recipe_function", "return_result"): "Return result",
    ("workato_api_platform", "return_response"): "Return HTTP response",
    ("open_ai_utility", "analyse_document"): "AI by Workato",
}
CONNECTORS = {"rest": "HTTP", "py_eval": "Python", "workato_db_table": "Data tables", "workato_recipe_function": "Recipe functions",
              "workato_api_platform": "API Platform", "open_ai_utility": "AI by Workato", "workato_variable": "Variables",
              "google_sheets": "Google Sheets", "gmail": "Gmail", "clock": "Scheduler", "salesforce": "Salesforce", "slack_bot": "Workbot for Slack"}
CONTROL = {"if": "If", "elsif": "Else if", "else": "Else", "try": "Monitor (try)", "catch": "On error", "stop": "Stop job", "repeat": "Repeat",
           "while_condition": "Repeat while", "foreach": "For each"}


def clean_comment(c):
    c = re.sub(r"^\s*\d+\s+", "", str(c or "").strip())
    return re.sub(r"^(JUDGEMENT ONLY|DETERMINISTIC(?: gate)?|ACTION|RENDER|FINAL|STATE|GUIDANCE|IO|MONITOR)\s*:\s*", "", c).strip()


def tag(step):
    kw, prov, c = step.get("keyword"), step.get("provider"), str(step.get("comment") or "")
    if kw in CONTROL:
        return "CONTROL"
    if prov == "open_ai_utility" or "JUDGEMENT" in c or (prov == "rest" and "ai.workato.com" in json.dumps(step.get("input", {}))):
        return "AI"
    if prov == "py_eval" or "DETERMINISTIC" in c:
        return "FORMULA"
    return "ACTION"


def describe(step, names):
    kw, prov, name = step.get("keyword"), step.get("provider"), step.get("name")
    if kw in CONTROL and kw != "trigger":
        what = CONTROL[kw]
        if kw == "stop":
            what += " (with error)" if str(step.get("input", {}).get("stop_with_error")) == "true" else ""
        return what, ""
    what = ACTIONS.get((prov, name), f"{CONNECTORS.get(prov, prov)}: {name}")
    inp = step.get("input", {})
    detail = ""
    if prov == "rest":
        url = str(inp.get("request", {}).get("url", ""))
        detail = "Model Gateway /v1/chat/completions" if "ai.workato.com" in url else f"{inp.get('request', {}).get('method', '')} {url}"
    elif prov == "workato_db_table":
        detail = str((inp.get("table_id") or {}).get("name", "")) if isinstance(inp.get("table_id"), dict) else ""
    elif prov == "workato_recipe_function" and name in ("call_recipe", "call_recipe_async"):
        detail = names.get((inp.get("flow_id") or {}).get("zip_name"), (inp.get("flow_id") or {}).get("name", ""))
    elif prov == "workato_api_platform":
        detail = str(inp.get("http_status_code", ""))
    return what, detail


def steps(block, names, depth=0, out=None):
    out = [] if out is None else out
    for s in block or []:
        what, detail = describe(s, names)
        out.append({"n": s.get("number"), "depth": depth, "tag": tag(s), "what": what, "detail": detail,
                    "does": clean_comment(s.get("comment"))})
        steps(s.get("block"), names, depth + 1, out)
    return out


def fields(schema_json):
    try:
        return [f["name"] for f in json.loads(schema_json or "[]")]
    except Exception:
        return []


def load_build(b):
    d = b["dir"]
    names, recipes, endpoints, groups = {}, [], {}, {}
    for f in glob.glob(os.path.join(d, "*.api_group.json")):
        groups[os.path.basename(f)] = json.load(open(f)).get("handle", "")
    for f in glob.glob(os.path.join(d, "*.api_endpoint.json")):
        e = json.load(open(f))
        endpoints[e["recipe_id"]["zip_name"]] = f"{e['method']} /{groups.get(e['api_group_id']['zip_name'], '')}/{e['path']}"
    missing = [f for f in b["recipes"] if not os.path.exists(os.path.join(d, f))]
    for f in missing:   # e.g. wk pull renamed the file: warn and skip, don't crash the whole run
        print(f"WARNING {b['slug']}: recipe file not found, skipped: {f}", file=sys.stderr)
    b = dict(b, recipes=[f for f in b["recipes"] if f not in missing])
    for f in b["recipes"]:
        names[f] = json.load(open(os.path.join(d, f)))["name"]
    edges = []
    for f in b["recipes"]:
        r = json.load(open(os.path.join(d, f)))
        trig = r["code"]
        tprov = trig.get("provider")
        if tprov == "workato_api_platform":
            req = trig.get("input", {}).get("request", {})
            start = {"kind": "API endpoint", "detail": endpoints.get(f, ""), "in": fields(req.get("schema")),
                     "out": [x for resp in trig.get("input", {}).get("response", {}).get("responses", []) for x in fields(resp.get("body_schema"))]}
            if endpoints.get(f):
                edges.append((endpoints[f], r["name"], "request"))
        elif tprov == "workato_recipe_function":
            start = {"kind": "Recipe function", "detail": "called by other recipes",
                     "in": fields(trig.get("input", {}).get("parameters_schema_json")), "out": fields(trig.get("input", {}).get("result_schema_json"))}
        elif tprov == "clock":
            ti = trig.get("input", {})
            start = {"kind": "Schedule", "detail": f"cron {ti.get('cron_expression', ti.get('time_unit', ''))} {ti.get('timezone', '')}".strip(), "in": [], "out": []}
        else:
            start = {"kind": CONNECTORS.get(tprov, tprov), "detail": trig.get("name", ""), "in": [], "out": []}
        st = steps(trig.get("block"), names)
        for s in st:
            if s["what"].startswith("Call recipe function"):
                edges.append((r["name"], s["detail"], "async" if "async" in s["what"] else "waits"))
        conns = sorted({(CONNECTORS.get(c["provider"], c["provider"]) + (f" ({c['account_id']['name']})" if isinstance(c.get("account_id"), dict) else ""))
                        for c in r.get("config", [])})
        desc = re.sub(r"\s*(Source|See):?\s*~/\S+", "", html.unescape(r.get("description", ""))).replace("->", "→").strip()   # no local paths in public docs
        recipes.append({"file": f, "name": r["name"], "description": desc, "start": start, "steps": st,
                        "connections": conns, "concurrency": r.get("concurrency")})
    tables = []
    for t in b.get("tables", []):
        if not os.path.exists(os.path.join(d, t)):   # settings tables moved to Common/build_settings (28 Dec)
            print(f"docgen: skipping missing table {t}", file=sys.stderr)
            continue
        tj = json.load(open(os.path.join(d, t)))
        tables.append({"name": tj["name"], "columns": [c["title"] for c in tj["schema"] if not c.get("hidden")]})
    tally = {k: sum(1 for r in recipes for s in r["steps"] if s["tag"] == k) for k in ("AI", "FORMULA", "ACTION", "CONTROL")}
    return {"recipes": recipes, "tables": tables, "edges": edges, "tally": tally}


def md(b, x):
    L = [f"# {b['title']}: the recipes", "", b["summary"], "",
         f"{len(x['recipes'])} recipes, {sum(len(r['steps']) for r in x['recipes'])} steps: "
         f"{x['tally']['AI']} AI, {x['tally']['FORMULA']} formula/Python, {x['tally']['ACTION']} action, {x['tally']['CONTROL']} control "
         f"({x['tally']['AI']} probabilistic, {x['tally']['FORMULA'] + x['tally']['ACTION'] + x['tally']['CONTROL']} deterministic).",
         "", "_Generated from the recipe JSON by `tools/docgen.py`._", "", "## How the recipes connect", ""]
    L += [f"- `{a}` → **{c}** ({how})" for a, c, how in x["edges"]] or ["- One recipe."]
    for r in x["recipes"]:
        s = r["start"]
        L += ["", f"## {r['name']}", "", r["description"], "",
              f"**Starts as:** {s['kind']}" + (f" `{s['detail']}`" if s["detail"] else ""),
              f"**Input:** {', '.join(s['in']) or 'none'}  ", f"**Output:** {', '.join(s['out']) or 'none'}  ",
              f"**Connections:** {', '.join(r['connections'])}", "", "| # | Tag | Step | What it does |", "|---|---|---|---|"]
        for st in r["steps"]:
            what = ("&nbsp;&nbsp;" * st["depth"]) + st["what"] + (f" · {st['detail']}" if st["detail"] else "")
            L.append(f"| {st['n']} | {st['tag']} | {what} | {st['does'].replace('|', '/')} |")
    if x["tables"]:
        L += ["", "## Data tables", ""] + [f"- **{t['name']}**: {', '.join(t['columns'])}" for t in x["tables"]]
    return "\n".join(L) + "\n"


def versions_meta(b):
    """Optional: the live recipe versions this page was generated from (name:version_no), so a drift check can spot a stale page."""
    v = b.get("recipe_versions") or {}
    return ("\n  <meta name=\"recipe-versions\" content=\"" + html.escape(";".join(f"{k}:{n}" for k, n in sorted(v.items()))) + "\">") if v else ""


def page(b, x):
    e = html.escape
    tagcls = {"AI": "k-ai", "FORMULA": "k-formula", "ACTION": "k-action", "CONTROL": "k-control"}
    flow = "".join(f'<li><code>{e(a)}</code><span class="arr">{"⇢ async" if how == "async" else "→"}</span><b>{e(c)}</b></li>' for a, c, how in x["edges"])
    cards = []
    for r in x["recipes"]:
        s = r["start"]
        rows = "".join(
            f'<tr class="d{st["depth"]}"><td class="n">{st["n"]}</td><td><span class="t {tagcls[st["tag"]]}">{st["tag"]}</span></td>'
            f'<td class="w" style="padding-left:{10 + 18 * st["depth"]}px">{e(st["what"])}{(" <span class=det>" + e(st["detail"]) + "</span>") if st["detail"] else ""}</td>'
            f'<td>{e(st["does"])}</td></tr>' for st in r["steps"])
        cards.append(f'''<section class="recipe">
      <p class="eyebrow">{e(s["kind"])}{(" · " + e(s["detail"])) if s["detail"] else ""}</p>
      <h3>{e(r["name"])}</h3>
      <p class="desc">{e(r["description"])}</p>
      <div class="io"><div><b>Input</b>{e(", ".join(s["in"]) or "none")}</div><div><b>Output</b>{e(", ".join(s["out"]) or "none")}</div>
      <div><b>Connections</b>{e(", ".join(r["connections"]))}</div></div>
      <div class="tw"><table><thead><tr><th>#</th><th>Tag</th><th>Step</th><th>What it does</th></tr></thead><tbody>{rows}</tbody></table></div>
    </section>''')
    tables = "".join(f'<li><b>{e(t["name"])}</b>: {e(", ".join(t["columns"]))}</li>' for t in x["tables"])
    t = x["tally"]
    sc = b.get("showcase")
    show = ""
    if sc and sc.get("items"):
        tiles = "".join(f'''<figure><video src="{e(i["src"])}" poster="{e(i.get("poster", ""))}" autoplay muted loop playsinline preload="metadata"></video>
        <figcaption><b>{e(i["title"])}</b>{e(i.get("caption", ""))}</figcaption></figure>''' for i in sc["items"])
        show = (f'<h2>{e(sc.get("title", "What it makes"))}</h2>' + (f'<p class="lead">{e(sc["intro"])}</p>' if sc.get("intro") else "")
                + f'<div class="showcase">{tiles}</div>')
    return f'''<!doctype html>
<html lang="en-GB">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{e(b["title"])}: the recipes | Workato builds</title>
  <meta name="description" content="{e(b["summary"])}">{versions_meta(b)}
  <link rel="icon" type="image/png" href="/assets/favicon-w.png">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,800;1,9..144,500&family=Figtree:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/workato/recipes.css?v=20261211">
</head>
<body>
  <div class="wrap">
    <header class="top">
      <a class="brand" href="/workato/"><b style="font-family:Fraunces,Georgia,serif;font-weight:800;font-size:22px;line-height:1;letter-spacing:-.01em;color:#f7f6ff">Workato</b><span>Builds, by Workloft</span></a>
      <a class="back" href="/workato/#{e(b["slug"])}">&larr; All builds</a>
    </header>
    <p class="eyebrow">Recipe view · {e(b["date"])}</p>
    <h1>{e(b["title"])}. <span class="acc">The recipes.</span></h1>
    <p class="lead">{e(b["summary"])}</p>
    <div class="stats">
      <div><b>{len(x["recipes"])}</b>recipes</div><div><b>{sum(len(r["steps"]) for r in x["recipes"])}</b>steps</div>
      <div><b>{t["AI"]}</b>AI</div><div><b>{t["FORMULA"]}</b>formula / Python</div><div><b>{t["ACTION"]}</b>action</div><div><b>{t["CONTROL"]}</b>control</div>
    </div>
    <p class="note">Generated from the recipe JSON, so this is exactly what runs. IDs and workspace details removed. <a href="{e(b["code_url"])}" target="_blank" rel="noopener">Code on GitHub &rarr;</a></p>
    {"<h2>How the recipes connect</h2><ul class='flow'>" + flow + "</ul>" if flow else ""}
    {"".join(cards)}
    {"<h2>Data tables</h2><ul class='tables'>" + tables + "</ul>" if tables else ""}
    {show}
    <footer><span>Personal builds and views of Alfred Churchill; not official Workato content. Fictional data only.</span>
      <b style="font-family:Fraunces,Georgia,serif;font-weight:800;font-size:20px;line-height:1;letter-spacing:-.01em;color:#f7f6ff">Workato</b></footer>
  </div>
  <script src="/workato/assets/flow-bg.js" defer></script>
</body>
</html>
'''


if __name__ == "__main__":
    m = json.load(open(sys.argv[1]))
    for b in m["builds"]:
        x = load_build(b)
        if b.get("md_out"):
            open(b["md_out"], "w").write(md(b, x))
        if b.get("html_out"):
            open(b["html_out"], "w").write(page(b, x))
        print(b["slug"], len(x["recipes"]), "recipes", x["tally"])
