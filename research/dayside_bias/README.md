# dayside_bias: structural level bias left in (spread − Ŝ)

This is read-only research. It makes no API calls and changes nothing in bot/ or live.

## Pre-registration (written before any result was computed)

**Object.** The residual is r = spread − Ŝ for each hour. Ŝ is the full live-equivalent signal.
- History (2023-07..2024-12): `runs/research/sizing/v2rb/rec_*.parquet` s_hat. This is v2rb and already includes drift K 0.5, cap 15.
- Live (2025-01-10..2026-07-16): sf_shadow `Panel.S(day)` = on (v2r incl. lag-1) + drift + thermal.
- Lag-1 and drift stay ON. Nothing here flips them.

**Diagnostics (descriptive only).** The day-level mean residual over hours 06–23, broken down:
- by year (2023H2, 2024, 2025, 2026)
- by month-of-year, hour, weekday
- by d̂ quintile (gate-known DA forecast). Realised DA is not gate-known.
- by netload quintile (4-provider consensus load − wind − solar)

Every breakdown is run per year, and we report sign stability across years.

**Candidate overlays (5, all pre-declared).** Each is Ŝ' = Ŝ + tilt, with the tilt the same for every hour of a bin.
- **Training rows:** residuals of complete days in [D−366, D−2]. History and live are pooled. All of these hours end before the gate D−1 12:00, and the code asserts it.
- **Defaults:** below 60 training days the tilt is 0. Every tilt is clipped to ±5 €/MWh.
- **Books:** night 00–05 is off, as live. Books come from `bot/strategy_v2rs.ladder` at cap 60, 10 orders/side, with the same ref (d̂ + shift/bias) as the base.

| name | tilt |
|---|---|
| B0 const | mean r over the training window |
| B1 dhat3 | mean r within the d̂ tercile of hour h. Tercile cut points come from the training window. |
| B2 nl3 | same, with netload terciles |
| B3 hour4 | mean r within the hour block of h (06–08, 09–15, 16–19, 20–23) |
| B4 short2 | fixed −2 €/MWh. Tests the "structural short" (EQF) hypothesis with no estimation. |

**Evaluation.** Paired daily Δ = variant − base, in €/day, K = 0.0195.
- **History:** 550 days on the leaders60/sf_mayjun hist.py engine (DA-curve re-clear, realised − K·net, 60 MW). A fixed-price proxy is also reported: tranches fill against the actual DA with no impact, and PnL = net·spread − K·net².
- **Live:** the sf_mayjun cf.py re-clear on released DA curves, 2025-01-10..2026-07-16, at 60 MW/10. Our live orders are removed:
  - pnl.jsonl tranches where available;
  - otherwise our krejzac net is removed as a price-insensitive order.

**What we report.** Mean Δ, t, mean without the top-5 Δ days, months +/−, t per half (each period split in two), and per-year means.

**Pass rule** (memory: sf-pass-tiers):
- **Tier A:** t_hist ≥ 2, live not worse, ex-top-5 > 0.
- **Tier B:** same sign on hist and live, z = (t_hist + t_live)/√2 ≥ 2, and no half with t < −1.

Anything else fails. No knob is tuned after we see results. If a candidate fails, at most one fix variant may be declared below with its reason, and it is labelled post hoc.

## Results (computed after the pre-registration above)

Scripts: `build.py` → `data/dayside_bias/panel.parquet`; `diag.py` → `out_diag.txt`; `eval.py` + `report.py` → `out_eval.txt`; `posthoc.py` (labelled post hoc).
Coverage: 550 history days (2023-07-01..2024-12-31) and 553 live days (2025-01-10..2026-07-16). On 343 live days our pnl.jsonl orders were removed; on the rest, our krejzac net was removed.
Base: +11.5k €/d on history re-clear (fixed-price +11.9k) and +6.5k €/d on live re-clear.

**Verdict: KILL all five, and the post-hoc mirror too.** The Ŝ level is already about optimal. Drift + lag-1 leave no residual level bias that is stable across years.

### Diagnostics (`out_diag.txt`)

**Day-level mean residual over hours 06–23, by year.** None of these is significant.

| year | mean r (€/MWh) | t |
|---|---|---|
| 2023 | +1.10 | +0.45 |
| 2024 | +0.24 | +0.11 |
| 2025 | −1.51 | −0.68 |
| 2026 | −0.76 | −0.21 |

**Persistence.** Day AR1 of r is +0.14 on history and −0.01 on live. The 30-day rolling mean has sd ≈ 6–7 €/MWh. It is noise around zero, not a slow level.

**Breakdowns.** No month, weekday, d̂ quintile or netload quintile cell has the same sign in all years with |t| ≥ 2.
- **Month.** No month has a significant sign in more than one year.
- **Weekday.** Only Wednesday is 3/4 positive, and its t is ≤ 1.1.
- **d̂ and netload quintile 4.** Both are negative in 4/4 years, but t is only −0.4..−1.8. Quintiles 5 and 1 flip sign.
- **Hour block 06–08.** Positive on history (+3.6, +2.3) and strongly negative on live (−5.8 t −2.5 in 2025, −12.3 t −3.1 in 2026). This is a regime break, not a structural bias.
- **Hour block 20–23.** Positive 4/4 years, but only +0.4..+2.7 with t ≤ 1.

### Overlays (`out_eval.txt`)

Paired Δ in €/d, K 0.0195, cap 60.

| variant | hist rc Δ (t) [ex5] | hist fp Δ (t) | live rc Δ (t) [ex5] | z | worst half t | verdict |
|---|---|---|---|---|---|---|
| B0 const | −11 (−0.09) [−149] | −34 (−0.26) | −245 (−1.78) [−365] | −1.32 | −1.76 | FAIL |
| B1 dhat3 | −107 (−0.79) [−216] | −113 (−0.83) | −206 (−1.11) [−371] | −1.35 | −1.40 | FAIL |
| B2 nl3 | −31 (−0.22) [−189] | −47 (−0.34) | −415 (−2.33) [−555] | −1.80 | −2.49 | FAIL |
| B3 hour4 | −51 (−0.35) [−200] | −68 (−0.45) | −327 (−2.01) [−447] | −1.67 | −1.84 | FAIL |
| B4 short2 | −380 (−2.01) [−543] | −347 (−1.85) | −210 (−1.09) [−359] | −2.19 | −1.52 | FAIL (harmful) |

Walk-forward tilts are small: mean +0.5 on history and −0.4..−0.7 on live, sd 1–2.5. Even so, all four estimated tilts lose on live, and none gains on history. A trailing residual mean does not predict the next day's residual.

### Post hoc (declared after the table above): mirror long tilt +1/+2/+3

| tilt | hist rc Δ (t) | live rc Δ (t) [ex5] | live half t | z |
|---|---|---|---|---|
| +1 | +84 (+0.81) | +24 (+0.22) [−76] | −1.56 / +1.59 | 0.73 |
| +2 | +198 (+0.99) | −76 (−0.37) [−252] | −1.92 / +1.22 | 0.44 |
| +3 | +303 (+1.03) | −149 (−0.49) [−397] | −2.10 / +1.28 | 0.38 |

**FAIL.** A constant shift in either direction does not beat the base. The PnL-vs-shift curve peaks near 0 on live and only weakly above 0 on history.

**Takeaway for the trend-day gap.** EQF's net-short stance is not an unconditional level bias we could harvest by tilting Ŝ. A static −2 short costs about 380 €/d on history and 210 €/d on live. Whatever the leaders do, it is conditional day-direction or size, not a level prior.
