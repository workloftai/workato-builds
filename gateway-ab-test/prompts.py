# Shared prompt text. No apostrophes (the recipe embeds these in Ruby single-quoted strings).
ROUTE = "alf-builds"   # own direct route, no silent fallback (12 Dec 2026; was demo-by-team)
PARAMS = {"max_tokens": 4000, "reasoning_effort": "low"}
COMMON = (
    "You triage customer support tickets for Kestrel Outdoor, a UK outdoor-gear retailer. "
    "The user message is one ticket as JSON.\n"
    "category: one of billing, shipping, returns, technical, account.\n"
    "sentiment: one of calm, frustrated, angry.\n"
    "reply: a short, polite draft reply to the customer (max about 120 words), British English, "
    "signed Kestrel Outdoor Support. Do not promise refunds or dates you cannot know.\n"
)
RULES_A = (
    "Also work out these fields using exactly these rules:\n"
    "order_id: the first exact match of ORD- followed by 6 digits, searching the subject then the body. Otherwise null. "
    "A number written any other way (for example ORD 204455) does NOT count.\n"
    "refund_amount: the first amount written with a pound sign in the body, as a number (for example 1,180.00 pounds -> 1180.0). "
    "Otherwise null. Dollar amounts do not count.\n"
    "priority: urgent if tier is enterprise AND (sentiment is angry OR category is technical); "
    "else high if sentiment is angry OR tier is enterprise; "
    "else normal if category is billing, shipping or returns OR tier is business; else low.\n"
    "escalate: true if refund_amount is 500 or more OR (tier is enterprise AND sentiment is angry), else false.\n"
)
SYS_A = COMMON + RULES_A + (
    "Return ONLY a JSON object with keys category, sentiment, order_id, refund_amount, priority, escalate, reply. "
    "order_id is a string or null, refund_amount a number or null, escalate true or false. No code fences.")
SYS_B = COMMON + "Return ONLY a JSON object with keys category, sentiment, reply. No code fences."
SYS_A, SYS_B = SYS_A.replace("\n", " ").strip(), SYS_B.replace("\n", " ").strip()
assert "'" not in SYS_A + SYS_B and "\n" not in SYS_A + SYS_B
def user_msg(t):
    """Same compact JSON the recipe builds with Ruby .to_json (key order kept)."""
    import json
    return json.dumps({"ticket_id": t["ticket_id"], "subject": t["subject"], "body": t["body"],
                       "customer_name": t["customer"]["name"], "customer_tier": t["customer"]["tier"]},
                      separators=(",", ":"), ensure_ascii=False)
