import json

# Judge calibration, Run step 8, DETERMINISTIC: one data-table row per pair (label + blind prediction), ready for the foreach add.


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
    test = str(input.get("test") or "").strip().lower() in ("yes", "true", "1", "fail")
    pairs = _list(input.get("labelled_json"), "pairs")
    preds = {}
    for p in _list(input.get("preds_json"), "preds"):
        try:
            preds[int(p.get("i"))] = p
        except Exception:
            pass
    rows = []
    for i, p in enumerate(pairs):
        pr = preds.get(i) or {}
        pred = str(pr.get("pred") or "").upper().strip()
        pred = pred if pred in ("ACCEPT", "NOT") and p.get("label") != "OTHER" else ""
        try:
            pa = str(round(float(pr.get("p_accept")), 3)) if pred else ""
        except Exception:
            pa = ""
        rows.append({"pair_key": str(p.get("pair_key") or "")[:40], "ts": str(p.get("ts") or "")[:40],
                     "offer": str(p.get("offer") or "")[-1500:], "reply": str(p.get("reply") or "")[:600],
                     "label": p.get("label") or "OTHER", "label_why": str(p.get("label_why") or "")[:200], "pred": pred, "p_accept": pa,
                     "judge_why": str(pr.get("why") or "")[:300] if pred else "", "run_id": str(input.get("run_id") or ""),
                     "is_test": "yes" if test else "no"})
    missing = sum(1 for r in rows if r["label"] != "OTHER" and not r["pred"])
    return {"rows": rows, "n_rows": str(len(rows)), "n_missing_pred": str(missing)}
