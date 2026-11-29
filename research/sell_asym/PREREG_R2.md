# sell_asym round 2 pre-registration (written 2026-11-29 ~05:25 UTC, before any PnL number of this grid)

Known before writing (`out_r2_measure.txt`, market data + realised PnL only):
- The sell-day leak does not persist. One-sided SELL days, us minus Els: May-Jun −64.8k/d (t −3.31, 13 d), but
  OOS 07-01..12-11 +45.1k/d (t +2.46, 28 d); full r3 to 12-11 −5.9k/d (t −0.51), i.e. −1.1k per r3 day.
- Daily mean spread skew is within ±0.3 in every era (r3 all +0.09 [−0.12, +0.33]); downside/upside semi-deviation
  0.93–1.09. The fat-tail premise is again not supported in the market distribution.

Round 1 (A1–A10, all KILL) cut/clip/scale the long side with **static** rules on the UNI55 book. Round 2 does not
repeat them. New here: (a) base = master HEAD book (ew5-nel-8-44, α 0.60, ladder 8..44, EWMA bias, extra wind/load
jumps), (b) data to 12-11 (proxy) and curves to 09-21 (re-clear), (c) **adaptive** asymmetry triggers (trailing tail
shape, trailing own side payoff), (d) **convex vs concave** conviction sizing of the day mean, (e) **price** skew of
one ladder side (round 1 only scaled volumes or moved the centre).

Notation: q0 = gate-known master target (day clip(0.641·S + 2·shape14 + 80·z·w), night 40·z), qbar = 24 h mean of q0.
A rule sets f(qbar); every hour gets q' = clip(q0 − (qbar − f(qbar)), ±180). Re-clear feeds q' into the HEAD centre
r̂ + 0.60·q' + extras. All triggers use realised data to D-2 only.

| id | rule | proxy | re-clear |
|---|---|---|---|
| B1 SEMI_L | ρ = down/up semi-dev of daily mean spread over D-91..D-2; ρ > 1.10 and qbar > 0 → 0.5·qbar | yes | yes |
| B2 SEMI_LS | B1, plus ρ < 1/1.10 and qbar < 0 → 0.5·qbar (full tail-asymmetry rule) | yes | yes |
| B3 SIDE | trailing 60 d (D-61..D-2) mean of 24·qbar·ybar over days of the same sign as today's qbar < 0 (≥ 10 such days) → 0.5·qbar | yes | yes |
| B4 CVX15 | \|qbar\| > p67 of \|qbar\| over D-121..D-2 (≥ 30 d) → 1.5·qbar (convex) | yes | yes |
| B5 CCV05 | same trigger → 0.5·qbar (concave twin) | yes | yes |
| B6 LTAIL | qbar > p67 → 0.5·qbar (cut only big long days) | yes | yes |
| B7 STAIL | qbar < −p67 → 0.5·qbar (mirror control of B6) | yes | yes |
| B8 SKB4 | all buy tranche limits −4 EUR, sells unchanged | no (price only) | yes |
| B9 SKS4 | all sell tranche limits +4 EUR (mirror control) | no | yes |
| B10 SKBL4 | B8 only on days with qbar > 0 | no | yes |

Score: increment vs the master book, paired by day. Proxy K 0.0195 and 0.03, eras arch23/24, r1, r2 (HIST), r3
11-23..04-04, 04-05..06-30, OOS 07-01..09-21, OOS 09-22..12-11 (S unavailable after 09-21 → S = 0 there, target is
shape + jump only; flagged). Re-clear k 0.02 (0.0087/0.028 sensitivity) on 04-05..09-21, OOS 07-01..09-21 separate.
Tier A: hist t ≥ 2, live not worse, ex-top-5 > 0. Tier B: z = (t_hist + t_live)/√2 ≥ 2, t_live = re-clear 04-05..09-21.
An asymmetry claim also needs the long-side rule to beat its mirror (B6 vs B7, B8 vs B9). B8–B10 have no history,
so they cannot meet Tier A/B as written; they are diagnostics unless the re-clear is t ≥ 2 on both halves.
