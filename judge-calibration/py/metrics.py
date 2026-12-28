import json
from datetime import date

# Judge calibration, Run step 11, DETERMINISTIC (H01): agreement, Cohen's kappa and the catch rate per answer over the last 60
# judged pairs. CHANGE and REJECT count as NOT; OTHER and unjudged rows are left out. Test runs measure only their own test rows.
# The board line goes up on Mondays only (one line a week); every run still returns the numbers.
WINDOW = 60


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


def _pct(a, b):
    return f"{round(100 * a / b)}%" if b else "n/a"


def main(input):
    test = str(input.get("test") or "").strip().lower() in ("yes", "true", "1")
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
    kappa = "n/a"
    if n:
        po = agree / n
        pe = sum((y.count(L) / n) * (p.count(L) / n) for L in ("ACCEPT", "NOT"))
        kappa = str(round((po - pe) / (1 - pe), 2)) if pe < 1 else "n/a"   # undefined when both sides only ever say one thing
    nots, accs = y.count("NOT"), y.count("ACCEPT")
    c_not = sum(1 for a, b in zip(y, p) if a == "NOT" and b == "NOT")
    c_acc = sum(1 for a, b in zip(y, p) if a == "ACCEPT" and b == "ACCEPT")
    yes_rate = _pct(p.count("ACCEPT"), n)
    iso = today.isocalendar()
    week = f"{iso[0]}-W{iso[1]:02d}"
    line = (f"judge agreed {_pct(agree, n)} on the last {n} calls, caught {c_not} of {nots} nos and {c_acc} of {accs} yeses, "
            f"said yes {yes_rate}, kappa {kappa}") if n else "no judged calls yet"
    post = "yes" if (not test and today.weekday() == 0) else "no"
    board = {"week": week, "line": line, "kappa": kappa, "n": n, "test": "yes" if test else "no"}
    steps = [{"n": 1, "name": "Read the table + history (Python)", "role": "ACTION"},
             {"n": 2, "name": "New pairs + similar past cases (VPS)", "role": "ACTION"},
             {"n": 3, "name": "Label the replies (Model Gateway, Label function)", "role": "AI",
              "ai_prompt_tokens": _int(input.get("label_pt")), "ai_completion_tokens": _int(input.get("label_ct"))},
             {"n": 4, "name": "Blind prediction from the offer (Model Gateway, Judge function)", "role": "AI",
              "ai_prompt_tokens": _int(input.get("judge_pt")), "ai_completion_tokens": _int(input.get("judge_ct"))},
             {"n": 5, "name": "Store rows, measure agreement and kappa (Python)", "role": "WORKFLOW"}]
    return {"line": line, "kappa": kappa, "n": str(n), "agree": _pct(agree, n), "caught_not": f"{c_not}/{nots}",
            "caught_accept": f"{c_acc}/{accs}", "said_yes": yes_rate, "week": week, "post_board": post,
            "board_body_json": json.dumps(board), "steps_json": json.dumps(steps)}
