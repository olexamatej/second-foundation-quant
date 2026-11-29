# mid180_size: how hard to lean into the 180 MW midday overbuy

No game API calls, no SSH, nothing in bot/ changed. Data: VM `rounds/r3/analysis` 2026-11-23..2027-04-15 (144 full
days, cached in `data/mid180_size/r3_*.csv`), `/tmp/sf_lufy/r2_*.csv` (VM r2 analysis), lead180_reverse
`allhours.parquet` (2023-24 archive, 2025-01..2026-10 live forecasts), krejzac spreads for the shape windows,
our gate Ŝ from `shat_final.jsonl` and `shat_full.parquet`.

## Method

- **Live book model** (`lib.py`). This is bot/strategy.py at 9b3d97f:
  q = clip(0.025·Ŝ/0.039 + 2·shape14_h + 20·z_jump·w(h), ±cap), then 0 for 00-05, then 0 when q > 0 at 10-13.
  - Shape uses the bot's calendar window D-N-1..D-2.
  - Jump z = (wind fc D 00 − D-1 23 − 300)/2300.
  - Tilted Ŝ logs are un-tilted.
  - 04-05..04-15 have no Ŝ log, so the Ŝ leg is backed out of the actual fills.
  - The model reproduces actual fills on the jump20 days (03-29..04-04) almost MW for MW (corr 0.82 from 03-08).
- **Increment** = PnL(new book) − PnL(live book). Each book's PnL is Σ_h Q·(y_clean − K·Q) with y_clean = y + K·n_act,
  because the observed spread already carries our fills. This is the same as q·y − K·q·(n_live + q).
  - K = 0.0195; every number was also re-run at K = 0.03.
  - Full fills assumed; no curve re-clear.
- **Crowd assumption:** other teams' positions do not react to our increment. A decay test adds +δ EUR/MWh to the
  09-14 spread, which models the field or leaders removing part of the overbuy.
- **Grid** (`grid.py`, `out_grid.txt`, `out_grid.csv`): 159 shape variants plus 36 solar variants, each at K 0.0195
  and 0.03.
  - Shape variants: c ∈ {2,3,4,6,8} MW/EUR × lookback {7,14,21,28} × hours all | 08-15 (live 2×14 kept outside)
    × symmetric | sell-only (only the selling part of the change) × BUY_OFF on | off.
  - Solar variants (lead180_reverse C2): ±cs MW per GW of solar shape, sign from the trailing L-day solar-shape PnL
    to D-2, cs {5,10,20} × L {14,28,56} × added to the live shape | replacing it × BUY_OFF.
- **Walk-forward** (`wf.py`, `out_wf.txt`): each day picks the config with the best trailing W-day increment
  (W 28/56/84), ending D-2; live is one of the choices.
- **"pre-r3 t"** covers 2023-01..2026-11-22 (hist + r1 + r2). Days without Ŝ get only the tilt as the live book, at
  the 60 MW cap.

## Results (K = 0.0195, EUR/day increment over live; r3 = 144 days)

| config | r3 (t) | ex-top-5 | worst day | r3 halves (t) | months + | r2 (t) | pre-r3 t | 23-24 t | z | K=.03 r3 (t) |
|---|---|---|---|---|---|---|---|---|---|---|
| shape c3 N14 | +982 (2.07) | +401 | −14.9k | +1223 (2.2) / +741 (0.9) | 5/6 | −222 (−1.7) | +0.35 | +1.60 | 1.72 | +810 (1.71) |
| shape c4 N14 | +1714 (1.88) | +634 | −28.8k | 2.1 / 0.8 | 4/6 | −526 (−2.2) | −0.39 | | 1.05 | +1307 (1.43) |
| shape c6 N14 | +2569 (1.50) | +749 | −62.5k | 1.9 / 0.4 | 4/6 | −1114 (−3.0) | −1.50 | | 0.00 | +1561 (0.91) |
| shape c8 N14 | +3030 (1.24) | +629 | −100.2k | 1.6 / 0.2 | 4/6 | −1454 (−3.3) | −2.04 | | −0.56 | +1358 (0.55) |
| A remove BUY_OFF only | +233 (0.63) | −399 | −15.0k | −0.5 / +1.0 | 2/6 | +1183 (2.9) | +2.75 | −0.02 | 2.39 | +229 (0.62) |
| B solar cs5 L56 add | +1930 (2.16) | +835 | −26.6k | +730 (1.2) / +3130 (1.9) | 6/6 | +64 (0.2) | +0.45 | +0.77 | 1.85 | +1771 (1.99) |
| **C = B + remove BUY_OFF** | **+1961 (2.15)** | **+867** | −26.6k | +562 (0.7) / +3361 (2.1) | 5/6 | +1400 (2.0) | **+2.02** | +0.77 | **2.95** | +1803 (1.98), z 2.60 |
| C over A (solar leg alone, no BUY_OFF) | +1729 (1.70) | +492 | −41.4k | 1.1 / 1.4 | 5/6 | +216 (0.5) | +0.62 | +1.01 | 1.64 | +1574 (1.55) |
| E shape c3 + solar cs5 L56 | +2612 (2.23) | +1198 | −37.2k | 2.0 / 1.6 | 6/6 | −196 (−0.6) | +0.31 | +1.12 | 1.80 | +2240 (1.92) |
| F = E, no BUY_OFF | +2660 (2.27) | +1248 | −37.2k | 1.5 / 1.8 | 5/6 | +1156 (1.6) | +1.90 | +0.89 | 2.95 | +2286 (1.95) |
| static solar short cs5 (C1-like) | +2183 (2.45) | +1097 | −26.6k | 2.0 / 1.9 | 6/6 | −324 (−0.8) | −1.00 | −0.99 | 1.03 | |

Months for C (k/day): Nov −3.0, Dec +0.9, Jan +1.1, Feb +4.7, Mar +2.3, Apr (to 04-15) +2.8. Most of the gain comes
in Feb-Apr, when solar is larger.

**Walk-forward size choice fails.** Picking c from {2..8} (N14) on trailing data:
- W28: r3 +1858/d (t 0.93), r3 second half −750
- W56: +2401 (t 1.18), r2 −2.4 t
- W84: +1380 (0.68)

It mostly picks c8, then takes the c8 tail days (worst −100k). WF over the whole shape grid gives r3 −40 / −491 / −882.
WF over solar size cs {0,5,10,20} gives +4.4-4.6k/d at t 1.3-1.8, but worst days of −73k to −145k, and pre-r3 is
negative. No trailing-window size pick beats a fixed small step. The fixed-grid "best" (c3) is therefore an in-sample
pick, and its second-half r3 t is 0.9.

**Other axes:**
- Hours 08-15 only and sell-only do not beat the plain symmetric versions in r3. They look better in r2 only
  because they act like a partial BUY_OFF removal.
- Lookback: N14 is best for the shape tilt in r3, and N21/N28 are weaker.
- For the solar sign, L28 and L56 work; L84 and L112 flip too late at the start of r3 (t 1.5 and 1.0).

**BUY_OFF 10-13 is redundant once there is a midday tilt.**
- Removing it is +233/d in r3 (t 0.6) at live size, and r3 is about equal with and without it at every larger size.
- In r2 removing it is +1.2k/d (t 2.9), which is the other thread's −1.18k/d (t −3.33) seen from the other side.
- It drops only buys, so its job is now done by the solar/shape shorts. Removing it is Tier B (z 2.39).

**Is hist the right benchmark?** Partly.
- For the BUY_OFF removal, yes: it is a static rule, and history is informative for it.
- For the midday short, no. The overbuy exists only at 180 MW (lead180_reverse: midday +0.4..+5 in all earlier
  winters).
  - A static solar short loses before r3 (pre-r3 t −1.0).
  - The adaptive sign is about neutral before r3 (t 0.45 / 0.77). In r3 it has been short every day since about
    2026-12-07.
  - So the solar leg rests on r3-only evidence. The within-r3 checks: all 6 months positive (B), both halves
    positive (t 1.2 / 1.9), and ex-top-5 positive.
  - The pre-r3 numbers only show that the adaptive rule does no harm when the effect is absent.

**Size and impact.**
- Every step up in size raises the mean and lowers t (c3 → c8: t 2.07 → 1.24; cs5 → cs20: t 2.16 → 1.55).
- The worst day grows faster than the mean (c8 −100k, cs20 −145k).
- At K = 0.03, c ≥ 6 is close to zero; cs5 keeps t ≈ 2.
- Midday 09-14 mean net: live −23 MW, C −41 MW. That is the lower end of the leaders' −30..−90 MW.

**Crowd reaction (decay test, C):** +1961 at δ 0, +1687 at δ 2.5, +1412 at δ 5, +862 at δ 10 EUR/MWh. The current
r3 midday excess is 10-19 EUR. If leaders and the field remove about half of it, about +1.1k/d is left. If they
remove all of it, the adaptive sign turns the leg off after about 4-8 weeks (L56), at a cost of about the Nov
−3k/d month.

## Verdicts

| candidate | verdict | why |
|---|---|---|
| bigger shape tilt c3..c8 (any N/hours/side) | KILL | t falls with size, second half of r3 fades (c4+ h2 t ≤ 0.8), r2 negative, WF size pick fails, tail days to −100k |
| WF-chosen size (any family) | KILL | trailing pick chases the biggest size; r3 t ≤ 1.8, pre-r3 ≤ 0 |
| remove BUY_OFF 10-13 alone | PASS_B | z 2.39, same sign (r3 +233, r2 +1183 t 2.9); r3 ex-top-5 −399 |
| solar-adaptive cs5 L56 on top of live (B) | PROMISING | r3 t 2.16, 6/6 months, both halves +, ex5 +835; z 1.85 < 2 (r3-only evidence) |
| **C: solar-adaptive cs5 L56 + remove BUY_OFF** | **PASS_B** (Tier A only at K 0.0195: pre-r3 t 2.02; 1.70 at K 0.03) | z 2.95 / 2.60; hist strength comes from the BUY_OFF leg |

## Recommendation

Keep shape14×2 and jump20. **Add the solar-adaptive tilt +5 MW per GW of (solar fc − day mean)** × sign(trailing
56-day solar-shape PnL, lag 2), and **remove BUY_OFF 10-13**. Do not raise SHAPE_MW_PER_EUR.

Expected value and risk:
- About +1.9k EUR/day (K 0.0195) or +1.8k (K 0.03); ex-top-5 +0.87k.
- About +1.4k/d if the midday edge shrinks by 5 EUR.
- Daily sd about 11k; 46% of days negative; 5% quantile −14.7k; worst r3 day −26.6k (04-05).

This is an order-writing change and needs the user's explicit OK. It is a linear proxy, not a curve re-clear.

## Files

- `build.py` → `data/mid180_size/panel.parquet`
- `lib.py`: book model, PnL, summary
- `grid.py` → `out_grid.txt` and `out_grid.csv`
- `wf.py` → `out_wf.txt`
