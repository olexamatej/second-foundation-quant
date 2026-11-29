# opp180_fieldfade: fading the field's observed day direction (krejzac team positions)

Research only. No game API calls, GET-only data, `bot/` untouched, no live change proposed (any live change would need the user's explicit OK).

**Verdict: KILL. 5 pre-registered fades and 5 post-hoc fixes all fail. The field's position on day D is only weakly predictable at the gate (corr 0.2–0.3), and the forecast does not predict the spread (|corr| ≤ 0.06 in every era).**

## Data (cutoff actually used)
- krejzac mirror `data/krejzac/days/`, 909 complete days, **2025-01-01..2027-06-28** (r1 212 d, r2 479 d, r3 218 d at cap 180). Nothing was partial.
- Spot-check: the VM `rounds/r3/analysis` June 2027 chunk (GET, CSV) matches the krejzac spreads exactly on 672 hours (max |Δ| 0).
- Field = the sum of the other 20 teams. Our logged net `our_net_mwh` (null = flat) is the base book.
- Decoded crowd (r1/r2, `data/e180_fade/live.parquet`) is used only for validation.

## Gate-legal estimators of the field net for day D (inputs ≤ D-2, scaled by cap)
| est | definition | corr with decoded crowd_D (r1/r2) | corr with imp_D (r3) |
|---|---|---|---|
| IMP2 | Σ implied_avg_mw on D-2 | 0.20 | 0.25 |
| IMPE | EWMA (halflife 3d) of Σ implied | 0.22 | 0.31 |
| BETA | Σ_i b_i from trailing 42-day OLS pnl_i = a_i + b_i·Σ_h y | 0.30 | 0.28 |
| BETAX | BETA after removing trailing-7d spread momentum | 0.18 | 0.32 |
| BLOCK | 4-block ridge version of BETA (00-05/06-11/12-17/18-23) | – | – |

How persistent the field is: same-day Σimplied vs decoded crowd has corr 0.56, so the krejzac proxy is valid. But the day net's lag-2 autocorrelation is only 0.17 (r1), 0.16 (r2) and 0.23 (r3). In r3 the field's net std is just 2.3 cap units, against 5.5–5.7 in r1/r2, which suggests the 20 teams largely cancel out.

## Does the predicted field direction move the spread against them?
corr(z_D, mean y over 06-23):
- IMP2: −0.00 / +0.02 / −0.03 (r1 / r2 / r3)
- BETA: +0.00 / +0.06 / −0.04
- Blocks: −0.13..+0.14, with signs that change between eras.

Quintile spreads go both ways. Same-day (not gate-legal) corr(imp_D, ybar_D) is +0.23 / +0.11 / −0.09. So the field was *right* on average in r1/r2. In r3 there is a small negative value consistent with crowd impact, but it is not forecastable at D-2.

## Increment over the logged book (pre-registered: q = −20 MW·clip(z,±2)·cap/180 on hours 06-23, clipped to cap, ΔPnL = q·y − K·q(n+q)), EUR/day (t)
| cand | hist r1+r2 | r3 | r3 ex-top-5 | z | verdict |
|---|---|---|---|---|---|
| IMP2 | −249 (−1.17) | +246 (+0.24) | −229k | −0.66 | KILL |
| IMPE | −274 (−1.25) | +731 (+0.55) | −162k | −0.49 | KILL |
| BETA | −449 (−1.62) | +748 (+0.47) | −188k | −0.81 | KILL |
| BETAX | −350 (−1.13) | −181 (−0.11) | −385k | −0.88 | KILL |
| BLOCK | −540 (−2.30) | −246 (−0.23) | −303k | −1.79 | KILL |

At K 0.03 (`out_fade_K0.03.txt`) every number moves by less than 15% and no verdict changes.

## Post-hoc fix search (`fix.py`, labelled post-hoc)
| fix | hist | r3 | May-Jun | z |
|---|---|---|---|---|
| FOLLOW_BETA (opposite sign) | −43 (−0.16) | −1215 (−0.76) | +27 | −0.65 |
| EXT_BETA (fade only when abs(z) > 1.5) | −237 (−1.14) | +397 (+0.61) | +259 | −0.37 |
| CROWDED (cut our net when the field agrees with us) | −835 (−2.65) | +76 (+0.22) | +34 | −1.72 |
| LEAD_FOLLOW (top-5 trailing pnl teams) | −6 (−0.02) | −1698 (−1.09) | −4245 | −0.79 |
| LEAD_FADE (bottom-10 teams) | −392 (−1.48) | −838 (−0.52) | −3459 | −1.41 |

All are KILL. Both following and fading lose. Day-level field direction carries no spread information at D-2. Cutting our own size when we agree with the crowd costs money in hist (t −2.65), so being in step with the field is not a crowding tax we can avoid. This matches e180_fade from a different input: the observed positions and the Ŝ proxy both find no exploitable crowd direction.

## Files
- `build.py` → `data/opp180_fieldfade/{teams,hours}.parquet`
- `fade.py [K]` → `out_fade_K*.txt/csv` (validation, spread test, pre-registered increments)
- `fix.py [K]` → `out_fix_K*.txt/csv`

Run: `.venv/bin/python -I research/opp180_fieldfade/<script>.py [K]`
