# Business rules (identical for both paths)

Inputs per ticket: ticket_id, subject, body, customer {name, tier: free|business|enterprise}.

Judgement fields (need an LLM in both paths):
- category: one of billing, shipping, returns, technical, account
- sentiment: one of calm, frustrated, angry
- reply: a short, polite draft reply to the customer (max ~120 words), British English

Deterministic fields:
- order_id: the first exact match of `ORD-` followed by 6 digits, searching the subject then the body. Otherwise null. (A number written any other way, e.g. "ORD 204455", does NOT count.)
- refund_amount: the first amount written with a £ sign in the body, as a number (e.g. "£1,180.00" -> 1180.0). Otherwise null. ($ amounts do not count.)
- priority:
  - urgent if tier = enterprise AND (sentiment = angry OR category = technical)
  - else high if sentiment = angry OR tier = enterprise
  - else normal if category in (billing, shipping, returns) OR tier = business
  - else low
- escalate: true if refund_amount >= 500 OR (tier = enterprise AND sentiment = angry), else false
