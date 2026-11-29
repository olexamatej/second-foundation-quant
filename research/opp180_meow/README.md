# opp180_meow: decoding Meow (#2, corr with us 0.30) and testing a mimic increment

Research only. GETs went to the VM agent API and the krejzac mirror. No game API calls were made, `bot/` is untouched,
and no live change was made. **Any order-writing change below needs the user's explicit OK.**

## Data actually used

- **VM `rounds/r3/analysis`** (JSON), fetched month by month on 2026-11-29 by `fetch.py` into `data/opp180_meow/`.
  Rows run to 2027-06-30, and the July request returns 400. **Cutoff used: 2027-06-28**, the last complete krejzac day.
  That gives **r3 = 2026-11-23..2027-06-28 (218 days with team PnL)**.
- **r2 rows** come from the cached `data/lead180_fund/r2_*.json` (2025-07-31..2026-11-22, 480 days). They are used as
  "hist" and re-scored standalone at 180 MW.
- **Team day PnL** comes from `data/krejzac/days` (complete days only).
- **Our book** is the logged hourly `team.net_energy_mwh` from r3 analysis. Our Ŝ log stops at 2027-04-04, so I used
  the actual net instead. The shat tilt gotcha therefore does not apply.

## Method

- **Profile regression** (`fit.py`, the lead180_reverse method): PnL_d = Σ_k b_k Σ_h f_k(d,h)·y_dh.
  - Validation: on our own team the `us` coefficient comes out at 179.6 MW per unit of our book, R² 1.00.
- **Gate-legal features** (`feats.py`):
  - provider forecasts;
  - `fd` = Σ_tech c·(provider mean − DA view), per 10 EUR. This is exactly −`diagnostic_nowcast`. It is split into a
    day level and an intraday shape.
  - wind level and shape, solar and load shapes;
  - shape14 and mom7, which use spreads up to D-2 only (lag1 kept);
  - announced thermal;
  - our logged book.

## What Meow does (r3, `out_fit.txt`, `out_contrib.txt`)

- **Profitability.** Meow makes +7.8k/day over 218 days (t 2.49), the most robust of the leaders.
  - By month (kEUR/day): Nov −18, Dec +12, Jan +4, Feb +2, Mar +12, Apr +11, **May −6, Jun +28**. "May-Jun +10k" is
    really June.
  - Ex-top-5 days: +5.0k. Ex-top-10: +2.8k.
- **Regime split, Meow vs us (EUR/day).**

  | regime | Meow | us |
  |---|---|---|
  | one-sided sell days (43) | **+9.4k** | **−10.4k** |
  | mixed | +6.1k | +2.1k |
  | one-sided buy | +10.6k | +10.0k |

  The gap with us is mostly the sell days.
- **Loadings** (full model, MW per unit, HC t):
  - our book +95 per cap-fraction (t 3.7), so Meow trades about half our Ŝ-type signal;
  - **fd level +13 per 10 EUR (t 3.0) and fd shape +30 (t 4.6)**;
  - wind level −6.6 MW/GW (t −3.3);
  - constant +27 MW (t 2.7);
  - solar shape −2.6 (t −1.4);
  - shape14, mom7 and thermal ≈ 0.
- **Els Quantre Fantàstics loads fd too**: level +24 (t 3.2) and shape +33 (t 2.7). So the two May-Jun leaders both
  lean on the equal-weight-provider deviation. Our book barely does: corr(q_us, fd) = 0.18.
- **Attribution of Meow's r3 PnL** (+7.8k/day):

  | component | EUR/day |
  |---|---|
  | fd | +1.6k |
  | Ŝ-like | +0.8k |
  | shapes | +0.3k |
  | const+wind | −0.2k |
  | **residual** | **+5.5k** |

  - fd earns +6.4k/day on sell days.
  - The residual is not explained by gate features. It is mildly convex (corr with Σ|y| is +0.11) and concentrated in
    a few days (Jun residual +23k/day). It looks like execution or limit-order luck, not something we can mimic.

## Does fd predict? (`out_predict.txt`, hourly slope of y per 10 EUR of fd, day-clustered t)

| | r2 2025 | r2 2026 | r3 | r3 Mar-Jun |
|---|---|---|---|---|
| fd day level | +7.6 (2.9) | +1.2 (0.6) | +5.5 (1.6) | +11.7 (2.3) |
| fd shape | +4.9 (2.3) | +3.5 (2.3) | **−0.1 (−0.1)** | +0.2 |

The r3 partial slope controlling for our book is +5.9 (1.6) for the level and +3.8 (1.5) for hourly fd.

The level piece keeps its sign in every era. The shape piece that Meow loads hardest has died at 180 MW, and the
mimic of it (C3) gets KILL.

## Increment over our logged book (`cand.py` → `out_cand.txt`/`.csv`, `robust.py` → `out_robust.txt`)

- **r3:** q' = clip(q_us + d), with pnl = q'(y + K·q_us − K·q') − q_us·y.
- **hist:** d·(y − K·d) standalone.

Each value is EUR/day (t), at K 0.0195.

| cand | hist r2 | live r3 (increment) | ex-top-5 | z | K 0.03 | verdict |
|---|---|---|---|---|---|---|
| **C2 FD10: +10 MW per 10 EUR of hourly fd** | **+1079 (2.58)** | **+1004 (1.41)** | +145 | 2.82 | hist t 2.50, live +959 (1.35), ex5 +102 | **PASS_A** (marginal) |
| C2' FD5 (half size) | +557 (2.66) | +515 (1.45) | +86 | 2.91 | hist t 2.62, live +501 (1.41), ex5 +71 | PASS_A (marginal) |
| C1c FDL10 day-level, trailing-demeaned | +706 (1.96) | +941 (1.60) | +285 | 2.52 | similar | PASS_B |
| C1 FDL10 day-level raw | +601 (1.67) | +917 (1.52) | +217 | 2.26 | | PASS_B |
| C1b FDL20 (EQF size) | +1117 (1.55) | +1778 (1.48) | +381 | 2.15 | | PASS_B |
| C3 fd shape ×30 (Meow's biggest load) | +1284 (2.64) | +137 (0.16) | −774 | | | KILL |
| C4 wind provider 4 ×10 | +1965 (2.22) | +1264 (0.81) | −329 | 2.15 | KILL at K 0.03 | PASS_B fragile, ex5<0 → no |
| C5 Meow post-hoc composite | +2211 (2.61) | +970 (0.77) | −401 | 2.39 | | in-sample loadings, ex5<0 → no |
| C6 constant long +27 MW | +641 (0.58) | −527 (−0.32) | −1821 | | | KILL |

### C2 robustness

- Sub-periods (t): r2-2025 +1902 (2.9), r2-2026 +691 (1.3), r3 first half +748 (0.7), r3 second half +1223 (1.0).
  All four are positive.
- 6 of 8 r3 months are positive: Nov −2.5k, May −1.7k, Mar +4.6k, Jun +3.5k.
- By r3 regime: sell days +3.1k, mixed +0.6k, buy days ≈ 0. This matches where Meow beats us.

## Verdict

1. **Meow's distinct, mimicable edge is the equal-weight provider deviation (fd), mainly its day level.** Being long
   when the provider mean sits above the DA-weighted view keeps them out of the one-sided sell days that cost us
   −10k/day.
2. Most of Meow's excess (+5.5k/day of +7.8k) is an unexplained residual concentrated in a few days. That part is not
   mimicable.
3. **Candidate: C2, +10 MW per 10 EUR of hourly fd (or C2' at 5 MW) as an overlay.** It passes Tier A at both K values,
   but only marginally: live t 1.41, ex5 +145.
4. **Caveats**:
   - lead180_fund KILLed the same family on r3 up to 2027-03-05 (−66/day). It turned positive only with Mar-Jun
     added.
   - The field already loads about 18 MW/SD on fd, so the signal is crowded.
   - This is a linear proxy, with no curve re-clear.
   - The logged book predates the RHAT_BLEND MM leg that is now on master.
5. **Recommendation: no live change now.** Run a curve re-clear against the current master book (RHAT_BLEND on). If it
   holds (t ≥ 1, ex5 > 0), propose C2' FD5 as a Tier-B-size overlay. That proposal **needs the user's explicit OK**.

## Files

| file | output |
|---|---|
| `fetch.py` | GET of r3 analysis |
| `load.py` | panel |
| `feats.py` | |
| `describe.py` | |
| `fit.py` | `out_fit.txt` |
| `contrib.py` | `out_contrib.txt` |
| `predict.py` | `out_predict.txt` |
| `cand.py` | `out_cand.*` |
| `robust.py` | `out_robust.txt` |

Caches go to `data/opp180_meow/`.
