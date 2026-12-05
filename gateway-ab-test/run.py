#!/usr/bin/env python3
"""Run the A/B test. Usage (inside envq run): python3 run.py [--runs 3] [--only T01,T02] [--out results/raw.jsonl]
A = straight to the Model Gateway (one call, all fields). B = API Platform -> recipe (gateway for judgement, Python for rules).
Interleaved A,B per ticket per round. Every call is appended to the JSONL log with timings, usage and raw output."""
import argparse, json, os, re, subprocess, time, datetime
import prompts
HERE = os.path.dirname(os.path.abspath(__file__))
GW = os.environ["WORKATO_GW_URL"].rstrip("/") + "/chat/completions"
GWKEY = os.environ["WORKATO_GW_KEY_RECIPE"]
API = os.environ["WORKATO_APIM_BASE"].rstrip("/") + "/triage-ab-test-v1/triage"
APIKEY = open(os.path.join(HERE, ".api_key")).read().strip()

def post(url, headers, body, timeout=120):
    f = os.path.join(HERE, "results", ".req.json"); json.dump(body, open(f, "w"), ensure_ascii=False)
    cmd = ["curl", "-s", "-m", str(timeout), "-X", "POST", url, "-H", "Content-Type: application/json", "-d", "@" + f,
           "-w", "\n%{http_code} %{time_total}"]
    for h in headers: cmd += ["-H", h]
    t0 = time.perf_counter(); r = subprocess.run(cmd, capture_output=True, text=True); wall = time.perf_counter() - t0
    out, _, tail = r.stdout.rpartition("\n")
    code, ttotal = (tail.split() + ["0", "0"])[:2]
    return int(code), wall, float(ttotal), out

def parse_json(s):
    m = re.search(r"\{.*\}", s or "", re.S)
    try: return json.loads(m.group(0)) if m else None
    except Exception: return None

def run_a(t):
    body = {"model": prompts.ROUTE, **prompts.PARAMS,
            "messages": [{"role": "system", "content": prompts.SYS_A}, {"role": "user", "content": prompts.user_msg(t)}]}
    code, wall, curl_t, out = post(GW, ["Authorization: Bearer " + GWKEY], body)
    g = parse_json(out) or {}
    u = g.get("usage") or {}
    content = ((g.get("choices") or [{}])[0].get("message") or {}).get("content", "")
    ai = parse_json(content)
    return {"http": code, "wall_s": wall, "curl_s": curl_t, "model": g.get("model"),
            "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
            "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "gateway_latency_ms": (g.get("extra_fields") or {}).get("latency"),
            "parse_ok": ai is not None, "fields": ai or {}, "raw": content if ai is None else None,
            "error": None if code == 200 else out[:500]}

def run_b(t):
    body = {"ticket_id": t["ticket_id"], "subject": t["subject"], "body": t["body"],
            "customer_name": t["customer"]["name"], "customer_tier": t["customer"]["tier"]}
    code, wall, curl_t, out = post(API, ["API-TOKEN: " + APIKEY], body)
    r = parse_json(out) or {}
    num = lambda v: (int(v) if str(v).isdigit() else None)
    amt = r.get("refund_amount")
    fields = {"category": r.get("category"), "sentiment": r.get("sentiment"), "order_id": r.get("order_id") or None,
              "refund_amount": float(amt) if amt not in (None, "") else None, "priority": r.get("priority"),
              "escalate": {"true": True, "false": False}.get(r.get("escalate")), "reply": r.get("reply")}
    return {"http": code, "wall_s": wall, "curl_s": curl_t, "model": r.get("model"),
            "prompt_tokens": num(r.get("prompt_tokens")), "completion_tokens": num(r.get("completion_tokens")),
            "reasoning_tokens": num(r.get("reasoning_tokens")), "gateway_latency_ms": num(r.get("gateway_latency_ms")),
            "parse_ok": r.get("parse_ok") == "true", "fields": fields, "error": None if code == 200 else out[:500]}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--runs", type=int, default=3); ap.add_argument("--only", default="")
    ap.add_argument("--out", default="results/raw.jsonl"); a = ap.parse_args()
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    tickets = json.load(open(os.path.join(HERE, "tickets.json")))
    if a.only: tickets = [t for t in tickets if t["ticket_id"] in a.only.split(",")]
    log = open(os.path.join(HERE, a.out), "a")
    for rnd in range(1, a.runs + 1):
        for i, t in enumerate(tickets):
            order = ("A", "B") if (i + rnd) % 2 == 0 else ("B", "A")   # alternate who goes first
            for p in order:
                res = (run_a if p == "A" else run_b)(t)
                rec = {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "round": rnd, "ticket": t["ticket_id"], "path": p, **res}
                log.write(json.dumps(rec, ensure_ascii=False) + "\n"); log.flush()
                print(rnd, t["ticket_id"], p, res["http"], f"{res['wall_s']:.2f}s", res["prompt_tokens"], res["completion_tokens"],
                      "parse" if res["parse_ok"] else "NOPARSE", (res["error"] or "")[:120], flush=True)
