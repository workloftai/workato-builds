#!/usr/bin/env python3
"""Blind reply judging: Claude (Anthropic API, a different model family from the one under test) scores each A/B reply
pair, order shuffled, labels hidden. Run inside envq run. Writes results/judge.jsonl + prints a summary."""
import json, os, random, re, subprocess, statistics as st
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "claude-sonnet-5"
tickets = {t["ticket_id"]: t for t in json.load(open(os.path.join(HERE, "tickets.json")))}
rows = [json.loads(l) for l in open(os.path.join(HERE, "results", "raw.jsonl"))]
pairs = {}
for r in rows:
    if r["http"] == 200 and r["parse_ok"]: pairs.setdefault((r["ticket"], r["round"]), {})[r["path"]] = r["fields"].get("reply") or ""
rng = random.Random(42)
SYS = ("You are a strict quality reviewer for customer support replies at a UK outdoor-gear retailer. You will see one ticket "
       "and two draft replies, X and Y. Score each 1-5 on: accuracy (no invented facts, promises or details not in the ticket), "
       "helpfulness (addresses the actual issue, clear next step), tone (polite, calm, British English, appropriate to the "
       "customer's mood). Then pick the one you would send, or tie. Return ONLY JSON: "
       '{"X":{"accuracy":n,"helpfulness":n,"tone":n},"Y":{"accuracy":n,"helpfulness":n,"tone":n},"prefer":"X|Y|tie","why":"one sentence"}')
out = open(os.path.join(HERE, "results", "judge.jsonl"), "w")
agg = {"A": [], "B": []}; prefer = {"A": 0, "B": 0, "tie": 0}
for (tid, rnd), pr in sorted(pairs.items()):
    if "A" not in pr or "B" not in pr: continue
    flip = rng.random() < 0.5
    X, Y = ("B", "A") if flip else ("A", "B")
    t = tickets[tid]
    user = (f"TICKET\nSubject: {t['subject']}\nCustomer: {t['customer']['name']} ({t['customer']['tier']} tier)\n{t['body']}\n\n"
            f"REPLY X\n{pr[X]}\n\nREPLY Y\n{pr[Y]}")
    body = {"model": MODEL, "max_tokens": 4000, "system": SYS, "messages": [{"role": "user", "content": user}]}
    f = os.path.join(HERE, "results", ".jreq.json"); json.dump(body, open(f, "w"))
    r = subprocess.run(["curl", "-s", "https://api.anthropic.com/v1/messages", "-H", "x-api-key: " + os.environ["ANTHROPIC_API_KEY"],
                        "-H", "anthropic-version: 2023-06-01", "-H", "content-type: application/json", "-d", "@" + f],
                       capture_output=True, text=True).stdout
    try:
        txt = "".join(c.get("text", "") for c in json.loads(r)["content"] if c.get("type") == "text"); j = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
    except Exception:
        print("judge error", tid, rnd, r[:300]); continue
    m = {X: j["X"], Y: j["Y"]}
    p = {"X": X, "Y": Y}.get(j.get("prefer"), "tie")
    prefer[p] += 1
    for k in ("A", "B"): agg[k].append(m[k])
    out.write(json.dumps({"ticket": tid, "round": rnd, "X_is": X, "scores": m, "prefer": p, "why": j.get("why")}) + "\n")
    print(tid, rnd, "prefer", p, {k: m[k] for k in ("A", "B")}, flush=True)
summ = {k: {d: st.mean(s[d] for s in v) for d in ("accuracy", "helpfulness", "tone")} for k, v in agg.items() if v}
summ["prefer"] = prefer
json.dump(summ, open(os.path.join(HERE, "results", "judge_summary.json"), "w"), indent=1)
print(json.dumps(summ, indent=1))
