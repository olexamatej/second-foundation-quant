# model_prune: prune the live U60 centre, test on latest R3 live data (research only, nothing deployed)

## Pre-registration (written before any result)

Live book (2a9c2b4, `rhatu0.6-ew5-nel-8-44`): convex 8..44 EUR ladder, full 180 MW both sides, around
`c = r_hat_ew + 0.60*q_v2rs + extra`, where q_v2rs carries Ŝ, shape14, wind jump 80/40, holiday, and `extra`
is the night/evening wind (25/12 EUR/z) plus the load_f2 jump (−6 EUR/z). The Opus A/B reviews found that the shifts are about
3-5x the measured slopes and that Ŝ has no R3 signal.

Every variant keeps the same ladder (8..44, 10 tranches, POWER 1.5, cap 180). Only the centre changes:

| name | centre | knobs |
|---|---|---|
| BASE | live centre, read from the submitted book ((best buy + best sell)/2) | ~11 |
| P0 | r_hat_ew | 0 |
| P3 | r_hat_ew + extra (fixed 25/12 wind, −6 load) | 3 fixed |
| **P1 (primary)** | r_hat_ew + walk-forward OLS of (rt − r_hat_ew) on [jz·night, jz·day·jw, jz·eve, jlz·w] | 4 fitted |
| P5 | r_hat_ew + walk-forward OLS on [aq, extra_wind, extra_load] (aq = BASE − r_hat_ew − extra) = BASE recalibrated | 3 fitted |
| P4 | r_hat_ew + 0.5·(BASE − r_hat_ew) | 1 fixed |
| P7 | BASE minus 0.5 of the day-jump part (0.6·80·jz·jw, 6≤h<18) | approx |
| FIX | on the 8 fallback days: the intended unified ladder (q = net of the fallback book) instead of the fallback book | |

- Walk-forward fits use only hours with t+1h ≤ gate (D−1 12:00) and refit every day. They have no intercept, because the
  EW bias already holds the level. The training history starts at 2027-05-27, the first logged raws.
- r_hat_ew is rebuilt from the logged live raws (`runs/live/rhat_mm_raw.jsonl`) with the live EW bias (21 days, HL 5,
  prior 2, ≥72 h). It is validated with night hours, where q = 40·jz exactly, so aq_night = 24·jz.
- Window: all U60 unified days settled in the fresh mirror CSV (2027-09-11 to the latest settled day).
  - Curve re-clear (own book stripped) on the days with curves: 09-11..09-21 and 11-02..12-19.
  - Linear-impact proxy on the remaining days: cp = da + κ_h·(q − q_own), with κ_h taken from the curves. The proxy is validated against the
    re-clear on the curve days.
- PnL = q·(rt − k·(q − q_own) − cp), with k ∈ {0.0087, **0.02**, 0.028}.
- Verdict for the primary P1 vs BASE: **SIMPLER-OK** if Δ ≥ −2k/day and t > −1 on both the curve set and the proxy set; **BETTER** if
  Tier B holds (same sign on both, z = (t_curve + t_proxy)/√2 ≥ 2, ex-top-5 > 0); otherwise **WORSE**.
  The other variants are diagnostics.

## Results (fresh mirror CSV, settled to 2028-02-13; 133 unified U60 days 2027-09-11..2028-02-13; k=0.02)

Validation:
- r_hat_ew rebuilt from the logged raws reproduces the live centre at night: aq = 24·jz gives slope 1.006 with residual sd 0.95 EUR.
- In day hours, aq on [shape, jump] has slopes 1.21 (live 1.2) and 43.8 (live 48).
- Re-clearing the OWN book reproduces the logged fills: median |Δq| = 0, |cp − da| = 0.
- Our volume does not move the DA clearing price: cp − da ≈ 1e-5 and κ sits at its floor. The proxy therefore equals the re-clear
  (daily-Δ corr 1.00). **The curve set and the proxy set are not independent evidence; there is one test on 133 days.**

| variant | knobs | Δ vs BASE /day | t | ex-top-5 | level/day | worst day | maxDD |
|---|---|---|---|---|---|---|---|
| BASE (live) | ~11 | — | — | — | +29.6k | −163k | −406k |
| **P1 primary** (r_hat + fitted jump slopes) | 4 fit | **−15.4k** | **−3.14** | −19.6k | +14.2k | −165k | −247k |
| P0 r_hat only | 0 | −27.9k | −3.75 | −34.0k | +1.8k | −247k | −478k |
| P3 r_hat + extra | 3 | −17.9k | −3.23 | −23.0k | +11.7k | −159k | −295k |
| P5 BASE recalibrated | 3 fit | −12.3k | −2.73 | −16.2k | +17.3k | −147k | −298k |
| P4 half shift | 1 | −7.4k | −2.29 | −10.7k | +22.2k | −123k | −304k |
| P7 half day-jump | — | −5.3k | −2.25 | −8.0k | +24.3k | −138k | −364k |
| P8 drop Ŝ chain | — | −0.9k | −0.66 | −2.5k | +28.8k | −193k | −368k |
| P9 drop shape14 | — | +2.0k | +1.29 | +0.0k | +31.6k | −166k | −419k |
| **P11 = r_hat_ew + jumps only** | 5 fixed | **+0.2k** | **+0.08** | −2.3k | +29.8k | −182k | −364k |

P11 centre is `r_hat_ew + 49·jz (h<6) + 48·jz·jw (6..17) + 12·jz (h≥18) − 6·jlz·w`. It is identical to P10, which is BASE minus
the Ŝ and shape parts.
- Halves: −1.4k (t −0.61) and +1.7k (t +0.51).
- Curve days only: −0.5k (t −0.15).
- The result is the same at k = 0.0087 and k = 0.028.

**Verdict.**
- The pre-registered primary P1 is **WORSE** (t −3.1, negative in both halves and in night and day blocks).
- The shifts look "inflated" against regression slopes, but they are not miscalibration. With zero price impact, the centre
  shift sets the position size. A bigger, correctly signed shift means more profit, up to the 180 MW cap. The regression slope (the conditional mean) is
  the wrong yardstick for this ladder, and every shrink (P1, P3, P4, P5, P7) loses money.
- A sensible prune is **P11**: drop the whole v2rs/Ŝ layer as a centre input. That layer covers Ŝ, v2r lag-1, v2rd D̂ + HB14, v2rb drift,
  thermal merit, holiday, SIZE_BETA, H13, Saturday weak-buy and shape14. Keep r_hat_ew (v2 raw + arch ridge + EW bias) plus the
  wind and load jumps as fixed EUR/z. PnL is the same (+0.2k/d, t 0.08), maxDD is better (−364k vs −406k) and the worst day is worse (−182k vs −163k).
- P11 is **SIMPLER-OK**, not BETTER. P8, P9, P10 and P11 were added after P1 failed, but they are structural drops, not tuned values.
- P9 (drop shape only) is +2.0k, t 1.29: noise.
- The fallback fix could not be tested. On 11-02..11-05 there are no logged raws in the 21-day window (the bot was down), so there is no r_hat bias,
  which is the same reason the live bot fell back.

Nothing was deployed and bot/ is unchanged. Moving to P11 would need the user's OK and a separate Tier A test on the
pre-U60 archive (the v2 raws are logged only from 2027-05-27).
