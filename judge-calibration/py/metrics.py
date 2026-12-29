import json
from datetime import date

# Judge calibration, Run step 11, DETERMINISTIC (H01): agreement, Cohen's kappa and the catch rate per answer over the last 60
# judged pairs. CHANGE and REJECT count as NOT; OTHER and unjudged rows are left out. Test runs measure only their own test rows.
# Every non-test run sends the line to the VPS board route, which keeps at most one line per ISO week (first run of the week wins).
WINDOW = 60
SWITCH = "2026-12-28 14:05"   # London time, as the created column stores it; judge moved to Sonnet 5.6 (Alf OK, 28 Dec): rows created from here on were judged by it


def _rows(rows_json, cols_json):
    try:
        rows = json.loads(rows_json or "[]") or []
        cols = json.loads(cols_json or "{}") or {}
    except Exception:
        return []
    back = {v: k for k, v in cols.items()}
    return [{back.get(k, k): v for k, v in (r or {}).items()} for r in rows if isinstance(r, dict)]


def _int(v):
    try:
        return int(float(v or 0))
    except Exception:
        return 0


def _kappa(y, p):
    n = len(y)
    if not n:
        return None
    po = sum(1 for a, b in zip(y, p) if a == b) / n
    pe = sum((y.count(L) / n) * (p.count(L) / n) for L in ("ACCEPT", "NOT"))
    return (po - pe) / (1 - pe) if pe < 1 else None   # undefined when both sides only ever say one thing


def _ci(y, p, reps=1000):
    """95% bootstrap interval for kappa (28 Dec, from judge-calibrate): resample the pairs with replacement. A fixed seed keeps it
    deterministic (same rows, same interval)."""
    import random
    n, rng, ks = len(y), random.Random(20261228), []
    if n < 10:
        return None
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        k = _kappa([y[i] for i in idx], [p[i] for i in idx])
        if k is not None:
            ks.append(k)
    if len(ks) < reps // 2:
        return None
    ks.sort()
    return ks[int(0.025 * len(ks))], ks[min(len(ks) - 1, int(0.975 * len(ks)))]


def _probes(rows, today, days=28):
    """Option-order test (28 Dec): Daily options Judge pick re-asks the judge with the card rotated and stores a kind=probe row whose
    detail_json says whether the mapped-back pick matched the real judge pick. Same pick = the judge follows the option, not the slot."""
    cut = date.fromordinal(today.toordinal() - days).isoformat()
    same = tot = 0
    for r in rows:
        if r.get("kind") != "probe" or (r.get("run_date") or "") < cut or r.get("run_date") == "1999-01-01":
            continue
        try:
            d = json.loads(r.get("detail_json") or "{}")
        except Exception:
            continue
        if d.get("same") in ("yes", "no"):
            tot += 1
            same += d["same"] == "yes"
    return same, tot


def _pct(a, b):
    return f"{round(100 * a / b)}%" if b else "n/a"


def main(input):
    test = str(input.get("test") or "").strip().lower() in ("yes", "true", "1", "fail")
    run_id = str(input.get("run_id") or "")
    today = date.fromisoformat(str(input.get("today") or "")[:10])
    rows = _rows(input.get("rows_json"), input.get("cols_json"))
    if test:
        rows = [r for r in rows if r.get("run_id") == run_id]
    else:
        rows = [r for r in rows if (r.get("is_test") or "no") != "yes"]
    done = [r for r in rows if r.get("label") in ("ACCEPT", "CHANGE", "REJECT") and r.get("pred") in ("ACCEPT", "NOT")]
    done.sort(key=lambda r: r.get("ts") or "")
    win = done[-WINDOW:]
    n = len(win)
    y = ["ACCEPT" if r["label"] == "ACCEPT" else "NOT" for r in win]
    p = [r["pred"] for r in win]
    agree = sum(1 for a, b in zip(y, p) if a == b)
    k = _kappa(y, p)
    kappa = str(round(k, 2)) if k is not None else "n/a"
    ci = _ci(y, p) if k is not None else None
    ci_txt = f" (95% range {ci[0]:.2f} to {ci[1]:.2f})" if ci else ""   # short wording: the board title holds 200 characters
    p_same, p_tot = _probes(_rows(input.get("do_rows_json"), input.get("do_cols_json")), today)
    new = [r for r in done if str(r.get("created") or "")[:16] >= SWITCH]
    yn = ["ACCEPT" if r["label"] == "ACCEPT" else "NOT" for r in new]
    kn = _kappa(yn, [r["pred"] for r in new]) if len(new) >= 10 else None
    new_txt = (f"; Sonnet 5.6: {len(new)} calls, kappa {kn:.2f}" if kn is not None else f"; Sonnet 5.6: {len(new)} calls so far")
    probe_txt = f"; reordered same {p_same}/{p_tot}" if p_tot else ""
    nots, accs = y.count("NOT"), y.count("ACCEPT")
    c_not = sum(1 for a, b in zip(y, p) if a == "NOT" and b == "NOT")
    c_acc = sum(1 for a, b in zip(y, p) if a == "ACCEPT" and b == "ACCEPT")
    yes_rate = _pct(p.count("ACCEPT"), n)
    iso = today.isocalendar()
    week = f"{iso[0]}-W{iso[1]:02d}"
    head = (f"judge agreed {_pct(agree, n)} of last {n}, caught {c_not}/{nots} nos, {c_acc}/{accs} yeses, "
            f"said yes {yes_rate}, kappa {kappa}")
    line = "no judged calls yet"
    if n:   # 172-character budget (M4): the board title is "Judge calibration YYYY-Www: " + line, max 200. Whole parts are
        line = head   # dropped from the end (option-order, then Sonnet, then the range); a number is never cut in half.
        for extra in (ci_txt + new_txt + probe_txt, ci_txt + new_txt, ci_txt):
            if len(head + extra) <= 172:
                line = head + extra
                break
    board = {"week": week, "line": line, "kappa": kappa, "n": n, "test": "yes" if test else "no"}
    steps = [{"n": 1, "name": "Read the table + history (Python)", "role": "ACTION"},
             {"n": 2, "name": "New pairs + similar past cases (VPS)", "role": "ACTION"},
             {"n": 3, "name": "Label the replies (Model Gateway, Label function)", "role": "AI",
              "ai_prompt_tokens": _int(input.get("label_pt")), "ai_completion_tokens": _int(input.get("label_ct"))},
             {"n": 4, "name": "Blind prediction from the offer (Model Gateway, Judge function)", "role": "AI",
              "ai_prompt_tokens": _int(input.get("judge_pt")), "ai_completion_tokens": _int(input.get("judge_ct"))},
             {"n": 5, "name": "Store rows, measure agreement and kappa (Python)", "role": "WORKFLOW"}]
    return {"line": line, "kappa": kappa, "kappa_low": f"{ci[0]:.2f}" if ci else "", "kappa_high": f"{ci[1]:.2f}" if ci else "",
            "probe": f"{p_same}/{p_tot}", "n": str(n), "agree": _pct(agree, n), "caught_not": f"{c_not}/{nots}",
            "caught_accept": f"{c_acc}/{accs}", "said_yes": yes_rate, "week": week,
            "board_body_json": json.dumps(board), "steps_json": json.dumps(steps), "is_test": "yes" if test else "no"}
