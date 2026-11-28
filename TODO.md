# TODO

## Kickoff: ask the organisers
Write each answer into the adapter (`score()`, `selfcheck()`) as soon as it arrives.

- [ ] Clearing rule: uniform price or pay-as-bid?
- [ ] Units: MW or MWh, and is a 15-min volume divided by 4?
- [ ] Fees: per MWh, per order, or none?
- [ ] Negative prices: possible, and how are they settled?
- [ ] Intraday: can we trade it, or only day-ahead?
- [ ] Score: total PnL, a risk-adjusted form, or a rank? Is live PnL cumulative across rounds?
- [ ] Data: real, live or synthetic? Verify in `sf-discover` too; never assume.
- [ ] Constraints: position caps (soft penalty or hard), latency, runtime, RAM, allowed imports?
- [ ] Private test: exact split boundaries, number of submissions and rounds?
- [ ] Submission: exact command or UI, file format, deadline?
