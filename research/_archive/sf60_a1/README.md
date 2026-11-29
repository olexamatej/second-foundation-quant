# SF60 A1: leaderboard gap vs top-5 and implied block exposure (read-only, nothing deployed)

Data: `fetch.sh` (GET-only dashboard, no key) → `data/` (git-ignored), live through game day 2025-10-21 (81 settled days at 60 MW since 08-02).
Script: `gap.py` → `out/gap_day.csv`, `out/gap_week.csv`, `out/expo.csv`.

## Verdict: KILL. No consistent pattern, so no rule was built or backtested.

### 1. Gap vs top 5 since 08-02 (top 5 by PnL over that window: aLLMonds 714k, gex 621k, Els 380k, fritézované opice 371k, qs595 349k; **us −16k**)
Weekly gap (mean of top 5 − us), in k€: 08-04 +14 · 08-11 +35 · **08-18 +155** · 08-25 +44 · 09-01 −76 · 09-08 +72 · 09-15 +70 · 09-22 +87 · 09-29 −2 · 10-06 −12 · **10-13 +105** · 10-20 +27 (2 days).
The gap is not steadily widening. It comes in bursts on single days where we lose 30–80k and the leaders are slightly positive:
08-24 (+104), 09-14 (+90), 08-19 (+81), 09-19 (+74), 10-14 (+61), 10-13 (+61), 08-26 (+57). The pattern is the same as leaders60 found for August.

### 2. Implied MW per block (ridge β of daily team PnL on Σspread per block, by month; r² 0.1–0.7, noisy)
- Leaders' implied exposure **flips sign month to month**. 15–18 UTC: long +40..+73 MW in Aug and Sep, short −18..−48 in Oct. 00–05: ~0 in Aug, short in Sep, long +70..+98 in Oct. 19–23: slightly long in Aug, short in Sep and Oct.
  These are regime bets that the betas pick up after the fact, not a stable structure.
- Gap vs block spread: in September, corr(daily gap, Σs block) is +0.47..+0.74 in every block. Leaders were simply more net long than us during a month when spreads were positive. In August and October the correlation is |r| < 0.3.
- **Our per-block PnL (EUR per MW of cap):** the night block 00–05 is negative every month since July (Jul −786, Aug −1628, Sep −376, Oct −1481; Jan–Jun +1164..+2464 except Mar). At 60 MW that is ≈ −211k for 08-02..10-21, while full-buy over the same hours made ≈ +4k.
  08–14 is also negative in Jul, Sep and Oct. 15–18 is the only block positive in every month.
  A night cut is already on the failed list (history), so I did not retest it. This is live-only evidence that the night block keeps bleeding, and that the cause is the model, not the market's direction.

### 3. Rule
None. Every candidate visible here (net-long bias, a 15–18 overweight, a night cut) is either an after-the-fact regime direction (it flips in Oct) or already tested and failed (hbs/lvl in leaders60, night cut).
