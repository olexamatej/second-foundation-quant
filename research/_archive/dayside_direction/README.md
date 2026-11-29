# dayside_direction: is the day direction predictable at the gate?

Research only. No API calls, nothing under bot/, runs/live (read-only use of the logged Ŝ store via
research/sf_shadow/run.Panel), systemd or SF_* touched. All inputs on disk.

Relation to prior work: research/sf_r8_dd (KILL) already tested a day-level ridge on recent-spread persistence
(m010, r7), DA(D−1) level/change, mean Ŝ, D̂ gap. It listed "gate-known forecast revisions" as the only untested lead.
This study uses **only features sf_r8_dd did not use**, built from raw forecast vintages and thermal notices with one
function for history and live, and tests a **day-level commit book** (one side for all hours 06–23), not an Ŝ tilt.

## PRE-REGISTRATION (written 2026-11-29 before any feature, fit or PnL number was computed)

**Gate.** Decision for D at G = D−1 12:00 UTC. Forecasts: per (technology, forecaster) only issues with
create_date_utc ≤ G (asserted); the latest such issue is the "gate vintage", the earliest issue for D (≈ D−2 19:00) is
the "early vintage". Thermal notices: only versions with published_utc ≤ G (asserted), latest version per event.
DA prices used: only products of days ≤ D−1 (DA of D−1 is cleared at D−2's gate; asserted). No realised spread is used
as a feature.

**Target.** y_D = mean spread (realised − DA) over hours 06–23 UTC of D (∝ full_buy PnL over those hours).
History: archive (zero-team) spreads 2023-07-01..2024-12-31. Live: data/krejzac/days hours 2025-01-10..2026-07-16
(range where gate Ŝ exists).

**Features (all day-level, hours 06–23 of D, consensus = mean of 4 providers):**
1. `shm`   mean Ŝ over 06–23 (naive day signal; history: runs/research/sizing/v2rb rec s_hat, live: sf_shadow Panel S =
   on + drift + thermal).
2. `nla`   netload anomaly: gate-vintage consensus netload (load − wind − solar) mean, minus the mean of the same quantity
   for D−28..D−1 (each from its own gate vintage), GW.
3. `nlr`   netload revision: gate vintage − early vintage, consensus netload mean, GW.
4. `ramp`  gate-vintage netload mean(17–21) − mean(10–15), GW (evening ramp vs solar trough).
5. `tha`   thermal outage anomaly: mean unavailable MW from notices over 06–23 of D minus its mean over D−28..D−1 (each
   as known at its own gate), GW.
6. `daf`   DA level: mean DA(D−1, 06–23) − mean DA(D−28..D−2, 06–23), €/MWh (sf_r8_dd used a 24 h version; kept as
   the only price feature; no live fuel quotes on disk, so DA-vs-fuel is NOT testable; holidays: no calendar of the
   synthetic market, only `wkend`).
7. `wkend` D is Sat/Sun.
Also computed, not in the direction model (unsigned): `disp` = cross-provider std of day-mean netload (GW); reported as
corr with |y|.

**Model (fixed, no search).** Ridge on z-scores (training-window mean/sd), λ = 10, intercept, target y.
- M_full: all 7 features. M_naive: `shm` only (same ridge). M_new: features 2–7 without `shm` (what is new info).
- History: expanding walk-forward, refit every 30 days, first 120 days train-only → OOS days 121..end.
- Live PRIMARY: model frozen on all history days, applied untouched to live. Live secondary: expanding walk-forward
  on live only (same 120/30). Reverse: model fit on all live, applied to history.

**Signal metrics.** AUC of ŷ for sign(y), sign hit-rate, corr(ŷ, y) with t, for M_full / M_new / M_naive and raw
sign(shm). Also on one-sided live days (|y| in top tercile).

**Books (60 MW cap, proxy pricing).** Hourly PnL of position q (MW, + = buy) at spread s0: q·(s0 − K·q),
K = 0.0195 (also 0.0087, 0.028). History s0 = archive spread. Live s0 = observed spread + K·q_ours (our own impact
removed; other teams' impact stays).
- Commit book C: for all hours 06–23, q_c = 60·clip(ŷ/10, −1, 1) (full size at |ŷ| ≥ 10 €/MWh), ŷ from M_full.
  Also reported for M_naive (ŷ = fitted shm) and M_new.
- Overlay O: q = clip(q_ours + q_c, ±60). Δ_D = PnL(q) − PnL(q_ours), q_ours = our book (live: krejzac our_net_mwh;
  history: the live-config v2rs ladder book re-cleared on archive curves, research/sf_mayjun/hist.py method, net per hour).
  Primary overlay uses w = 0.5 of q_c (half commit) — PRIMARY = O with q_c·0.5; full w = 1 reported.

**Decision rule (primary: overlay O, M_full, w 0.5, K 0.0195, history OOS walk-forward vs live frozen):**
- Signal gate: history OOS corr(ŷ_full, y) must beat M_naive's (Δcorr > 0) and live frozen AUC_full > AUC_naive.
  Otherwise: "no new day-direction information" → KILL for the overlay claim (books still reported).
- Tier A: history Δ t ≥ 2, live Δ ≥ 0 at all three K, ex-top-5 > 0 on both.
- Tier B: same sign history & live, z = (t_hist + t_live)/√2 ≥ 2, no half with t < −1 (halves of each period).
- Otherwise KILL. A pass at w = 1 only or the commit book alone (C standalone vs flat) is reported, not a pass of O.
  Standalone C is a separate candidate judged by the same Tier rules on PnL(C) (not paired vs our book).

## RESULTS
(appended below after running build.py → eval.py)

Ran build.py → ours_hist.py → eval.py (out_eval.txt) → post.py (out_post.txt, descriptive, not pre-registered).
Days: history 549 (2023-07-01..2024-12-30, OOS walk-forward 429), live 548 (2025-01-15..2026-07-16).
History "our book" = live-config v2rs ladder re-cleared on archive curves (proxy PnL mean 12.6k €/day, matches
sf_mayjun/hist.py 'live' 11.5k). Live "our book" = krejzac our_net_mwh (20 MW until 07-30, 60 MW after).

**VERDICT: KILL** (overlay and commit-as-replacement). Nothing to deploy.

### Signal (OOS)
| model | hist WF corr / t / AUC / hit | live frozen corr / t / AUC / hit | live WF AUC | reverse (fit live→hist) AUC |
|---|---|---|---|---|
| M_full (7 feats) | 0.311 / 6.77 / 0.626 / 0.587 | 0.199 / 4.74 / 0.629 / 0.571 | 0.620 | 0.616 |
| M_new (no Ŝ) | 0.197 / 4.15 / 0.581 / 0.566 | 0.193 / 4.61 / 0.619 / 0.586 | 0.618 | 0.588 |
| M_naive (mean Ŝ) | 0.327 / 7.15 / 0.621 / 0.590 | 0.183 / 4.35 / 0.619 / 0.564 | 0.598 | 0.631 |
Univariate corr with y, hist / live: nla +0.14/+0.16, nlr (forecast revision) +0.15/+0.16, ramp −0.10/−0.14,
daf +0.17/+0.09, tha +0.04/−0.01, shm +0.33/+0.18. Dispersion `disp` does not predict |y| (−0.03 / +0.04... see out).
Signal gate: history Δcorr full − naive = −0.016 (<0) → **FAIL** (live AUC +0.010 passes). The new features carry
stable day-direction information in both regimes but on history it is already inside Ŝ; on live it adds ~1 pp AUC.

### Books (proxy q·(s0 − K q), cap 60, K 0.0195; K 0.0087/0.028 within ±7 %)
| | history OOS 429 d | live frozen 548 d | z |
|---|---|---|---|
| overlay D, M_full w 0.5 (PRIMARY) | −110 €/d, t −0.33, ex5 −156k, months 9+/6− | +1607, t 2.74, ex5 +656k, 12+/7−, halves t 2.67/0.82 | 1.70, opposite sign |
| overlay D, M_full w 1.0 | −336, t −0.56 | +2068, t 2.15 | opposite sign |
| overlay D, M_new w 0.5 | −527, t −1.32 (4+/11−) | +1859, t 3.40 | opposite sign |
| overlay D, M_naive w 0.5 | −143, t −0.56 | +1705, t 3.01 | opposite sign |
| live overlay, 60 MW era only (351 d) | | +116, t 0.24, ex5 −78k | |
| commit C standalone (vs flat), M_full | +8642, t 4.96 | +6050, t 3.65 (60 MW era +4688, t 2.26) | |
| C − our book (replace), M_full | −3948, t −4.01 (3+/12−) | +2707, t 2.41 (60 MW era +1655, t 1.27) | opposite sign |
Live overlay gain is the 20 MW era (+4265 €/d, 197 d): adding exposure to a small book pays; with our 60 MW book it is ≈0.
Commit book C is profitable standalone in both regimes (daily corr with our book +0.74..0.83), i.e. it is mostly
the same day-level bet our hourly book already makes; replacing our book loses on history (−3.9k t −4.0).
Fails Tier A and Tier B on every pre-registered arm.

### Interpretation / leads
- Day direction is weakly predictable (AUC ~0.62 both regimes) and that information is already captured by mean Ŝ.
  New gate features (netload anomaly, forecast revision early→gate vintage, evening ramp, DA level) are consistent
  in sign across regimes but redundant with Ŝ on history; thermal-notice anomaly is null.
- The leaders' trend-day gains are not reproducible from gate-known day-level features at AUC beyond ~0.63.
- Proxy caveat: live C at 60 MW over 18 h ignores curve re-clear and crowd; would only shrink C.
