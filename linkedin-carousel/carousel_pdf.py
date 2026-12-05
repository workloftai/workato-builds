"""LinkedIn carousel: render checked slide JSON to a portrait 1080x1350 PDF (one slide per page) with weasyprint.

Used by server.py route POST /carousel-pdf (added 5 Dec 2026 for the Workato "LinkedIn carousel" recipe, your Workato project).
Look: the Workato deck house format (navy ground, faint blueprint grid, teal/blue/purple accents, white W mark).

Input (dict): topic, handle?, slides [{type: hook|content|cta, kicker?, title, body?, stat?, stat_label?}].
Everything is HTML-escaped; the recipe guarantees the content, this module only lays it out.
"""
import base64
import html
import os

MARK = os.environ.get("CAROUSEL_MARK", "")   # optional white logo PNG for the top-left corner

CSS = """
@page { size: 1080px 1350px; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Lato, "Helvetica Neue", Helvetica, Arial, sans-serif; color: #E8EEF7; }
.s { width: 1080px; height: 1350px; position: relative; overflow: hidden; page-break-after: always;
     padding: 150px 96px 130px; display: flex; flex-direction: column; justify-content: center;
     background: radial-gradient(circle at 88% 6%, rgba(80,90,200,.30), transparent 48%),
                 radial-gradient(circle at 6% 4%, rgba(45,212,191,.18), transparent 45%),
                 linear-gradient(155deg, #0d1b2a 0%, #0a0f1a 62%); }
.s:last-child { page-break-after: auto; }
.grid { position: absolute; left: 0; top: 0; width: 1080px; height: 1350px; opacity: .55;
        background-image: linear-gradient(rgba(148,163,184,.10) 1px, transparent 1px),
                          linear-gradient(90deg, rgba(148,163,184,.10) 1px, transparent 1px);
        background-size: 72px 72px; }
.mark { position: absolute; top: 64px; left: 96px; height: 44px; }
.num { position: absolute; top: 72px; right: 96px; font-size: 26px; letter-spacing: .14em; color: #7DD3C8; font-weight: 700; }
.bar { position: absolute; left: 0; bottom: 0; height: 10px; background: linear-gradient(90deg, #2dd4bf, #38bdf8, #a78bfa); }
.foot { position: absolute; left: 96px; right: 96px; bottom: 56px; font-size: 24px; color: #8A9BB4; }
.foot .swipe { float: right; color: #2dd4bf; font-weight: 700; }
.kick { font-size: 28px; letter-spacing: .16em; text-transform: uppercase; color: #2dd4bf; font-weight: 800; margin-bottom: 28px; }
h1 { font-size: 92px; line-height: 1.04; margin: 0; font-weight: 900; color: #fff; }
h2 { font-size: 70px; line-height: 1.08; margin: 0; font-weight: 900; color: #fff; }
.body { font-size: 40px; line-height: 1.38; color: #C9D4E5; margin-top: 40px; }
.stat { font-size: 190px; line-height: 1; font-weight: 900; color: #2dd4bf; margin-bottom: 12px; }
.stat-l { font-size: 30px; color: #a78bfa; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; margin-bottom: 40px; }
.hook h1 { font-size: 104px; }
.hook .rule, .cta .rule { width: 160px; height: 10px; margin-top: 56px; background: linear-gradient(90deg, #2dd4bf, #38bdf8, #a78bfa); }
.cta h2 { font-size: 80px; }
"""


def _e(x):
    return html.escape(str(x or "").strip())


def _mark():
    if not MARK or not os.path.isfile(MARK):
        return ""
    with open(MARK, "rb") as fh:
        return "data:image/png;base64," + base64.b64encode(fh.read()).decode()


def build_html(c):
    slides = [s for s in (c.get("slides") or []) if isinstance(s, dict)]
    assert 3 <= len(slides) <= 12, f"need 3 to 12 slides, got {len(slides)}"
    mark, n, handle = _mark(), len(slides), _e(c.get("handle") or "")
    mark_html = f'<img class="mark" src="{mark}">' if mark else ""
    out = []
    for i, s in enumerate(slides, 1):
        kind = s.get("type") if s.get("type") in ("hook", "content", "cta") else "content"
        inner = f'<div class="kick">{_e(s.get("kicker"))}</div>' if s.get("kicker") else ""
        if s.get("stat"):
            inner += f'<div class="stat">{_e(s["stat"])}</div>'
            if s.get("stat_label"):
                inner += f'<div class="stat-l">{_e(s["stat_label"])}</div>'
        tag = "h1" if kind == "hook" else "h2"
        inner += f"<{tag}>{_e(s.get('title'))}</{tag}>"
        if s.get("body"):
            inner += f'<div class="body">{_e(s["body"])}</div>'
        if kind in ("hook", "cta"):
            inner += '<div class="rule"></div>'
        swipe = '<span class="swipe">Swipe &rarr;</span>' if i < n else ""
        out.append(f'<section class="s {kind}"><div class="grid"></div>{mark_html}'
                   f'<div class="num">{i:02d} / {n:02d}</div><div>{inner}</div>'
                   f'<div class="foot">{handle}{swipe}</div><div class="bar" style="width:{1080 * i // n}px"></div></section>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{_e(c.get("topic"))}</title>'
            f"<style>{CSS}</style></head><body>{''.join(out)}</body></html>")


def render(c, out_dir):
    """Write carousel.html + carousel.pdf into out_dir. Returns (html_path, pdf_path, pages)."""
    from weasyprint import HTML
    os.makedirs(out_dir, exist_ok=True)
    h = os.path.join(out_dir, "carousel.html")
    p = os.path.join(out_dir, "carousel.pdf")
    with open(h, "w") as fh:
        fh.write(build_html(c))
    doc = HTML(filename=h).render()
    doc.write_pdf(p)
    return h, p, len(doc.pages)
