# rev_provider: accuracy-weighted provider revisions for the midnight jumps

Read-only research. No `bot/` edits, no deploy, no game API. Data: GET caches + VM agent API (GET only).

## Pre-registration (written before any result was computed)

**Hypothesis.** The live 2a9c2b4 book (`NEW` in `research/audit_2a9c2b4`) shifts the R̂ ladder centre by
- wind jump `ne = 25·jz` (h 00-05), `12·jz` (h 18-23), with `jz = (mean_i rev_i − 300)/2300`, `rev_i = wind_i(D 00) − wind_i(D−1 23)`, equal weights over the 4 wind providers;
- load jump `ld = −6·jlz·(1 if h<12 else 0.5)`, `jlz = clip(rev_load_forecaster_2/1200, ±4)`, one provider only.

Weighting each provider's revision by its trailing accuracy, and using all 4 load providers, should give a better revision signal.

**Weights (gate-legal).** For delivery day D, provider i: `MSE_i` = mean over hours of delivery days D−N−1 .. D−2 (lag ≥ 2 days, all settled before the D−1 12:00 gate) of `(f_i − realised)²`, where `f_i` is the provider's gate-vintage outlook and realised is `realised_fundamentals` (wind_mw / demand_mw). `w_i = (1/MSE_i) / Σ(1/MSE)`. Fewer than 7 settled days → equal weights.
Weighted revision `rev_w = Σ w_i rev_i`; `jz_w = (rev_w − 300)/2300`; `jlz_w = clip(rev_w_load/1200, ±4)`. Same EUR/z sizes (25/12 wind, −6 load, same hour weights). Nothing else in the book changes (q0 keeps the live `jz`).

**Primary grid (6):**
| name | wind input | load input |
|---|---|---|
| A28 / A56 | `jz_w`, N=28 / 56 | live |
| B28 / B56 | live | `jlz_w` over 4 load providers, N=28 / 56 |
| C28 / C56 | `jz_w` | `jlz_w` |

**Pre-registered fix variants (2), only judged if no primary passes:**
- `Beq`: load z = equal-weight mean of the 4 load provider revisions (/1200, clip ±4), wind live.
- `C56mix`: 50/50 average of the live signal and the N=56 weighted signal, both wind and load.

**Evaluation.** Increment = variant − NEW, daily PnL `q·(rt − k·(q − q_own) − cp)` from the audit's 1:1 DA-curve re-clear (own book stripped), real caps (60 MW pre-2026-11-23, 180 MW after), k 0.02 (also 0.0087 / 0.028).
- HIST = 2025-07-31 .. 2027-08-07; reported as R2a (..2026-03-31), R2b (2026-04-01..11-22), R3 by month, R3 H1 (..2027-03-31) / H2 (04-01..08-07), ex-top-5, worst day.
- FRESH holdout = 2027-08-08 .. last day with curves + own book (2027-09-21).
- Tier A: paired t_hist ≥ 2, fresh mean ≥ 0, HIST ex-top-5 > 0. Tier B: same sign HIST and FRESH, z = (t_hist + t_fresh)/√2 ≥ 2.
- No window or parameter is chosen after looking; all 8 variants are reported.

**Diagnostic.** Per provider and era, daily corr of each provider's revision with the realised residual `rt − R̂` (R̂ = the live `r_hat_ew`) averaged over the hours where the jump acts (wind: 00-05 and 18-23; load: 00-11).

## Data and method notes

- Frame, R̂ (`r_hat_ew`), `q_live`, 2a9c2b4 ladder (8/44, alpha 0.60), strip and re-clear are copied from `research/audit_2a9c2b4/h2h.py` / `research/rhat_mm_verify/reclear.py`.
- Harness base (`S`, `sh`, `jz`, `jw` for q0) is the audit's `prep.py` with the R3 CSV extended to 2027-09-23 by a GET of `rounds/r3/analysis` (`data/rev_provider/r3_tail.csv`, not committed). On overlapping hours it is identical to `/tmp/audit2a9/h/base.parquet` (max diff 3e-14).
- Provider forecasts and realised wind/demand come from the GET round-data caches `/tmp/sfrefit/rd_*.json` (outlook = gate vintage, `realised_fundamentals`).
- Own books: `/tmp/sf_live_bak_0456/pnl.jsonl` (04:56 backup of the old local `runs/live/pnl.jsonl`, to 2027-04-04) + VM log `/tmp/sf_r3x/fresh/pnl_vm.jsonl`. The local `runs/live/pnl.jsonl` was rewritten after 04:56 and no longer covers 2026-08-20..2027-04-04 (first run lost 228 days; rerun with the backup gives 773 days).
- Curves to 2027-09-21, so FRESH = 2027-08-08..09-21, **45 days**. HIST = 728 days.
- Re-clear levels: OWN hist +2.3k/d, NEW hist +12.2k/d (t 5.64), NEW fresh +5.5k/d. Live `jz` from my frame equals the harness `jz` on every day but the first.

## Results (k 0.02; k 0.0087 / 0.028 change nothing, see `results.txt`)

Increment = variant − NEW, EUR/day.

| var | R2a (60) | R2b (60) | R3 H1 | R3 H2 | HIST (t) | ex-top-5 | worst day | FRESH (t) | z | verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| A28 wind w28 | −32 | −40 | −190 | −114 | −77 (−2.34) | −103 | −7.1k | −100 (−0.80) | −2.22 | KILL |
| A56 wind w56 | −54 | −39 | −38 | +77 | −23 (−1.02) | −48 | −6.9k | −118 (−0.96) | −1.40 | KILL |
| B28 load w28 | +57 | −119 | −443 | −1202 | −311 (−1.94) | −454 | −32.0k | −402 (−1.48) | −2.42 | KILL |
| B56 load w56 | +65 | −116 | −423 | −1130 | −291 (−1.83) | −434 | −30.8k | −369 (−1.34) | −2.24 | KILL |
| C28 both w28 | +36 | −138 | −449 | −1232 | −330 (−2.06) | −479 | −29.8k | −313 (−1.13) | −2.25 | KILL |
| C56 both w56 | +27 | −133 | −446 | −1056 | −300 (−1.88) | −443 | −31.6k | −288 (−1.02) | −2.05 | KILL |
| fix Beq (load eq-wt) | +62 | −121 | −380 | −1025 | −267 (−1.80) | −399 | −28.7k | −437 (−1.53) | −2.36 | KILL |
| fix C56mix (50/50) | +41 | −70 | −310 | −624 | −175 (−1.95) | −259 | −20.1k | −208 (−0.92) | −2.03 | KILL |

R3 by month (EUR/day; months with the big effects): load variants +3.0..3.6k in 2026-11, −2.2..−2.4k in 2027-02, −2.5..−2.8k in 2027-04, −2.4..−3.2k in 2027-05, small elsewhere. Wind variants are within ±400/day every month except A28 2026-11 (−1.3k). Full table in `results.txt`.

No variant passes Tier A or Tier B; every one is negative in both HIST and FRESH (z −1.4 to −2.4, i.e. significantly worse for the load variants).

## Why: per-provider revision informativeness

corr(day revision D 00 − D−1 23, mean `rt − R̂` over the jump hours), by era (FRESH here = 08-08..11-07, n 92, no curves needed):

| wind vs nights 00-05 | R2a | R2b | R3H1 | R3H2 | FRESH |
|---|---:|---:|---:|---:|---:|
| wind_1 | .375 | .387 | .306 | .290 | .582 |
| wind_2 | .319 | .336 | .429 | .429 | .600 |
| wind_3 | .325 | .420 | .381 | .378 | .539 |
| wind_4 | .249 | .377 | .376 | .328 | .464 |
| w56 | .374 | .441 | .427 | .422 | .628 |
| equal (live) | .379 | .445 | .424 | .418 | .631 |

| load vs hours 00-11 | R2a | R2b | R3H1 | R3H2 | FRESH |
|---|---:|---:|---:|---:|---:|
| load_1 | +.021 | −.011 | −.086 | +.149 | −.118 |
| **load_2 (live)** | −.028 | −.116 | −.181 | **−.152** | −.154 |
| load_3 | −.080 | −.112 | −.175 | +.025 | −.111 |
| load_4 | −.002 | −.076 | −.083 | +.087 | −.016 |
| w56 | −.036 | −.105 | −.180 | +.025 | −.133 |
| equal | −.031 | −.103 | −.189 | +.007 | −.128 |

Mean N=56 inverse-MSE weights stay within 0.19–0.31 for every provider in every era.

- **Wind:** forecast-level accuracy barely separates the providers, so the weighted z correlates 0.999 with the live equal-weight z. The wind signal is already an ensemble and the equal mean is as informative as any weighting. Any change is noise (−23..−77/day).
- **Load:** level MSE does not predict revision informativeness. load_2 is the only provider whose revision has the same negative sign in every era. Providers 1, 3 and 4 flip positive in R3 H2 (04-08), and averaging them in cancels the signal: corr −.15 for load_2 vs +.03 for w56. That is the 2027-04/05 loss. Caveat: load_2 was picked in-sample by 2a9c2b4. But it is also the most informative in FRESH (after the tuning window), so the choice holds out of sample.

## Verdict

**KILL all 8.** These include the 2 pre-registered fixes. Keep the live single-signal jumps: equal-weight wind and load_forecaster_2. Do not add accuracy weighting or the other load providers.

## Addendum 2026-11-29 05:15: mirror extension (pre-registered before computing)

The VM is now off-limits, so this addendum uses only the read-only mirror `sf.krejzac.cz` (`rounds/r3/analysis?format=csv`, 2027-07-01..12-07, cached in `data/rev_provider/mirror/`, not committed). DA curves still end at 2027-09-21 (`data/sf_shadow/curves`), so the paired re-clear and its FRESH window (08-08..09-21, 45 d) **cannot be extended**. The verdicts above stand on that re-clear.

What the extension adds, fixed in advance:
1. **Vintage check.** Mirror `forecasters_mw` revisions must equal the `sig.parquet` revisions on overlapping days (max abs diff < 1 MW). Otherwise the extension is void.
2. **Informativeness to 12-07.** Same per-provider correlation as above, with two targets:
   - `rt − R̂` where R̂ exists (to 11-07);
   - mean realised spread `rt − da` over the jump hours (R̂-free, available to 12-07).

   Eras: F1 = 08-08..11-07 and F2 = 11-08..12-07. Signals: wind_1..4, equal-weight (live), w56; load_1..4, load_2 (live), equal, w56. The weights are computed exactly as in `reclear.py` (N=56, lag ≥ 2) from the mirror's `realised_mw`.
3. **Decision rule.** The KILL is reopened only if, in F2 (the only data the original run never saw), the w56 or equal-load signal beats the live signal by ≥ 0.10 in correlation on **both** targets where available. Otherwise the KILL is confirmed. Live-bot-off days 10-19..11-02 do not matter here, because no PnL is involved.

### Addendum results (`diag_mirror.py` → `results_mirror.txt`)

- **Vintage check passes.** On 129 overlapping days (07-02..11-07), the mirror revisions equal the original run's revisions within 0.001 MW, for both wind and load.
- **F1 (08-08..11-07, n 92), target `rt − R̂`.** Identical to the table above, so the data agree.
- **F2 (11-08..12-07, n 30, never seen before), target = spread over the jump hours:**

  | signal | F1 | F2 | F all (n 122) |
  |---|---:|---:|---:|
  | wind equal (live), nights 00-05 | +.375 | +.064 | +.280 |
  | wind w56, nights 00-05 | +.369 | +.057 | +.275 |
  | wind equal (live), 18-23 | +.060 | +.075 | +.061 |
  | wind w56, 18-23 | +.062 | +.075 | +.063 |
  | **load_2 (live), 00-11** | −.067 | **−.267** | −.127 |
  | load equal, 00-11 | −.091 | −.251 | −.139 |
  | load w56, 00-11 | −.095 | −.251 | −.141 |

  - Wind w56 correlates **0.9994** with the live equal-weight z. The mean w56 weights stay between 0.21 and 0.31.
  - In F2, load w56 and load equal are **less** informative than load_2 (−.251 vs −.267). The pre-registered ≥ 0.10 improvement is not met.
- **Verdict: KILL confirmed.** The weighting is indistinguishable for wind and gives no improvement for load.
- **Watch item, not an action.** The night wind jump's correlation with spread dropped to +.06 in F2. With n 30 this proves nothing, and by `sf-no-recent-window-flips` it is no reason to touch the knob. Re-check once curves after 09-21 allow a paired re-clear.

## Files

- `prep.py`: harness base, the audit's prep with the R3 tail extended over GET.
- `reclear.py`: signals, weights and the re-clear, written to `/tmp/rev_provider/{rc,sig,resid}.parquet`.
- `analyze.py` writes `results.txt`.
- `diag_mirror.py` writes `results_mirror.txt`, the mirror-only extension of the diagnostic to 2027-12-07 (input cached in `data/rev_provider/mirror/`).
