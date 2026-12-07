import json
import re


def main(input):
    """DETERMINISTIC: score each active playbook by keyword hits in the text. Clear match = one top score >= 1."""
    text = " " + str(input.get("text") or "").lower() + " "
    try:
        rows = json.loads(input.get("rows_json") or "[]")
    except Exception:
        rows = []
    cols = json.loads(input.get("cols_json") or "{}")
    get = lambda r, k: r.get(cols.get(k, k), r.get(k))
    scored, catalogue = [], []
    for r in rows:
        if str(get(r, "active")).lower() in ("false", "0"):
            continue
        name = str(get(r, "name") or "").strip()
        if not name:
            continue
        kws = [k.strip().lower() for k in str(get(r, "keywords") or "").split(",") if k.strip()]
        score = sum(1 for k in kws if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", text))
        scored.append((score, name, str(get(r, "gdoc_id") or "")))
        catalogue.append({"name": name, "keywords": ", ".join(kws)})
    scored.sort(key=lambda s: -s[0])
    top = scored[0] if scored else (0, "", "")
    clear = bool(scored) and top[0] >= 1 and (len(scored) == 1 or scored[1][0] < top[0])
    return {"need_ai": "no" if clear else "yes", "match_name": top[1] if clear else "", "match_score": str(top[0]),
            "catalogue_json": json.dumps(catalogue), "registry_json": json.dumps([{"name": s[1], "gdoc_id": s[2]} for s in scored])}
