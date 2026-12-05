import json, re, hashlib
from tickets_src import C, T
def order_id(s, b):
    m = re.search(r"ORD-\d{6}", s) or re.search(r"ORD-\d{6}", b); return m.group(0) if m else None
def amount(b):
    m = re.search(r"£([\d,]+(?:\.\d+)?)", b); return float(m.group(1).replace(",", "")) if m else None
def priority(tier, cat, sen):
    if tier == "enterprise" and (sen == "angry" or cat == "technical"): return "urgent"
    if sen == "angry" or tier == "enterprise": return "high"
    if cat in ("billing", "shipping", "returns") or tier == "business": return "normal"
    return "low"
def escalate(amt, tier, sen): return bool((amt is not None and amt >= 500) or (tier == "enterprise" and sen == "angry"))
tickets, key = [], {}
for tid, cid, subj, body, cat, sen in T:
    name, tier = C[cid]
    tickets.append({"ticket_id": tid, "subject": subj, "body": body, "customer": {"name": name, "tier": tier}})
    amt = amount(body)
    key[tid] = {"category": cat, "sentiment": sen, "order_id": order_id(subj, body), "refund_amount": amt,
                "priority": priority(tier, cat, sen), "escalate": escalate(amt, tier, sen)}
json.dump(tickets, open("tickets.json", "w"), indent=1); json.dump(key, open("answer_key.json", "w"), indent=1)
for f in ("tickets.json", "answer_key.json", "RULES.md"):
    print(hashlib.sha256(open(f, "rb").read()).hexdigest(), f)
