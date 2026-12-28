import re

# Recipe router, Outcome step 1, DETERMINISTIC: a correlation id and followed yes or no; the override reason only when not followed.


def main(input):
    cid = str(input.get("correlation_id") or "").strip()
    fol = str(input.get("followed") or "").strip().lower()
    why = re.sub(r"\s+", " ", str(input.get("override_reason") or "")).strip()[:300]
    if not re.fullmatch(r"[A-Za-z0-9._:-]{4,80}", cid):
        return {"ok": "no", "error": "correlation_id missing or malformed", "followed": "", "override_reason": ""}
    if fol not in ("yes", "no"):
        return {"ok": "no", "error": "followed must be yes or no", "followed": "", "override_reason": ""}
    return {"ok": "yes", "error": "", "followed": fol, "override_reason": "" if fol == "yes" else (why or "no reason given")}
