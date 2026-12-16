import json
import re


def main(input):
    """DETERMINISTIC: score each recipe in the library by keyword hits in the request (longer keywords weigh more)."""
    text = " " + str(input.get("text") or "").lower() + " "
    try:
        rows = json.loads(input.get("rows_json") or "[]")
    except Exception:
        rows = []
    cols = json.loads(input.get("cols_json") or "{}")
    get = lambda r, k: r.get(cols.get(k, k), r.get(k))
    scored, catalogue, registry = [], [], []
    for r in rows:
        slug = str(get(r, "slug") or "").strip()
        if not slug:
            continue
        kws = [k.strip().lower() for k in str(get(r, "keywords") or "").split(",") if k.strip()]
        score = sum(len(k) for k in kws if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", text))
        row = {k: str(get(r, k) or "") for k in ("slug", "name", "project", "for", "run", "wow")}
        scored.append((score, slug))
        registry.append(row)
        catalogue.append({"slug": slug, "name": row["name"], "for": row["for"], "wow": row["wow"]})
    scored.sort(key=lambda s: -s[0])
    pick = scored[0][1] if scored and scored[0][0] > 0 else ""
    return {"keyword_pick": pick, "match_score": str(scored[0][0] if scored else 0),
            "catalogue_json": json.dumps(catalogue), "registry_json": json.dumps(registry)}
