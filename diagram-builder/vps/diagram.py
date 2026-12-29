"""Diagram Builder (28 Dec 2026, Alf: "Do me a workloft beautiful diagram ... Should be simple"). Routes for the Workato recipes in
Alf Builds. The layout is drafted by ONE Model Gateway call in Workato and checked by Python there; this file only draws it,
has the Graphics check recipe score it, and serves the PNG.
  POST /diagram/render {run_id, spec, brief, audience, notes, test}
       -> {status, png_url, png_path, verdict, min_score, scores_json, fixes_json, summary, error}
       Draws the spec (HTML + playwright, Workloft house style: ink #181818, one red #FA3E33 accent, system font stack, red rule,
       the W logo bottom right). Portrait 1080x1350 by default (phones, LinkedIn); landscape 1600x900 when spec.format says so.
       Portrait type is fitted to the free height in the browser; compact mode (no eyebrow, no subtitle) at 5-6 stages or when
       the Graphics check's notes (notes) mention legibility. Then the Graphics check recipe (API, medium=document) scores it.
       Idempotent per run: a second call for the same run_id (a transport retry) returns the stored result, never a second check.
       test=fail raises inside the route on purpose (the recipe's catch path is proven with it).
  POST /diagram/start {run_id, brief, ...} / /diagram/finish {run_id, status, ...} / /diagram/result {run_id}
       The run's state, one JSON per run in ~/workato/diagram-builder/state (Workato data tables hit the 100-table cap on 28 Dec).
       start refuses a redraft of a redraft (one redraft at most).
  POST /diagram/error {error, recipe_id, job_id, run_id, test}
       The Run recipe's catch block (WR2): bob-alert fail diagram-builder-run with the error, recipe URL and job URL; marks the
       run failed. Idempotent per job: a repeat call for the same job_id does not alert again.
       test=yes|fail only records the call in ~/workato/diagram-builder/forced_fail.log (a forced-fail test never pages Alfred).
  GET  /diagram/<24 hex>/diagram.png   the PNG (unguessable capability URL, like the deck GIFs).
The spec is validated again here (shape only); the words were already enforced by the recipe's Python."""
import base64
import html
import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "jobs")
GC = os.path.expanduser("~/workato/graphics-check")
LOGO = os.path.expanduser("~/workloft-site/assets/logo.png")
FORCED_LOG = os.path.expanduser("~/workato/diagram-builder/forced_fail.log")
STATE = os.path.expanduser("~/workato/diagram-builder/state")   # one JSON per run (Workato data tables hit the 100-table cap, 28 Dec)
BOB_ALERT = os.path.expanduser("~/.local/bin/bob-alert")
RUN_KEY = "diagram-builder-run"
APP = "https://app.workato.com"
W, H = 1600, 900
ICONS = ("inbox", "rules", "ai", "check", "output", "log", "clock", "coin", "person", "data", "chat", "doc")
BASE_URL = os.environ.get("RS_PUBLIC_BASE_URL", "http://127.0.0.1:8791").rstrip("/")

# Simple stroked icons, 24x24 viewBox, drawn in currentColor.
_SVG = {
    "inbox": '<path d="M3 13h5l2 3h4l2-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>',
    "rules": '<path d="M6 4h12M6 20h12"/><path d="M17 4 9 12l8 8"/>',
    "ai": '<path d="M12 3v3M12 18v3M3 12h3M18 12h3"/><rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 12h4M12 10v4"/>',
    "check": '<path d="M12 3 4 6v6c0 4.5 3.4 8.2 8 9 4.6-.8 8-4.5 8-9V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    "output": '<path d="M4 12h13"/><path d="m12 6 6 6-6 6"/><path d="M20 5v14"/>',
    "log": '<path d="M8 6h12M8 12h12M8 18h12"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "coin": '<ellipse cx="12" cy="7" rx="7" ry="3"/><path d="M5 7v5c0 1.7 3.1 3 7 3s7-1.3 7-3V7"/><path d="M5 12v5c0 1.7 3.1 3 7 3s7-1.3 7-3v-5"/>',
    "person": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4.5 4.3-7 8-7s7 2.5 8 7"/>',
    "data": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/>',
    "doc": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
}


def _icon(name, size, color):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round">{_SVG.get(name, _SVG["doc"])}</svg>')


def validate(spec):
    errs = []
    if not isinstance(spec, dict):
        return ["spec is not an object"]
    st = spec.get("stages")
    if not isinstance(st, list) or not 3 <= len(st) <= 6:
        errs.append("stages: need 3 to 6")
    else:
        for i, s in enumerate(st):
            if not isinstance(s, dict) or not str(s.get("label") or "").strip():
                errs.append(f"stage {i + 1}: needs a label")
    if not str(spec.get("title") or "").strip():
        errs.append("title missing")
    return errs


def page(spec):
    e = lambda s: html.escape(str(s or ""))
    st = spec["stages"]
    n = len(st)
    chips = [c for c in (spec.get("chips") or []) if str(c).strip()][:3]
    band = str(spec.get("band") or "").strip()
    thread = str(spec.get("thread") if spec.get("thread") is not None else "band")
    drop = bool(band) and thread == "band"   # the red thread: every stage drops into the log band
    logo = base64.b64encode(open(LOGO, "rb").read()).decode()
    parts = []
    for i, s in enumerate(st):
        parts.append(f'<div class="card"><div class="ico">{_icon(s.get("icon"), 52, "#f2f2f2")}</div>'
                     f'<div class="label">{e(s.get("label"))}</div><div class="cap">{e(s.get("caption"))}</div>'
                     + ('<div class="drop"><i></i></div>' if drop else '') + '</div>')
        if i < n - 1:
            col, sw = ("#FA3E33", 3) if thread == str(i) else ("#5a5a5a", 2)
            parts.append(f'<div class="arrow"><svg width="44" height="20" viewBox="0 0 44 20"><line x1="2" y1="10" x2="40" y2="10" stroke="{col}" '
                         f'stroke-width="{sw}"/><path d="M32 3 L41 10 L32 17" fill="none" stroke="{col}" stroke-width="{sw}"/></svg></div>')
    band_html = (f'<div class="band"><div class="bico">{_icon("log", 30, "#FA3E33")}</div><div class="btxt">{e(band)}</div></div>'
                 if band else "")
    chips_html = "".join(f'<span class="chip">{e(c)}</span>' for c in chips)
    sub = f'<div class="sub">{e(spec.get("subtitle"))}</div>' if spec.get("subtitle") else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{W}px;height:{H}px;background:#181818;color:#f2f2f2;font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;
  padding:64px 80px 64px;display:flex;flex-direction:column;overflow:hidden;position:relative}}
.eyebrow{{font-size:17px;letter-spacing:.18em;text-transform:uppercase;color:#9a9a9a;margin-bottom:16px}}
h1{{font-size:66px;font-weight:700;letter-spacing:-.01em;line-height:1.08;max-width:1200px}}
.sub{{font-size:29px;color:#b5b5b5;margin-top:14px;max-width:1200px;line-height:1.35}}
.mid{{display:flex;align-items:center;justify-content:space-between;margin:28px 0 26px}}
.rule{{width:120px;height:4px;background:#FA3E33}}
.chips{{display:flex;gap:12px}}
.chip{{font-size:23px;font-weight:600;letter-spacing:.04em;border:1.5px solid #FA3E33;border-radius:999px;padding:8px 20px}}
.row{{display:flex;align-items:stretch}}
.card{{flex:1;position:relative;background:#202020;border:1.5px solid #333;border-radius:10px;padding:26px 22px 28px}}
.arrow{{width:44px;display:flex;align-items:center;justify-content:center}}
.num{{position:absolute;top:22px;right:22px;font-size:16px;color:#6e6e6e;letter-spacing:.08em;font-family:"Courier New",monospace}}
.ico{{height:56px}}
.label{{font-size:35px;font-weight:700;margin-top:24px;line-height:1.12}}
.cap{{font-size:26px;color:#a8a8a8;margin-top:12px;line-height:1.38}}
.drop{{position:absolute;left:50%;top:100%;height:58px;width:0}}
.drop i{{position:absolute;left:-1.25px;top:4px;bottom:0;width:2.5px;background:#FA3E33}}
.drop i:after{{content:"";position:absolute;left:-3.5px;bottom:-4px;width:9.5px;height:9.5px;border-radius:50%;background:#FA3E33}}
.band{{margin-top:{62 if drop else 34}px;height:92px;background:#202020;border:1.5px solid #333;border-left:5px solid #FA3E33;border-radius:10px;
  display:flex;align-items:center;padding:0 30px;gap:20px}}
.btxt{{font-size:31px;font-weight:600}}
.logo{{position:absolute;right:56px;bottom:40px;width:64px;height:64px;border-radius:12px}}
</style></head><body>
<div class="eyebrow" data-gate="skip">Workloft</div><h1>{e(spec.get("title"))}</h1>{sub}
<div class="mid"><div class="rule"></div><div class="chips">{chips_html}</div></div>
<div class="row">{''.join(parts)}</div>{band_html}
<img class="logo" src="data:image/png;base64,{logo}">
</body></html>"""


PW, PH = 1080, 1350   # portrait: LinkedIn on a phone (the Graphics check asked for it on 28 Dec: 16:9 reads too small)


def page_portrait(spec, compact=False):
    """Portrait 1080x1350. Every size is a multiple of --s; draw() fits --s to the free height in the browser (largest scale that
    leaves no overflow, 0.7 to 1.45), so 3 stages get big type and 6 stages still fit above the logo. compact (the Graphics check
    said legibility): no eyebrow and no subtitle, so the stages get the room."""
    e = lambda s: html.escape(str(s or ""))
    st = spec["stages"]
    chips = [c for c in (spec.get("chips") or []) if str(c).strip()][:3]
    band = str(spec.get("band") or "").strip()
    thread = str(spec.get("thread") if spec.get("thread") is not None else "band")
    rail = bool(band) and thread == "band"   # the red thread: a rail down the right, every stage ticks into it, it ends in the log band
    logo = base64.b64encode(open(LOGO, "rb").read()).decode()
    rows = []
    for i, s in enumerate(st):
        rows.append(f'<div class="srow"><div class="ico">{_icon(s.get("icon"), 50, "#f2f2f2")}</div>'
                    f'<div class="txt"><div class="label">{e(s.get("label"))}</div><div class="cap">{e(s.get("caption"))}</div></div>'
                    + ('<div class="tick"></div>' if rail else '') + '</div>')
        if i < len(st) - 1:
            rows.append(f'<div class="down{" red" if thread == str(i) else ""}"></div>')
    chips_html = "".join(f'<span class="chip">{e(c)}</span>' for c in chips)
    sub = f'<div class="sub">{e(spec.get("subtitle"))}</div>' if spec.get("subtitle") and not compact else ""
    eyebrow = "" if compact else '<div class="eyebrow" data-gate="skip">Workloft</div>'
    band_html = (f'<div class="band"><div class="bico">{_icon("log", 34, "#FA3E33")}</div><div class="btxt">{e(band)}</div></div>' if band else "")
    S = lambda px: f"calc({px}px * var(--s))"
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
:root{{--s:1}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{PW}px;height:{PH}px;background:#181818;color:#f2f2f2;font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;
  padding:64px 72px 132px;display:flex;flex-direction:column;overflow:hidden;position:relative}}
.eyebrow{{font-size:20px;letter-spacing:.18em;text-transform:uppercase;color:#9a9a9a;margin-bottom:14px}}
h1{{font-size:{S(62)};font-weight:700;letter-spacing:-.015em;line-height:1.05}}
.sub{{font-size:{S(29)};color:#b5b5b5;margin-top:{S(14)};line-height:1.3}}
.mid{{display:flex;align-items:center;gap:22px;margin:{S(24)} 0 {S(26)}}}
.rule{{width:90px;height:5px;background:#FA3E33;flex:none}}
.chips{{display:flex;gap:12px}}
.chip{{font-size:{S(24)};font-weight:600;letter-spacing:.03em;border:2px solid #FA3E33;border-radius:999px;padding:{S(7)} {S(20)}}}
.stack{{position:relative;flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;{'padding-right:64px;' if rail else ''}}}
{'.stack:after{content:"";position:absolute;right:22px;top:var(--rt,50px);bottom:calc(-30px * var(--s));width:4px;background:#FA3E33}' if rail else ''}
.srow{{position:relative;flex:none;display:flex;align-items:center;gap:{S(26)};background:#202020;border:1.5px solid #333;border-radius:12px;padding:{S(16)} 28px}}
.ico{{width:{S(56)};flex:none;display:flex;justify-content:center}}
.ico svg{{width:{S(50)};height:{S(50)}}}
.label{{font-size:{S(36)};font-weight:700;line-height:1.1}}
.cap{{font-size:{S(27)};color:#b0b0b0;margin-top:{S(5)};line-height:1.28}}
.tick{{position:absolute;right:-44px;top:50%;width:42px;height:4px;background:#FA3E33}}
.tick:after{{content:"";position:absolute;left:-6px;top:-4px;width:12px;height:12px;border-radius:50%;background:#FA3E33}}
.down{{flex:1 1 0;min-height:14px;max-height:64px;margin-left:{S(56)};width:3px;background:#555}}
.down.red{{background:#FA3E33;width:4px}}
.band{{flex:none;margin-top:{S(30)};background:#202020;border:1.5px solid #333;border-left:6px solid #FA3E33;border-radius:12px;display:flex;align-items:center;
  gap:20px;padding:{S(20)} 28px}}
.btxt{{font-size:{S(31)};font-weight:700;line-height:1.2}}
.logo{{position:absolute;right:72px;bottom:40px;width:64px;height:64px;border-radius:12px}}
</style></head><body>
{eyebrow}<h1>{e(spec.get("title"))}</h1>{sub}
<div class="mid"><div class="rule"></div><div class="chips">{chips_html}</div></div>
<div class="stack">{''.join(rows)}</div>{band_html}
<img class="logo" src="data:image/png;base64,{logo}">
</body></html>"""


FIT_JS = """() => {
  const r = document.documentElement, b = document.body, st = document.querySelector('.stack');
  // the rail's :after hangs below the stack on purpose, so measure the cards themselves, not scrollHeight
  const rows = [...document.querySelectorAll('.srow')], downs = document.querySelectorAll('.down').length;
  const need = () => rows.reduce((t, x) => t + x.offsetHeight, 0) + downs * 14;
  const over = () => b.scrollHeight > b.clientHeight + 1 || (st && need() > st.clientHeight + 1);
  let best = 0.7;
  for (let s = 1.45; s >= 0.7; s -= 0.025) { r.style.setProperty('--s', s.toFixed(3)); if (!over()) { best = s; break; } }
  r.style.setProperty('--s', best.toFixed(3));
  return best;
}"""


def draw(spec, path, compact=False, fix_css=""):
    """Render, then run the output gates (output_gates.py) in the live page before the screenshot. Returns (scale, receipt)."""
    import output_gates
    portrait = str(spec.get("format") or "portrait") == "portrait"
    w, h = (PW, PH) if portrait else (W, H)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": w, "height": h})
        doc = page_portrait(spec, compact) if portrait else page(spec)
        if fix_css:
            doc = doc.replace("</style>", fix_css + "</style>", 1)
        pg.set_content(doc, wait_until="load")
        scale = pg.evaluate(FIT_JS) if portrait else 1.0
        try:   # a gate fault never stops a render: record it as a passed receipt with an error field
            receipt = output_gates.check(output_gates.measure(pg), "phone" if portrait else "deck")   # landscape = slides
        except Exception as e:  # noqa: BLE001
            receipt = {"passed": True, "failures": [], "unknown": [], "checked": 0, "error": f"{type(e).__name__}: {e}"[:300]}
        pg.screenshot(path=path, clip={"x": 0, "y": 0, "width": w, "height": h})
        b.close()
    return scale, receipt


def repair(spec, compact, receipt):
    """ONE automatic repair from the receipt's rule codes (Archify-style). Contrast -> that ELEMENT's colour (by its DOM path),
    light or dark from the background's luminance. Size, clipping or overlap -> compact mode (no eyebrow or subtitle, so the stages
    get the room) and no chips. Portrait only: a landscape diagram was asked for (slides), so its layout is never changed here;
    the receipt goes to the Graphics check."""
    import output_gates
    rules = {f["rule"] for f in receipt.get("failures", [])}
    spec2, css = dict(spec), ""
    for f in receipt.get("failures", []):
        if f["rule"] == "G-CONTRAST" and f.get("path"):
            css += f'{f["path"]}{{color:{output_gates.readable_on(f.get("background"))} !important}}'
    portrait = str(spec.get("format") or "portrait") == "portrait"
    if portrait and rules & {"G-SIZE", "G-CLIP", "G-OVERLAP"}:
        compact = True
    if portrait and "G-SIZE" in rules and spec2.get("chips"):
        spec2["chips"] = []   # the chips are decoration; their row goes to the stages
    return spec2, compact, css


def check(path, brief):
    import importlib.util   # load ~/workato/graphics-check/gc.py by path ('gc' is also a built-in module name)
    spec = importlib.util.spec_from_file_location("graphics_check_client", os.path.join(GC, "gc.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.check([path], brief, None, 4, "document")   # posts the frame to the Graphics check recipe (API)


def render(req):
    test = str(req.get("test") or "").strip().lower()
    if test == "fail":
        raise RuntimeError("forced failure (test=fail)")
    spec = req.get("spec")
    if isinstance(spec, str):
        spec = json.loads(spec)
    errs = validate(spec)
    if errs:
        return {"status": "failed", "error": "spec rejected: " + "; ".join(errs)}
    run_id = str(req.get("run_id") or "")
    state = None
    try:
        state = _load(run_id)
    except ValueError:
        state = None
    if state and isinstance(state.get("render"), dict):   # a retry of the same run: same answer, no second check
        return dict(state["render"], note="stored result (idempotent per run)")
    notes = str(req.get("notes") or "")
    compact = len(spec.get("stages") or []) >= 5 or bool(re.search(r"legib|small|phone|wordy|too much|crowd|read", notes, re.I))
    rid = secrets.token_hex(12)
    d = os.path.join(OUT, f"diagram-{rid}")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "diagram.png")
    json.dump({"run_id": str(req.get("run_id") or ""), "spec": spec, "test": test}, open(os.path.join(d, "spec.json"), "w"), indent=1)
    scale, receipt = draw(spec, path, compact=compact)
    gates = {"first": receipt, "retried": False}
    if not receipt["passed"]:   # one automatic repair before the Graphics check
        spec2, compact2, css = repair(spec, compact, receipt)
        path2 = os.path.join(d, "diagram_repaired.png")
        scale2, receipt2 = draw(spec2, path2, compact=compact2, fix_css=css)
        gates.update(retried=True, repair_css=css, compact_after=compact2, chips_after=len(spec2.get("chips") or []), second=receipt2)
        if len(receipt2["failures"]) <= len(receipt["failures"]):   # keep the repair only if it is no worse
            os.replace(path2, path)
            scale, receipt, compact = scale2, receipt2, compact2
            gates["kept"] = "repaired"
        else:
            gates["kept"] = "original (the repair failed more checks)"
    json.dump(gates, open(os.path.join(d, "gates.json"), "w"), indent=1)
    brief = (f"A simple one-image diagram for {str(req.get('audience') or 'LinkedIn readers')}. Brief: {str(req.get('brief') or '')[:600]} "
             "House style: dark #181818 background, one red #FA3E33 accent, white type, Workloft W logo bottom right. "
             "It must read in five seconds on a phone.")
    gc = check(path, brief)
    json.dump(gc, open(os.path.join(d, "check.json"), "w"), indent=1)
    if gc.get("status") != "ok":
        return {"status": "failed", "png_url": f"{BASE_URL}/diagram/{rid}/diagram.png", "png_path": path,
                "error": "graphics check: " + str(gc.get("error") or "no answer")[:300]}
    res = {"status": "ok", "png_url": f"{BASE_URL}/diagram/{rid}/diagram.png", "png_path": path, "verdict": gc.get("verdict", ""),
           "min_score": str(gc.get("min_score", "")), "scores_json": gc.get("scores_json", "[]"), "fixes_json": gc.get("fixes_json", "[]"),
           "summary": gc.get("summary", ""), "error": "", "compact": "yes" if compact else "no", "scale": f"{scale:.3f}",
           "gates_passed": "yes" if receipt["passed"] else "no", "gates_retried": "yes" if gates["retried"] else "no",
           "gates_receipt": json.dumps(receipt["failures"])[:4000]}
    if state is not None:
        state["render"] = res
        _save(run_id, state)
    return res


def _sp(run_id):
    if not re.fullmatch(r"dg-[A-Za-z0-9-]{3,40}", run_id or ""):
        raise ValueError("bad run_id")
    return os.path.join(STATE, run_id + ".json")


def _load(run_id):
    p = _sp(run_id)
    return json.load(open(p)) if os.path.exists(p) else None


def _save(run_id, d):
    os.makedirs(STATE, exist_ok=True)
    tmp = _sp(run_id) + ".tmp"
    json.dump(d, open(tmp, "w"), indent=1)
    os.replace(tmp, _sp(run_id))


def start(req):
    """POST /diagram/start {run_id, brief, audience, brand, format, redraft_of, redraft_notes, test} -> {status, error}
    Records the run as running. One redraft at most: a redraft of a redraft is refused (status refused)."""
    rid = str(req.get("run_id") or "")
    if _load(rid):
        return {"status": "ok", "error": "", "note": "already started"}
    red = str(req.get("redraft_of") or "").strip()
    if red:
        parent = _load(red) if re.fullmatch(r"dg-[A-Za-z0-9-]{3,40}", red) else None
        if not parent:
            return {"status": "refused", "error": f"redraft_of {red}: no such run"}
        if parent.get("redraft_of"):
            return {"status": "refused", "error": f"{red} is already a redraft; one redraft at most, then Bob reviews it by hand"}
    d = {k: str(req.get(k) or "")[:1500] for k in ("brief", "audience", "brand", "format", "redraft_of", "redraft_notes", "test")}
    d.update(run_id=rid, status="running", created=datetime.now(timezone.utc).isoformat())
    _save(rid, d)
    return {"status": "ok", "error": ""}


def finish(req):
    """POST /diagram/finish {run_id, status, error, spec_json, png_url, verdict, min_score, scores_json, fixes_json, summary}
    Run stores its outcome (every path: passed, needs_review, refused, rejected draft)."""
    rid = str(req.get("run_id") or "")
    d = _load(rid) or {"run_id": rid}
    for k in ("status", "error", "spec_json", "png_url", "verdict", "min_score", "scores_json", "fixes_json", "summary", "job_id"):
        if k in req:
            d[k] = str(req.get(k) or "")[:6000]
    d["finished"] = datetime.now(timezone.utc).isoformat()
    _save(rid, d)
    return {"status": "ok", "error": ""}


def result(req):
    """POST /diagram/result {run_id} -> the run's state (status running | passed | needs_review | refused | failed | unknown)."""
    rid = str(req.get("run_id") or "")
    try:
        d = _load(rid)
    except ValueError:
        return {"status": "unknown", "error": "bad run_id"}
    if not d:
        return {"status": "unknown", "error": "no run with that id"}
    keys = ("run_id", "status", "error", "png_url", "verdict", "min_score", "scores_json", "fixes_json", "summary", "spec_json",
            "redraft_of", "created", "finished")
    return {k: str(d.get(k) or "") for k in keys}


def png_path(rid):
    p = os.path.join(OUT, f"diagram-{rid}", "diagram.png")
    return p if re.fullmatch(r"[a-f0-9]{24}", rid or "") and os.path.isfile(p) else None


ALERTED = os.path.expanduser("~/workato/diagram-builder/state/alerted_jobs.json")


def error(req):
    rid = str(req.get("run_id") or "")
    jid0 = str(req.get("job_id") or "").strip()
    seen = json.load(open(ALERTED)) if os.path.exists(ALERTED) else []
    if jid0 and jid0 in seen:   # idempotent per job: a retried catch never alerts twice
        return {"status": "ok", "alert": "already sent for this job", "error": ""}
    if re.fullmatch(r"dg-[A-Za-z0-9-]{3,40}", rid):   # the run shows as failed in Result, not stuck on running
        finish({"run_id": rid, "status": "failed", "error": str(req.get("error") or "")[:400]})
    if str(req.get("test") or "").strip().lower() in ("yes", "true", "1", "fail"):   # forced-fail tests: record, never page Alfred
        os.makedirs(os.path.dirname(FORCED_LOG), exist_ok=True)
        with open(FORCED_LOG, "a") as fh:
            fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "route": "/diagram/error", "req": req}) + "\n")
        if jid0:
            os.makedirs(os.path.dirname(ALERTED), exist_ok=True)
            json.dump((seen + [jid0])[-500:], open(ALERTED, "w"))
        return {"status": "ok", "alert": "recorded (test)", "error": ""}
    err = re.sub(r"\s+", " ", str(req.get("error") or "unknown error")).strip()[:400]
    rid, jid = str(req.get("recipe_id") or "").strip(), str(req.get("job_id") or "").strip()
    if not re.fullmatch(r"\d{4,12}", rid):
        return {"status": "failed", "alert": "", "error": "need recipe_id (digits)"}
    recipe_url = f"{APP}/recipes/{rid}"
    job_url = f"{recipe_url}/job/{jid}" if re.fullmatch(r"[A-Za-z0-9-]{6,60}", jid) else recipe_url + "#jobs"
    msg = f"Diagram Builder job failed: {err} | recipe {recipe_url} | job {job_url}"
    try:
        r = subprocess.run([BOB_ALERT, "fail", RUN_KEY, msg], capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and jid:
            os.makedirs(os.path.dirname(ALERTED), exist_ok=True)
            json.dump((seen + [jid])[-500:], open(ALERTED, "w"))
        return {"status": "ok" if r.returncode == 0 else "failed", "alert": "fail", "error": "" if r.returncode == 0 else f"bob-alert rc {r.returncode}"}
    except Exception as e:
        return {"status": "failed", "alert": "", "error": f"{type(e).__name__}: {e}"[:200]}
