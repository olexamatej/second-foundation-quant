# s_c2_reclear: exact curve re-clear of the C2 solar-bias leg (research only, nothing deployed)

Pre-registered (before results): C2_12 = clip(-12·b3·w_h, ±60); C2_8 = clip(-8·b3·w_h, ±60); C2S8 = clip(C2_12 + S8, ±100), with S8 from t_summer_solar.
- b3 = mean over 08–15 UTC of (realised − da_view) solar in GW, averaged over calendar days D-4..D-2.
- w_h = sd_h / max_{08–15} sd, where sd = solar da_view in GW; w_h = 0 if sd_h < 0.3.
- The leg is sized for 180 MW. R2 days (60 MW) use leg/3.
- The leg is a market-order increment over the logged live book, clipped to the cap. It is re-cleared exactly on the released curves with the `rhat_mm_verify` harness, at k 0.02 and 0.028. The OWN self-check reproduces our logged fill in 99.8 % of hours.

Scripts: `c2reclear.py` (legs + re-clear), `score.py`, `placebo.py` (19 circular shifts of 5–59 d, summer only), `spring28.py` (linear proxy, no curves). Outputs are in `out_*.txt`.

## Results, k 0.02 (k 0.028 within ±3 %)
| config | S26 60 MW n148 | S27 180 MW n174 | new60 (08-02..09-30) n51 | z(S26,S27) | S27 months + | placebo (share ≥ real, max t) | Mar28 proxy n18 |
|---|---|---|---|---|---|---|---|
| C2_12 | +535 t1.74 ex5 +79 | +2,514 t2.20 ex5 +903 | +3,419 t1.51 ex5 −488 | 2.79 | 5/6 (Apr −1.3k) | 0.00, +1.34 | +1,210 t0.52 |
| C2_8 | +358 t1.74 ex5 +52 | +1,694 t2.21 ex5 +613 | +2,295 t1.52 ex5 −311 | 2.79 | 5/6 | 0.00, +1.37 | +826 t0.53 |
| C2S8 | +805 t2.62 ex5 +316 | +3,253 t2.59 ex5 +1,598 | +3,050 t1.18 ex5 −1,456 | 3.68 | 5/6 (Jul −1.4k) | 0.00, +0.48 | (S8 off in Mar) |

Worst days, C2_12: S26 07-11 −13.9k; S27 06-01 −48.2k, 04-19 −37.9k, 06-11 −35.3k.
Worst days, C2S8: S27 07-22 −40.7k, 06-01 −38.4k; new60 09-07 −34.8k.

Information only (leg on outside summer):
- C2_12: winter 26/27 +637 t0.97; Oct–Dec 2027 +235 t0.29. Feb–Mar 2028 proxy −165 t−0.14.
- C2S8 with S8 ungated: Oct–Dec 2027 −913 t−0.95. This matches the t_summer_solar result that S8 should stay gated to months 4–9.

## Verdict
- **C2_12: PASS_A on summers.** Δ > 0 in both summers, ex5 > 0 in both, newest-60 mean > 0, placebo 0/19, and both k values agree. Caveats: newest-60 ex5 is −488, and Mar 2028 is not significant.
- C2_8: PASS_A, the same shape at 2/3 the size. Use it if a smaller tail is wanted.
- **C2S8: PASS_A by the strict brief criteria, with the highest z (3.68).** It carries the S8 caveats: S8 alone was HOLD, newest-60 ex5 −1.46k, July 2027 negative. Recommendation: deploy C2_12 first, and add S8 only after the user approves the Tier B S8 route.

## Deployable config (NOT applied)
- `SOLAR_BIAS_GAIN = 12.0` (MW per GW), `SOLAR_BIAS_CAP = 60.0`, year-round. The C2 increment is positive in every window tested except the Feb–Mar 2028 proxy, which is ≈0.
- Per hour h of D: `b3 = mean_{d=D-4..D-2} mean_{h'=8..15} (solar_realised − solar_da_view)[d,h'] / 1000`; `w_h = sd_h/max_{8..15} sd if sd_h ≥ 300 MW else 0` (sd = D's solar da_view); `q += clip(−12·b3·w_h, ±60)`.
- The leg goes in as a separate market-order leg after the book and before the ±180 cap, because that is how the re-clear measured it.
- Rollback: `SOLAR_BIAS_GAIN = 0.0`.
