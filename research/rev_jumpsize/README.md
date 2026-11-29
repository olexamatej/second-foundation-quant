# rev_jumpsize: walk-forward jump sizes and hour coverage on top of live 2a9c2b4

Research only. No `bot/` edits, no deploy, no game API, no SSH.

## Pre-registration (written before any result was computed)

**Baseline (= live book since 2027-09-11):** the audit's `NEW` (research/audit_2a9c2b4/h2h.py):
ladder 8/44 around `c = r_hat_ew + 0.60*q0 + ne + ld`, with
- `q0 = 40*jz` (h<6), else `0.025*S/0.039 + 2*sh + 80*jz*jw` (clip ±cap)  -> term **D** (wind jump MW, 80 day / 40 night)
- `ne = 25*jz` (h<6) -> term **N**; `12*jz` (h>=18) -> term **E**
- `ld = -6*jlz*(1 if h<12 else 0.5)` -> term **L**

**Grid:** multiplier m in {0.5, 0.75, 1.0, 1.25, 1.5} per term (N, E, L, D).

**Walk-forward (primary candidate `WF`):** for each calendar month M, window = delivery days in
[first(M) − 90 d, first(M) − 2 d] (last day fully settled before the gate of first(M)); need ≥ 60 days.
For each term separately, pick m maximising mean daily PnL (k 0.02) over the window with the other
terms at 1x (ties → closer to 1x); compose the four picks; score the composed book on month M.
Scored months: 2025-11 .. 2027-09 (curves end 2027-09-21).

Diagnostics (not candidates): single-term WF (one term WF, others 1x); static fixed multipliers (all 16 off-1x).

**Hour-coverage variants (fixed 1x sizes):**
- `XN`: night EUR jump +25 on h 00-07 (was 00-05)
- `XE`: evening EUR jump +12 on h 16-23 (was 18-23)
- `XNE`: both

**Pre-registered fix variants** (run only if the matching primary fails):
- `WF-F1`: WF with grid restricted to {0.75, 1.0, 1.25}
- `WF-F2`: WF with expanding window (all days from 2025-07-31 to first(M) − 2 d)
- `XNE-F1`: extension hours at half size (h 06-07 +12.5, h 16-17 +6)

**Scoring:** increment candidate − baseline, audit 1:1 DA-curve re-clear with own MW stripped,
PnL `q·(rt − k·(q − q_own) − cp)`, k 0.02 (also 0.0087 / 0.028; the WF choice always uses k 0.02).
Real caps (60 MW before 2026-11-23, 180 after) plus R2a/R2b at 180 MW ("R2@60" means real cap 60).
Windows: R2a (..2026-03-31), R2b (2026-04-01..11-22), R3 by month, R3 H1 (..2027-03-31) / H2 (04-01..08-07),
**hist** = all scored days < 2027-08-08, **fresh** = 2027-08-08 .. 2027-09-21.
Tier A: paired t_hist ≥ 2, fresh not worse, ex-top-5 > 0. Tier B: same sign hist & fresh and
z = (t_hist + t_fresh)/√2 ≥ 2.

**Overfit note (pre-stated):** the 1x sizes were tuned on 2025-07-31..2027-08-07 (and the day jump was
raised several times on recent data), so on `hist` the 1x baseline has in-sample advantage that WF does
not. Only `fresh` is a fair head-to-head; hist is biased *against* WF.
