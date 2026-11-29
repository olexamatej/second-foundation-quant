# runaway_hour_prof: hourly position profiles of EQF and Meow (verdict: KILL)

Data: `data/lead180_runaway/` (Lufy VM API only). Window 2026-11-23..2027-09-18. pre = ..2027-05-24 (183 d), run = 2027-05-25.. (117 d).
Method (lead180_reverse): y_d = Σ_h q_dh·s_dh with q_dh = Σ_k β_k f_k(d,h); ridge on standardised X (λ=0.01·n),
5 contiguous folds inside each window, out-of-sample R² of day PnL. Scripts: `fit.py` (out_fit.txt/csv), `fit2.py` (out_fit2.txt), `cand.py` (out_cand.txt).

## OOS R² of day PnL (EQF / Meow)
| feature set | EQF pre | EQF run | Meow pre | Meow run |
|---|---:|---:|---:|---:|
| fixed hour profile (24 dummies, λ 1.0) | -0.01 | 0.11 | -0.09 | 0.22 |
| 5-block profile | -0.04 | 0.11 | -0.11 | 0.17 |
| night vs day | -0.03 | 0.05 | -0.12 | 0.18 |
| wind level+shape | -0.05 | 0.04 | -0.09 | -0.03 |
| solar level+shape | 0.12 | 0.21 | -0.25 | 0.26 |
| load | -0.04 | 0.02 | -0.14 | 0.14 |
| S_hat-like (provider mean − DA view)·spread_per_mw | 0.19 | -0.22 | 0.07 | -0.03 |
| D-1 DA same hour | -0.04 | -0.08 | -0.11 | 0.01 |
| all gate features | 0.36 | 0.27 | 0.01 | 0.13 |
| ex-post c_wind day mean (not gate-legal) | -0.06 | -0.02 | -0.04 | 0.23 |

Reading:
- The hour allocation explains little. A fixed profile has R² ≤ 0 before the runaway and 0.11 (EQF) / 0.22 (Meow) during it.
- EQF is best described at day level: a long base (+40 MW pre, +100..140 MW run) minus about 20 MW per GW of the day's solar DA view. This structure is the same in both windows. No hourly structure explains the runaway.
- Even the ex-post wind component does not fit EQF across days (R² -0.02). Its wind-surprise days are a few large days, not a stable linear exposure.
- The change in late May is a block flip. Before the runaway, the profile was short solar hours (-68 MW EQF, -29 MW Meow) and long morning. During it, the profile is long solar hours (+90 EQF, +58 Meow), short night and late (-50..-115).

## Increment test (pre-registered, r3-only because it copies rivals)
Each day D: fit the 5-block profile to the mean EQF+Meow day PnL over the 60 days ending D-2. Add alpha·profile to our live net (`our_net`), clipped at ±180.
Grid: alpha {0.25, 0.5} × K {0.0195, 0.03}. Proxy: x·y − K·x·q0 − K·x². 238 walk-forward days.

| K | alpha | mean €/d | t | ex-top-5 | worst | pre-run | run (t) | newest 60 (t) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0.0195 | 0.25 | -99 | -0.20 | -622 | -22.6k | -1028 | +861 (1.16) | +954 (0.78) |
| 0.0195 | 0.5 | -450 | -0.45 | -1493 | -46.0k | -2367 | +1533 (1.03) | +1633 (0.67) |
| 0.03 | 0.25 | -163 | -0.33 | -686 | -22.8k | -1129 | +836 (1.12) | +930 (0.76) |
| 0.03 | 0.5 | -710 | -0.71 | -1753 | -46.8k | -2736 | +1385 (0.93) | +1444 (0.59) |

By month (K 0.0195, α 0.25): Jan −1208, Feb −489, Mar −599, Apr −878, May −2804, Jun +1885, Jul +364, Aug +3253, Sep −2062.
First half −917, second half +719. No pre-game history (crowd/rival copy). Tier A and Tier B are n/a, and r3 walk-forward t ≤ 0. **KILL.**
