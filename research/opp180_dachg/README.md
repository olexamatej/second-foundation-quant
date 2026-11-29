# opp180_dachg: fresh-data out-of-sample re-check of four earlier edge candidates

Research only. GET-only VM API, no game API, no SSH, `bot/` untouched. Any live change needs the user's explicit OK.

Run: `.venv/bin/python -I research/opp180_dachg/fetch.py` (VM `rounds/r3/analysis`, one request per month, into
`data/opp180_dachg/`), then `.venv/bin/python -I research/opp180_dachg/evaluate.py` (writes `out_evaluate.txt`).

## Data (cutoff actually used: 2027-06-30 settled)

- krejzac mirror `data/krejzac/days` 2025-01-01..2027-06-28, complete days only: spread, DA, residual driver, our net.
- VM r3 analysis 2026-11-23..2027-06-30, all 24 h settled each day. It overrides krejzac on r3 (overlap 5232 h:
  spread diff 0, residual 1e-6, net 4e-7) and adds 06-29/06-30 and the solar provider forecasts. Pre-r3 solar comes
  from `data/lead180_reverse/allhours.parquet`.
- r3 = 220 days. **OOS = 2027-05-02..06-30 (60 days).** All four candidates were picked on data that ended
  04-13..05-01.

## Method

- **Base = our actual filled net per product (VM `team.net_energy_mwh`).** The live Ŝ log is not local after 04-04, so
  this is the honest "live book". It is the book that actually traded: jump 60/30 in early June, 80/40 later, BUY_OFF
  removed, and so on.
- **Increment:** `q1 = clip(n + dq, ±180)`, `inc = Σ_h q1(yc − K q1) − n(yc − K n)`, where `yc = y + K n` (our own
  impact removed). K is 0.0195, with 0.03 also reported. This is a linear proxy: it assumes no crowd reaction and no
  curve re-clear.
- **Candidate definitions are unchanged from their sources:**
  - a: 15·clip(ΔmeanDA / sd60) on all 24 h.
  - b: 2·res14 with the own-PnL L56 gate, hours 06-23.
  - c: 5 MW/GW solar shape × sign(trailing 56 XS), hours 06-23.
  - d: 10 MW/GW × sign(trailing 28 XS) on all 24 h; d2 is the same rule on 06-23 only.
- **Gate legality:** realised data ends at D-2. The D-1 DA is known at the D gate. Solar is the gate provider mean.
- **Tiers:** z = (t_hist + t_live)/√2. t_hist is the value the source README reports. t_live is the full r3 to 06-30
  over the actual net.

## Results (K 0.0195; EUR/day increment, t in brackets)

| candidate | r3 full (220 d) | r3 before OOS | **OOS May-Jun (60 d)** | OOS ex-top-5 | OOS worst | May / Jun | t_hist | z | tier |
|---|---|---|---|---|---|---|---|---|---|
| a chg_d M15 | +1499 (1.95) | +2013 (2.18) | **+129 (0.09)** | −1659 | −31.3k | +2.3k / −2.0k | 1.5 | 2.44 | B on paper |
| b res14 c2 L56 | +2216 (**4.26**) | +1998 (3.25) | **+2795 (2.86)** | **+1307** | −7.9k | +2.4k / +3.2k | −0.9 | — | fail (sign) |
| c solar cs5 L56 | +1133 (1.04) | +2069 (2.04) | **−1361 (−0.46)** | −5653 | −50.2k | −2.1k / −0.6k | 0.45 | 1.05 | fail |
| d SOLAD10 | +3960 (1.91) | +4952 (2.59) | **+1317 (0.23)** | −6274 | −86.1k | +13.2k / −10.6k | 0.4 | 1.63 | fail |
| d2 SOLAD10 06-23 | +3379 (1.57) | +4796 (2.39) | −401 (−0.07) | −8815 | −93.8k | +13.3k / −14.1k | 0.4 | 1.39 | fail |

- **K 0.03:** b gives OOS +2753 (t 2.82) and r3 +2166 (4.17). a gives OOS +98 (0.07); c −1611; d +312.
- **r2 check (same code, over our 60 MW net, clip 180):** a +544 (1.24), b −5 (−0.04), c +763 (1.29), d +773 (0.67).
  The b result matches mid180_mech (r2 0.0).
- **r3 months (k/day):**

  | candidate | Nov | Dec | Jan | Feb | Mar | Apr | May | Jun |
  |---|---|---|---|---|---|---|---|---|
  | b | 0 (gate off) | +2.5 | +0.9 | +3.8 | +2.7 | +0.7 | +2.4 | +3.2 |
  | a | +8.2 | +0.4 | +0.8 | +4.5 | +1.9 | +1.2 | +2.2 | −2.0 |

  b is positive in every month after the gate turned on.

### Why the regime matters

- The 09-14 shape flipped from −10.1 EUR/MWh (r3 before OOS) to **+12.8** in the OOS window (May +19.7, Jun +6.0).
  The midday residual moved from −2.8 to +2.5.
- The solar sign rules (c, d) were short midday going in and flipped late, so they took the May/June swing:
  - The L56 sign was +1 on 37 of the 60 OOS days.
  - d won +13k/day in May and gave −11k/day back in June, with a −86k worst day.
- res14 follows only the residual part of the shape, and its gate stayed on all 60 days. It earned in both months.
- chg_d's signal has decayed. corr(signal, day-mean spread) was +0.18 before OOS and is +0.02 in OOS. Together with
  e180's own fresh window (03-03..04-29: +0.8k, t 0.5), that makes 117 post-selection days near zero.

## Verdicts

| candidate | verdict |
|---|---|
| a chg_d M15 | **DOWNGRADE → do not add.** Formal Tier B still holds on the full r3 (z 2.44), but both post-selection windows are ≈ 0 (t 0.5, then 0.09), OOS ex5 is negative, and the signal correlation has gone. |
| b res14 c2 L56 | **Best candidate, true OOS pass:** +2.8k/day, t 2.86, both months positive, ex5 +1.3k, worst −7.9k, holds at K 0.03. Full r3 t 4.26. It still fails Tier A/B only because of the no-crowd history (archive t −0.9, r2 t −0.0). The gate makes it about neutral there. Classed **PROMISING+, deploy-worthy as a small tweak if the user accepts r3-only plus forward evidence.** |
| c solar cs5 L56 | **KILL.** OOS −1.4k (t −0.46), both months negative, z 1.05. |
| d SOLAD10 | **KILL.** OOS +1.3k (t 0.23) on a +13k/−11k month split, worst day −86k, z 1.63. It is unhedgeable solar-error variance. |

**If b is adopted, it needs the user's explicit OK** because it writes orders.
- Add `2 MW per EUR × res14_h` to the hour tilt for 06-23. res14_h is the mean over the 14 rows ending D-2 of
  (residual_h − day mean residual).
- Residual = spread − (wind + solar + load + thermal implied spreads). That is the dashboard driver split, and it can be
  rebuilt from the released forecast-error data up to D-2.
- The rule is on only when the trailing 56-row mean of Σ_h res14_h·DV_h, ending D-2, is above 0.
- Rollback: c = 0.
- It is a linear proxy: no curve re-clear and no crowd reaction. The b+c and a+b+c stacks are not better OOS (+1.5k and
  +1.6k at t ≈ 0.5), so b should go alone.
