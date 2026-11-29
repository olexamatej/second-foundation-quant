# adaptive_buckets: one adaptive model of local calendar effects

Research only. No game API calls, no SSH, `bot/` and the VM untouched, no live change made.

Question: is one systematic adaptive model of local effects better than hand-picked rules? Local effects here mean
hour of day, day type, holidays, month or season, and blocks such as 01–05 and 14–19 UTC. We score the whole walk-forward
procedure, not individual buckets.

## Pre-registration (written 2026-11-29 before any PnL was computed)

### Data and eras
- hist: 2023-07..2024-12 archive (no teams, Ŝ from `data/dayside2_size/hist.parquet`). This is a crowd-free physics era.
- r1: 20 MW era. r2: 60 MW era, 2025-07-31..2026-11-22.
- r3: 180 MW, 2026-11-23 onward. It runs as far as the gate Ŝ is reconstructable; the krejzac mirror has spreads to 2027-06-28.
- Ŝ is **pre-tilt**: `shat_final.jsonl` rows logged with shape/jump in the strategy name have those tilts subtracted.

### Base book (proxy of current master `bot/strategy.py`)
- Day hours 06–23: q = clip(β·Ŝ/(2K) + 2·shape14_h + 80·z·w(h), ±cap).
- Night 00–05: q = 40·z.
- Constants: β = 0.025, K = 0.0195, BUY_OFF none.
- The holiday load adjustment and the RHAT unified execution are not in the proxy; see the caveats.

### Scoring
- Proxy: pnl = q·(y + k·n) − k·q², where n is our logged net (its own impact removed). k = 0.0195; stress k = 0.03.
- Curve re-clear where released curves exist (pre-r3 + r3 to 2027-02-14), as in `research/live180_incr`.
- The increment is book+tilt minus book, paired per day.

### Adaptive procedure (for day D, using only settled data with delivery ≤ D−2)
- **Target** T ∈ {`res` = y − b·Ŝ_pre where b is a walk-forward OLS slope (≤ D−2, 60 d), `raw` = y}.
- **Bucket** G ∈ {`H` hour (24), `HxT` hour × day type (workday / Saturday / Sunday+holiday, 72) with hierarchical
  shrink to `H`, `BxT` block {01–05, 06–08, 09–13, 14–19, 20–23, 00} × day type}.
- **Estimator:** an EWMA mean per bucket with half-life HL ∈ {7, 14, 28, 56} days, plus an EWMA variance and an
  effective n.
  - James-Stein/EB shrink: m* = m · τ²/(τ² + σ²/n_eff). τ² is the cross-bucket variance of m minus the mean sampling
    variance, floored at 0, from the same lagged data.
  - For HxT the shrink target is the H estimate, not 0.
- **Tilt:** Δq = c·m*, c ∈ {0.5, 1, 2, 4} MW per EUR. It is added before the cap clip. Night hours get the tilt too
  (they now trade the jump book).
- **Mode** ∈ {`add` (on top of shape14), `replace` (shape14 off, the tilt in its place)}.
- That gives 2 × 3 × 4 × 4 × 2 = 192 configs.

### Primary (the only one that can PASS on its own)
- Config: `res`, `HxT`, HL 28, c 2, `add`.
- Meta-procedure (the second confirmatory arm): each day D, pick the config with the best trailing 56-day increment
  (scored ≤ D−2) out of the 192, and trade it. This is the honest answer to "which config", because the choice happens
  inside the walk-forward loop.
- The other 191 configs are descriptive. Their max-t is compared against a placebo distribution.

### Pass rules
- Tier A: t_hist ≥ 2, live/r3 not worse, ex-top-5 > 0.
- Tier B: same sign in hist and r3, z = (t_hist + t_r3)/√2 ≥ 2.
- Also report: r1, r2, r3 by month and by halves, ex-top-5, worst day, K 0.03, and corr with shape14.
- Placebo:
  1. Permute the bucket labels within a day.
  2. A time shift: use the estimates from 180+ days earlier instead of D−2.

### Calendar / holidays (separate arm)
- Holidays are known ahead. Test them (a) as a day-type input to the tilt (Sunday+holiday class), and (b) as a load
  shift into Ŝ (Lufy's `HOLIDAY_LOAD_ADJUSTMENT`, −334.5 MW on 5 dates).
- Also test the general rule: national holidays (CZ/DE calendar) treated like a Sunday.

### Regimes / persistence
- Half-life of bucket effects per era: the autocorrelation of the monthly bucket means at lag 1..6 months, and the
  best HL per era.
- Report whether effects persist and how fast they decay in hist, r2 and r3.

## Results

**Verdict: KILL. No live change.**
- The adaptive local-effects model adds nothing beyond the live shape14 tilt. This holds for the primary, the meta arm, all 192 grid configs and 6 post-hoc fixes.
- Holidays: nothing passes. `HOLIDAY_LOAD_ADJUSTMENT` is neutral, neither alpha nor harm.
- shape14 itself is confirmed: on the current 80/40 book it now passes Tier A.

The audit (`skeptic.py`) found no bug and no lookahead:
- A perturbation probe confirms the lag of exactly 2 days, and the OLS window is D−61..D−2.
- An independent re-implementation reproduces `model.py` to 0.000 EUR/day.
- The same-day oracle gives t 18–37 in every era.
- The sign-flipped primary is not a hidden winner (z −0.29).

Files and outputs:
- `build.py`, `lib.py` and `DATA.md`: the panel and harness. `sanity.py` reproduces live180_incr.
- `model.py` → `out_model.txt` / `out_grid.csv`.
- `holiday.py` → `out_holiday.txt`.
- `persist.py` → `out_persist.txt`.
- `skeptic.py` → `out_skeptic.txt`.

Eras:
- hist 2023-07..2024-12: 549 days.
- r1: 211 days.
- r2 2025-07-31..2026-11-22: 474 days.
- r3 2026-11-23..2027-04-04: 133 days. This is the last gate Ŝ we can reconstruct: the VM keeps no Ŝ, and orders from 04-05 come from the R_hat ladder.

### Increment over the live book (proxy k 0.0195; k 0.03 within a few %)
EUR/day (t).

| arm | hist | r1 | r2 | r3 | r3 ex-top-5 | z_B |
|---|---|---|---|---|---|---|
| PRIMARY res/HxT/HL28/c2/add | +326 (1.41) | +35 (0.31) | +34 (0.26) | −437 (−1.01) | −845 | 0.28 |
| PRIMARY, re-clear k 0.02 | – | +29 (0.22) | | −443 (−1.04) | −847 | |
| META (best trailing 56 d of 192) | +1739 (1.44) | +973 (1.44) | −282 (−0.42) | −3134 (−0.76) | −7935 | 0.48 |
| PRIMARY replace (shape14 off) | −441 (−1.15) | +40 | −185 | −2439 (−2.42) | | |
| grid best raw/BxT/HL7/c0.5/add | +334 (1.53) | (1.42) | (−0.24) | +357 (0.45) | −724 | 1.40 |
| **shape14 itself (LOO)** | **+772 (2.06)** | +144 | +244 | **+2052 (2.08)** | **+838** | **2.92** |

Notes on the table:
- PRIMARY r3 by month: Nov −3, Dec −81, Jan −341, Feb −1142, Mar −428, Apr +59. The halves are −198 and −672.
- The META worst day in r3 is −334k. It mostly picks BxT/HL7/c4, the most aggressive configs.
- Grid: only 8% of configs are positive in r3, against 56% in hist. The median t_r3 is −1.26 and the max is +0.45.
- Placebo (hour labels permuted within the day, 200 reps): the max z_B over 192 configs has p50 1.21 and p95 1.53. The real 1.40 has p = 0.14, so it is noise.
- Estimates 180–360 days stale: the max z_B has p50 0.90.
- Block bootstrap of the PRIMARY in r3: the 90% CI is −1219..+152.
- Overlap with shape14: corr(Δq, shape14) is +0.13..+0.24. The primary tilt has sd 5–8 MW, against 22–27 MW for 2·shape14.
- JS shrink: τ² = 0 on about 70% of days, so EB itself says that apart from the shape there is almost no stable bucket signal.

### Post-hoc fixes (exploratory, frozen before PnL)
Target: spread − day mean, HL 14. EUR/day (t).

| | hist | r2 | r3 | r3 ex5 | z_B |
|---|---|---|---|---|---|
| C1 HxT JS c1 add | +170 (1.86) | −6 | −16 (−0.09) | −249 | 1.26 |
| C2 C1 + era reset | +170 (1.86) | −41 | −103 (−0.34) | −437 | 1.08 |
| C3 HxT, fixed shrink 0.15 | +40 (1.37) | −21 | +34 (0.43) | −55 | 1.27 |
| C4 HxT, fixed shrink 0.85 | +199 (1.21) | −163 | +128 (0.29) | −375 | 1.06 |
| C5 only blocks 01–05 + 14–19 | −34 | −53 | −74 (−0.45) | −273 | −0.64 |
| C6 shape14 → HxT unshrunk (replace) | −242 | −407 | −1478 (−1.60) | −2452 | −1.60 |

- None reaches Tier B or has a positive r3 ex5.
- Placebo max over these six: p95 1.54, against 1.27 for the best (C3), p = 0.10.
- "Crowd tax moved to 01–05 / 14–19" (C5) cannot be traded as an adaptive tilt.

### Persistence by regime (`out_persist.txt`)
- Signal share of a single window across buckets is only 0.04–0.22. Most bucket means are noise.
- Half-life of the day-demeaned hour shape:
  - hist: about 600–1200 days, close to permanent.
  - r2: 11–13 days, with a tiny signal.
  - r3: 30–40 days. It then **reverses** at 120–180 days (negative autocovariance).
- Best EWMA HL:
  - hist ≥ 112.
  - r2 112.
  - r3 14. HL 112 in r3 has the opposite sign, because r2's shape anti-predicts r3.
- On the residual target (y − b·Ŝ) the best HL is 3–7 days. Ŝ already absorbs the stable part.
- r3 timeline (spread − day mean):
  - 09–13: negative Nov–Apr (−5..−20), then turns **positive in May (+18.7, t 2.2) and June (+9.9)**.
  - 01–05: +3..+6 in Nov–Feb, then −6 in Mar and −11 in May.
  - 14–19: −8.5 in Nov, then positive Jan–May.
  - The local effects flip roughly every 2–4 months. shape14 (a 14-day box ≈ HL 7–10) is already about as fast as is useful.
- Seasonal prior (the same month a year ago): **rejected**.
  - Within hist the correlation is 0.19–0.32.
  - Across eras it is −0.18..+0.04: 2024→2025, r2→r3 and hist→r3.

### Holidays and calendar (`out_holiday.txt`)
- Holidays per era: hist 25, r1 9, r2 19, r3 6.
- Residual on a weekday holiday vs matched workdays: hist −9.8, r1 +1.4, r2 −14.4, r3 −33.1 EUR/MWh. All |t| ≤ 1.1. Ŝ prices only part of the drop.
- Load→Ŝ sensitivity from the bot model: 22.4 EUR/MWh per GW. So the −334.5 MW shift means ΔŜ ≈ −7.5, about −4.8 MW of book.
- `HOLIDAY_LOAD_ADJUSTMENT`, its 5 rules across all eras:
  - +717 EUR per affected day (t 1.12, n 18).
  - On the 5 dates chosen in-sample: +1843.
  - On the other 13: +283 (t 0.37).
  - In r3 it fired on Easter 2027 only, −1749 and −2387.
  - **Neutral**: direction OK, size negligible.
- The same shift on all holidays: hist +1542 per affected day (t 2.32). But r3 is −183 (t −0.10, n 6) and z = 1.57, so neither tier passes. This is the only calendar candidate worth revisiting once r3 has more holidays.
- Holiday tilt walk-forward (JS shrink): |t| < 1, r3 negative.
- "Holiday = Sunday" in a day-type shape: negative in hist and r2, t down to −1.8.
- Bridge days and Christmas: the sign flips between eras (n 1–9). Not usable.
- The earlier `e180_calendar` reached the same conclusion: HOL_SHORT30 hist t 1.81, r3 t 0.21.

### Why it fails
At 180 MW the local effects come from crowd behaviour, which changes every 2–4 months and then reverses. A slower estimator (HL ≥ 28, seasonal or day-type split) is late or picks up the anti-predictive old regime. Finer buckets (×3 day types) cut n by 3–5×, and the JS shrink then correctly pushes them to zero. The one useful adaptive part, a fast hour shape, is already covered by shape14.

### Recommendation
- No change to `bot/`. Keep shape14 at 2 MW/EUR. `HOLIDAY_LOAD_ADJUSTMENT` can stay (neutral).
- Worth a separate look, outside this scope: the trailing slope of spread on S_pre is −0.14 in r3, against +0.77 in hist. The field absorbs Ŝ, which ties in with `lead180_size`.
- Do not hand-tune bucket rules, including 01–05 and 14–19.

## Fresh-data rerun (r3 to 2027-07-02, 217 days; added 2026-11-29)
Data: Lufy VM refresh (`research/FRESH_DATA.md`). `build_fresh.py` makes `data/adaptive_buckets/panel_fresh.parquet`: days ≤ 04-04 unchanged; later days from `/tmp/sf_r3x/fresh/h/base.parquet` (pre-tilt S). Run with `AB_PANEL=…/panel_fresh.parquet AB_SUFFIX=_fresh`; outputs are `out_*_fresh.*`. Grid and rules unchanged.
- Bid curves: the residual bucket models do not need them (proxy PnL). The curves were fetched to 07-30 by another thread, so the re-clear now also covers all 217 r3 days.
- Primary res/HxT/HL28/c2/add: r3 −294/day (t −1.11), ex-top-5 −537, 0 of 9 months positive, z_B 0.22. **KILL.** On the 84 new days alone: −67/day (t −2.19). Re-clear at k 0.02 gives −298 (t −1.13).
- Meta-selection: r3 −2245 (t −0.85). Replace mode: −1576 (t −1.56).
- Grid of 192: best z_B is 1.18 (raw/H/HL7/c4/add), below the placebo p95 of 1.54 (P = 0.36). Only 9% of configs are positive in r3. 0 configs pass Tier A or Tier B, at either k 0.0195 or k 0.03. Bootstrap r3 90% CI for the primary: −770..+75.
- Post-hoc C1–C6: none passes. Best is C1 at z_B 1.03.
- shape14 LOO (the existing live component) **weakened**: r3 +1315 (t 1.31), ex-top-5 +165, z_B 2.38. It still passes Tier B but no longer Tier A. On the new days it is +148/day (t 0.07), with months swinging between −3.3k and +4.4k. Keep it, and watch it.
- Persistence: in r3 the best HL is about 3 days on the residual target and about 14 on the raw shape. Seasonal prior rejected: same-month r2→r3 correlation is −0.10. Block means flip sign within months, e.g. 09–13 went from −20 in Feb to +20 in May.
- Holidays (`out_holiday_fresh.txt`): the "all holidays" shift is now r3 −192 (t −0.17, n 10), z_B 1.52, so it does not pass. Lufy's 5 rules: r3 +180 (t 0.13, n 4), neutral.
- Verdict unchanged: KILL the adaptive bucket model. Make no change to `bot/`.
