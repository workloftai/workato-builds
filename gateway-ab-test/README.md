# Straight to the model, or through a recipe?

The experiment behind the house rule. See [`DESIGN.md`](./DESIGN.md) for the fairness controls and [`RULES.md`](./RULES.md) for the business rules.

- **A, straight through**: the ticket plus all the rules go to the Model Gateway in one call; the model returns all 7 fields.
- **B, recipe**: a Workato API endpoint; formulas extract the order ID and amount and apply the priority/escalation rules; the gateway is asked only for category, sentiment and the reply.

20 fictional tickets x 3 rounds x 2 paths = 120 calls, interleaved, same model and key. Replies judged blind by a different model.

| | Straight through | Recipe |
|---|---|---|
| Median end to end | 7.0 s | 5.3 s |
| Tokens per ticket (in / out) | 372 / 395 | 173 / 234 |
| All 6 structured fields right | 75% | 77% |
| Blind reply preference | 11 | 44 (2 ties) |

Full numbers in `summary.json`. Limits: one model, 20 tickets, simple rules, an AI judge, and Workato task costs not included.
