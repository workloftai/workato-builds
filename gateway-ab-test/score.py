#!/usr/bin/env python3
"""Score results/raw.jsonl against answer_key.json. Writes results/summary.json + prints a table."""
import json, os, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
PRICE_IN, PRICE_OUT = 0.25, 2.00   # USD per 1M tokens, gpt-5-mini list price (reasoning tokens bill as output)
KEY = json.load(open(os.path.join(HERE, "answer_key.json")))
FIELDS = ["category", "sentiment", "order_id", "refund_amount", "priority", "escalate"]
rows = [json.loads(l) for l in open(os.path.join(HERE, "results", "raw.jsonl"))]

def norm(f, v):
    if v in ("", None): return None
    if f == "refund_amount":
        try: return round(float(v), 2)
        except Exception: return "bad:" + str(v)
    if f == "escalate": return v if isinstance(v, bool) else {"true": True, "false": False}.get(str(v).lower(), "bad")
    return str(v).strip().lower() if f != "order_id" else str(v).strip()

def pct(xs, p):
    xs = sorted(xs); k = (len(xs) - 1) * p; i = int(k)
    return xs[i] + (xs[min(i + 1, len(xs) - 1)] - xs[i]) * (k - i)

out = {}
for p in ("A", "B"):
    R = [r for r in rows if r["path"] == p]
    ok = [r for r in R if r["http"] == 200 and r["parse_ok"]]
    wall = [r["wall_s"] for r in ok]; gw = [r["gateway_latency_ms"] / 1000 for r in ok if r.get("gateway_latency_ms")]
    tin = [r["prompt_tokens"] for r in ok]; tout = [r["completion_tokens"] for r in ok]; treas = [r["reasoning_tokens"] or 0 for r in ok]
    cost = [(a * PRICE_IN + b * PRICE_OUT) / 1e6 for a, b in zip(tin, tout)]
    acc = {}; misses = []
    for f in FIELDS:
        good = 0
        for r in ok:
            exp, got = norm(f, KEY[r["ticket"]][f]), norm(f, r["fields"].get(f))
            if exp == got: good += 1
            else: misses.append({"ticket": r["ticket"], "round": r["round"], "field": f, "expected": exp, "got": got})
        acc[f] = good / len(ok) if ok else 0
    det = ["order_id", "refund_amount", "priority", "escalate"]
    all_right = sum(all(norm(f, KEY[r["ticket"]][f]) == norm(f, r["fields"].get(f)) for f in FIELDS) for r in ok)
    out[p] = {"calls": len(R), "ok": len(ok), "errors": len(R) - len(ok),
              "wall_median_s": st.median(wall), "wall_p90_s": pct(wall, .9), "wall_mean_s": st.mean(wall),
              "gateway_median_s": st.median(gw) if gw else None,
              "tokens_in_mean": st.mean(tin), "tokens_out_mean": st.mean(tout), "reasoning_mean": st.mean(treas),
              "cost_per_ticket_usd": st.mean(cost), "cost_per_10k_tickets_usd": st.mean(cost) * 10000,
              "field_accuracy": acc, "tickets_all_fields_right": all_right / len(ok),
              "deterministic_field_accuracy": st.mean(acc[f] for f in det), "misses": misses}
json.dump(out, open(os.path.join(HERE, "results", "summary.json"), "w"), indent=1)
for p, s in out.items():
    print(f"\n== {p} ({'straight through' if p == 'A' else 'recipe'}) calls {s['calls']} ok {s['ok']}")
    print(f"speed: median {s['wall_median_s']:.2f}s  p90 {s['wall_p90_s']:.2f}s  gateway median {s['gateway_median_s']:.2f}s")
    print(f"tokens: in {s['tokens_in_mean']:.0f}  out {s['tokens_out_mean']:.0f} (reasoning {s['reasoning_mean']:.0f})  "
          f"cost/ticket ${s['cost_per_ticket_usd']:.6f}  per 10k ${s['cost_per_10k_tickets_usd']:.2f}")
    print("accuracy:", {k: f"{v:.0%}" for k, v in s["field_accuracy"].items()}, f"all-6-right {s['tickets_all_fields_right']:.0%}")
    for m in s["misses"]: print("   miss", m)
