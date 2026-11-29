# dayside_trendday: trend-day anatomy, gate identifiability, day-level residual vs ignored gate info

Read-only research. No API calls, nothing under bot/, runs/live, systemd or SF_* touched. Inputs are local files only:
`data/krejzac/days/*.json` (live hourly spread/DA/our net/components 2025-01-01..2026-08-05),
`data/sf_mayjun/feats25.parquet` + `data/sf_shadow/feats.parquet` (live Ŝ_v2r `on`, revisions, returning outage,
2025-01-10..2026-07-16), `research/overlay/hist_shat.parquet` (history OOS Ŝ_v2), `bot.features.gate_frame` on the
archive (history revisions, returning outage). Outputs in `data/dayside_trendday/` (gitignored).

## PRE-REGISTRATION (written 2026-11-29 02:15 UTC, before any number below was computed)

**Definitions.**
- Hourly spread s_h, Ŝ_h = our gate prediction (history: hist_shat `s_hat`, OOS v2; live: `on` = Ŝ_v2r from the bot's
  frozen model on rebuilt briefs). Residual e_h = s_h − Ŝ_h. Day residual r_D = mean_h e_h.
- **Trend day**: T_D = |Σ_h s_h| / Σ_h |s_h| over the 24 h ≥ 0.6. This is exactly max(full_buy, full_sell) ≥ 0.6·oracle of
  data/krejzac (both scale with cap), so it can be computed on history too. Direction dir_D = sign Σ_h s_h.
- Windows: history 2023-07-01..2024-12-31; live 2025-01-10..2026-07-16 (Ŝ coverage). Live 60 MW sub-window
  2025-07-31.. reported separately.

**Gate legality.** Decision for D at gate G = D−1 12:00 UTC. D−1 morning features use only hours 00..10 of D−1
(product end ≤ 11:00 < G), asserted in code per day. Ŝ(D−1) was itself computed at D−2's gate. Revisions and returning
outage come from runs/notices issued ≤ G (bot.features / feeds builder). DA(D) is not used (unknown at G); DA(D−1) is.

**Fixed gate feature list (day level, no search):**
shm = mean Ŝ(D); sagree = |mean sign Ŝ_h(D)|; em010 = mean e_h over D−1 hours 00..10; m010 = mean s_h over D−1 00..10;
wrev / srev / lrev = mean over D of wind/solar/load last-run revision of the DA view (MW, r1 − r9 blend);
retout = mean returning-outage MW over D; dda = mean DA(D−1) − mean DA(D−8..D−2); wkend.

**A. Anatomy (descriptive, no verdict).** Trend share by month, by krejzac regime, dominant spread_components on trend
days (live), within-day lag-1 autocorrelation of e_h and the share of e variance that is day-level (ICC), how early the
direction is set (P(sign Σ_{h≤k} s = dir_D) by k), our hourly hit rate (sign net = sign s on traded hours), |net| and
PnL on trend vs mixed days (live).

**B. Identifiability at the gate.** Walk-forward logistic (standardised, L2 C = 1):
- B1 trend vs not: features |shm|, sagree, |em010|, |wrev|, |srev|, |lrev|, retout, wkend.
- B2 direction (on all days, label dir_D; also scored on trend days only): shm, em010, m010, wrev, srev, lrev, dda.
History: expanding, monthly refit, first 120 d train-only. Live: (i) frozen on all history (primary), (ii) expanding
history+live, monthly refit. Metric AUC with day-bootstrap 95 % CI; B2 compared to AUC of shm alone.
"Identifiable" = AUC ≥ 0.55 with CI lower bound > 0.5 in both history and live (frozen); for direction, AUC must also
exceed shm-alone AUC by ≥ 0.02 in both.

**C. Day residual vs gate info.** corr(r_D, x) and OLS t for each x in the list (and r_D on trend days only), history and
live separately. Signal gate: same sign in history and live AND (t_hist + t_live)/√2 ≥ 2.5 AND |t| ≥ 1 in each.

**D. Economic test (only for x passing C, or for B2 if identifiable).** Overlay Ŝ'_h = Ŝ_h + β·x_D (B2: + c·(2p̂ − 1),
c = 10 €/MWh, only when B1 p̂ ≥ 0.5), β = OLS slope of r_D on x fitted on history only, frozen for live. Proxy book
q = clip(Ŝ'/(2·0.0195), ±60) MW, hours 00..05 UTC off, pnl = q·(s − 0.0195·q); paired daily Δ vs the same book on Ŝ.
Report Δ €/day, t, ex-top-5, months +/−, halves, history and live. Tier A: t_hist ≥ 2, live Δ ≥ 0, ex-top-5 > 0 both.
Tier B: same sign hist & live, z = (t_hist + t_live)/√2 ≥ 2, no half with t < −1. If proxy passes, confirm on live
re-clear (research/sf_mayjun/cf.py curves) before calling it a candidate. Otherwise KILL.

## RESULTS
Scripts: build.py → anatomy.py → classify.py (B + C) → econ.py.

**VERDICT: KILL (no candidate).** Trend days are frequent and carry the gap, but neither "is it a trend day" nor
"which way" is identifiable at the gate beyond our mean Ŝ, and no ignored gate quantity predicts the day residual with the
same sign on history and live. Outputs: out_anatomy.txt, out_classify.txt, out_econ.txt.

### A. Anatomy (out_anatomy.txt)
- Trend share (T ≥ 0.6): history 0.574 (549 d), live 0.597 (581 d), live 60 MW 0.581; strong (T ≥ 0.8) 0.40 / 0.42.
  No seasonality that repeats: Jan 0.61 hist vs 0.82 live, Sep 0.52 vs 0.40, Aug 0.44 vs 0.54. Trend flag lag-1
  autocorr +0.02 hist / +0.07 live (no clustering). Long share of trend days 0.52 / 0.48.
- krejzac regime: every one_sided_buy/sell day (245) is a trend day here; 102 of 336 "mixed" days also have T ≥ 0.6.
- Live drivers: on trend days wind dominates the day-sum spread 58 % (solar 20 %, load 15 %) and the wind component
  agrees with day direction 87 % of the time (solar 68 %, load 65 %, thermal 48 %). Mixed days: solar 36 %, wind 30 %.
- Residual e = s − Ŝ: within-day lag-1 autocorr 0.83 hist / 0.84 live; ICC (day-mean share of e variance) 0.46 both;
  0.58–0.60 on trend days vs 0.15 on mixed days. sd(r_D) 42 € hist / 49–50 € live on trend days. Day-to-day autocorr of
  r_D +0.26 hist but −0.06 live (−0.08 at 60 MW): the day residual persisted on history, not on live.
- Direction is set early: on trend days sign of cum spread of hours 0..k matches the day already 0.79–0.82 at h0,
  0.94–0.95 by h9; but at the gate (before D starts) sign(m010) hits only 0.60 hist / 0.54 live on trend days.
- Our live book: trend days 4.1k €/day vs mixed 2.7k (all caps); at 60 MW 3.3k vs 2.9k. On 60 MW trend days we trade
  21.9 h/day, hourly hit 0.452, only 0.456 of traded hours on the day side, 9.3 h/day against the day direction costing
  −21.5k €/day, oracle capture 4.5 %. Sign of Ŝ matches day direction on only 0.499 of hours of 60 MW trend days.

### B. Identifiability at the gate (out_classify.txt)
- B1 trend vs not: AUC hist WF 0.492 [0.43, 0.55], live frozen 0.546 [0.497, 0.598], live expanding 0.527,
  live60 0.534. Best single feature |wrev| 0.55 / 0.53. **Not identifiable.**
- B2 direction: AUC hist 0.634 vs shm-alone 0.624; live frozen 0.602 vs 0.597; on trend days live 0.613 vs 0.618,
  live60 0.553 vs 0.557. Increment over mean Ŝ ≤ 0.01 everywhere (rule needs ≥ 0.02). **Not identifiable beyond Ŝ.**

### C. Day residual vs gate info (corr / NW t, all days)
| x | hist corr, t | live corr, t | note |
|---|---|---|---|
| em010 (D−1 00–10 residual) | +0.19, +3.96 | −0.13, −3.20 | sign flip |
| m010 | +0.20, +4.33 | −0.17, −4.14 | sign flip |
| shm | −0.03, −0.61 | −0.23, −5.34 | live only (Ŝ level too big, S1 shrink already killed) |
| wrev | −0.06, −1.35 | +0.11, +2.62 | sign flip |
| retout | +0.10, +2.20 | −0.10, −2.74 | sign flip |
| dda | +0.10, +2.02 | +0.05, +1.18 | same sign, z 2.26 < 2.5 |
| srev, lrev, sagree, wkend | |t| ≤ 1.9, no consistent sign | | |
The live em010/m010 negative relation is entirely the lag-1 overlay (ov, corr 0.99 with m010): against Ŝ_v2 without the
overlay, corr(r_D, em010) is +0.003 on live. So the D−1 morning error carries no day information on live (it did on
history, +0.19). Not a proposal to remove lag1 (memory rule: no recent-window flips; prior paired tests decide that).

### D (exploratory, addendum): dda overlay, β = 0.139 from history
Proxy paired Δ: history +492 €/day, t 1.43, ex-top-5 +87, months 11/7, halves t 0.08 / 2.16; live −75 €/day,
t −0.19, ex-top-5 −368, months 10/9, halves t −1.48 / 1.69; live60 −164, t −0.31. z 0.88, different signs. **KILL.**

### Interpretation
The top teams' trend-day edge is not reproducible from gate-known day-level information we have locally: trend-ness
and direction are invisible beyond mean Ŝ, and the residual's day component (46 % of its variance) is unpredictable on
live. What differs is that on trend days Ŝ is right on only half the hours; a day-commit rule would need a direction
signal with live AUC well above 0.6, which nothing here provides.


## ADDENDUM (written 2026-11-29 ~02:35 UTC after B and C, before any PnL was computed)
No feature passed the C signal gate and B was not identifiable (numbers below), so pre-registered step D has nothing to
test. One exploratory economic check is added, reported but held to the same Tier B rule: **dda** (the only feature with
the same sign on history and live, z 2.26 < 2.5). Overlay Ŝ'_h = Ŝ_h + β·dda_D, β = OLS slope of r_D on dda fitted on
history 2023-07..2024-12 only, frozen for live; proxy book as in D. No other variant is run.
