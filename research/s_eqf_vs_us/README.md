# s_eqf_vs_us — EQF / 2Good / Meow vs us (research only, no deploy)

Scripts: `a_books.py` (Q1 to Q3, output in `a_books_out.txt`, `books_rolling.csv`, `T_all.csv`) and `b_risk.py` (Q4, exact curve re-clear of our logged book, output in `risk_reclear.csv`).
Team-days: 402 (R3 2026-11-23..2027-09-18 plus 2028-01-15..04-25). Oct to Jan 14 has no team data.

## 1. Block books (|q|≤180, rolling 20 d, block-mean MW)
The fit is noisy. On our own book, fitted vs actual block MW correlate 0.78 midday, but only 0.3–0.4 in the other blocks and −0.26 at night (MAE 53 MW). Treat everything outside midday as a rough sign only.
- **EQF**: in spring 2027 it held a stable morning long (06–07 +180), midday short (−40..−137), evening long and late-evening short (−180). Its midday sign flipped to long in Jun–Sep 2027 (+50..+141). In 2028 the book is again midday short (−15..−105), evening long (+100..+160) and night short (−50..−180), which is a surplus-day / negative-spread book.
- **2Good**: since 2028-02 it holds a persistent evening long (+170..+180), most of the time a night long, and since 03-24 a midday long (+50..+133). The evening long is its signature (R3a evening was +40..+170 too).
- **Meow**: 2027 summer midday long (+35..+106), late-evening short. In 2028 it switches a lot.
- **us**: actual midday went from −60 (Jan) to +85 (late Mar/early Apr), then −28 (04-23). Since 03-14 the fitted evening is long, the same side as 2Good.

## 2. Where each team loses (k€/d; d = us − EQF)
| split | us | EQF | 2Good | d |
|---|---|---|---|---|
| R3a (300 d) | 2.9 | 8.3 | −2.7 | −5.4 |
| 2028 (102 d) | 1.4 | −1.0 | 19.0 | +2.3 |
| spread q1 (most negative) | −18.1 | +21.6 | −31.6 | **−39.8** |
| spread q5 (most positive) | +20.6 | −10.9 | +34.0 | **+31.4** |
| wind w>> (surplus) | −4.2 | +23.5 | −11.9 | −27.7 |
| wind w<< (shortfall) | +15.7 | −15.2 | +44.9 | +30.9 |
| summer 2027 solar sol>> (surplus) | −3.4 | +6.9 | | −10.3 |
| summer 2027 solar sol<< | +12.3 | +26.1 | | −13.9 |

- By month, EQF beat us mainly in summer 2027: Jun −36, Aug −25, Apr −11 k€/d. We won May, Sep, Jan-28 and Mar-28. We lost in Apr-28 (−20.7).
- The EQF gap is a single factor, the sign of the day's spread. We are long-biased (we earn when spreads are positive), and EQF is short-biased.
- Implied block gap (books fitted on the prior 20 days): we beat EQF midday (+3.5 / +5.7 k/d). The R3a loss is spread thin over night, morning and late evening.
- Biggest gap days are 2028-03-13 (−375k), 03-25 (+342k), 03-12 (−276k), 2027-03-30 (−268k) and 03-10 (−248k). The top 12 days are 13 % of the total |gap|. Every large negative day is a strongly negative-spread surplus day (wind +2.5..+5.5 GW).

## 3. Predicting EQF / 2Good daily direction (walk-forward, expanding logistic, refit daily, lag ≥2 features only)
Features: own pnl D−2, D−3 and 5-day mean; mean spread, midday spread, solar, wind and load errors at D−2; our pnl at D−2.
| team | n | hit | base | z |
|---|---|---|---|---|
| EQF | 334 | 0.464 | 0.527 | −2.3 |
| 2Good | 334 | 0.587 | 0.638 | −1.9 |
| Meow | 334 | 0.518 | 0.560 | −1.5 |
| us | 334 | 0.491 | 0.536 | −1.7 |

All lag-2 correlations are |r| ≤ 0.13. **KILL**: no gate-legal predictability. Their direction is driven by the same-day error, which nobody can know at the gate.

## 4. Risk and variance reduction
Daily sd in 2028: us 101k, EQF 72k, 2Good 105k; corr(us, EQF) 0.23. Midday (08–15) carries 61 % of our 2028 variance and 46 % in Q4-27, with a mean of only +0.4k/d in 2028.

Curve re-clear of our logged book (sanity: re-cleared base vs actual, corr 1.00, mean 6942 vs 6946). Configs were set before the results: MID90 (08–15 one-sided ≤ cap/2), MIDx0.5, ALL90. Δ is against base, k=0 (k=0.02 in brackets).
| window | cfg | Δ€/d | t | sd Δ% | Sharpe base→cfg |
|---|---|---|---|---|---|
| summer26 60 MW | MID90 (=30 MW) | −1655 (−1548) | −1.7 | −31 | 0.115→0.099 |
| summer27 180 MW | MID90 | −260 (+22) | −0.2 | −32 | 0.100→0.139 |
| summer27 | MIDx0.5 | −296 (+18) | −0.2 | −37 | 0.100→0.150 |
| summer27 | ALL90 | −1620 | −1.0 | −42 | 0.100→0.114 |
| Q4-27 180 MW | MID90 | −5229 (−4634) | −1.5 | −22 | 0.298→0.304 |

**Verdict: no midday cap.** It is nearly free in summer 2027 (sd −32 %, mean ±0). It costs 1.6k/d in summer 2026 (t −1.7) and 5k/d in Q4-27, so it does not pass Tier A. As a Tier B tweak its z is negative.

Strategic arithmetic over 180 summer days at equal mean: P(beat EQF) is 0.50 whether our sd is 100k or 70k. Variance reduction helps only once we lead in mean. At +2k/d it moves P from 0.60 to 0.62, and at −2k/d it moves P from 0.40 to 0.38, which makes it worse. The final gap sd is about 1.2–1.5M, which dwarfs the current tie. Meanwhile 2Good runs +19k/d in 2028 and is the real threat, and its book is evening-long like ours.

## Caveats
- The logged books are the then-live books, not today's strategy.
- Summer 2026 is R2: there the cap is 30 MW, so MID90 equals MIDx0.5.
- The block-book fit is unreliable outside midday.
- 2Good has zero-PnL days (May–Jun 2027 inactive), which inflates its base rate.
