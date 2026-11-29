# sf_wind180 pre-registration (written 2026-11-29 ~03:40 UTC, before any scoring in this folder)

Re-evaluate the one positive refit candidate under the AGENTS.md gates, for **180 MW only**. No new candidates,
no re-tuning.

## What has already been seen (this registration is not blind)
sf_refit26 (RESULT.md, 3efc73b) scored this arm at K 0.0195, crowd ×1:
- 180 MW β 0.10: +432k, t 1.89, ex5 +181k, z 1.65, windows 25H1 +202k, 25H2 +56k, 26H1 +219k, NEW −44k.
- 60 MW: +10k, t 0.04.

What is new here: the physics gate, the k_RT grid {0.0087, 0.02, 0.028}, the crowd stress worlds, the 2025/2026
split as the primary windows, the official round 2 data check, and a diagnostic on the first live 180 MW days.

## Arm (frozen, copied unchanged)
R3 `wind` from research/sf_refit26/walk.py (3efc73b). `walk.py` here is a verbatim copy. The only change is the
output directory (/tmp/sfwind180).
- Frozen live v2/v2r model (archive fit, `cutoff = min(gate, 2024-12-31)`).
- ΔŜ = bot `ridge_fit` (λ = v2.LAM = 50) of the live residual (spread − frozen Ŝ_v2r) on the 8 wind provider
  columns of the final ridge (`wind_forecaster_{1..4}`, `…_t`).
- Live rows only, expanding, gate-legal (rows with delivery < D−1 12:00 UTC). ΔŜ = 0 until ≥ 90 live days. D̂ is
  frozen.
- Control: the same pipeline with ΔŜ = 0 (`frozen`).
- The rebuilt arm must equal the cached sf_refit26 arm files bit for bit. If it does not, I report that and score
  the rebuilt one.

## Book
- 180 MW, β = 0.10 conviction sizing (3ae1c1e). q = min(180, 0.10·|Ŝ′|/(2·0.0195)), split by
  `bot/strategy.beta_ladder`. 10 orders, hours 06–23, every day.
- Ŝ′ = Ŝ_v2r + v2rb drift (on the arm's own Ŝ store) + frozen thermal. Limits come off D̂ + the v2rd bias.
- Same as sf_refit26/score.py book "180". β is set to 0.10 in-process; bot/ is not edited. (Live is now β 0.05
  since fb5181c; β 0.05 is reported as information only.)

## Gate 1: physics (crowd-free)
Target: the physical wind imbalance e = wind_mw − wind_da (MW).
- wind_da is the DA view from `bot/_v2_core.da_blend`, the frozen provider blend that the model itself uses.
- **Substitute:** I use the refit26 live rows (rebuilt gate brief plus released actuals, the same feeds that
  `scripts/build_canonical_live.py` reads). This replaces data/canonical/live_hourly.parquet, which does not exist
  locally. data/market_index/live.sqlite3 is also absent locally.

Predictors per hour:
- Baseline: the frozen wind imbalance ridge ê₀ (MW).
- Arm: ê₁ = ê₀ + b̂·ΔŜ. ΔŜ is the arm's spread shift in €/MWh. b̂ is a no-intercept OLS of (e − ê₀) on ΔŜ, fitted
  walk-forward on the prior live rows only (gate-legal, expanding, ≥ 90 days).
- The arm predicts the spread, not MW. b̂ is the minimal map into MW, and it adds no de-biasing intercept.

Windows: 2025 (2025 days where ΔŜ ≠ 0 and b̂ exists) and 2026 (2026-01-01..last feed day).

**Pass** if, in both windows, MAE(ê₁) < MAE(ê₀) **and** corr(ê₁, e) > corr(ê₀, e). Also reported:
corr(ΔŜ, e − ê₀), and corr(ΔŜ, spread − Ŝ_frozen).

## Gate 2: trading at 180 MW β 0.10 (multi-player)
- Re-clear on the released DA curves (sf_refit26 cf.reclear: our settled orders removed, 2025 and second-writer
  days via the krejzac net).
- k_RT ∈ {0.0087, 0.02, 0.028}, with cf.KS set in-process. Primary k = 0.02.
- Days: 2025-01-10..last day with feeds (sf_refit26 day set). Windows: **2025** and **2026**.
- Crowd stress ×m ∈ {1.0, 1.7, 2.5}. This is the R2V6 formula (research/deep_audit/r3_OOS/run_oos_eval.py): per
  hour, realised += −(m−1)·0.029·crowd_h for both books, so Δpnl_h −= (m−1)·0.029·crowd_h·(net_arm − net_ctrl).
  - crowd_h is the other teams' net decoded from the curves (research/sf_r5_nh/out/hours.parquet, 2025-05-16..).
  - Stress totals use the crowd-covered days only (n reported).
- Report per window: mean €/day, paired Δ (sum and per day), t, ex-top-5, months +/−, Sharpe (annualised daily Δ,
  √365), and MaxDD of cumulative Δ.

**Pass** needs all three:
1. At k 0.02 ×1.0, Δ > 0 in both 2025 and 2026, **or** all-days t ≥ 1.8.
2. Ex-top-5 Δ > 0 at k 0.02 ×1.0.
3. Stress does not lose: all-days Δ ≥ 0 at every k ∈ {0.0087, 0.02, 0.028} for ×1.7 and ×2.5.

## Official round 2 data (`round2_official`, run 20261129T022850Z_dev_r2_team_receipts_5466d5)
The official briefs have the outlook only. They lack the forecasts/notices feeds that v2 needs for EXTRA_COLS, so
the arm cannot run as an sf-harness strategy on them without rebuilding those feeds.

Instead, on the overlap 2025-07-31..last feed day:
1. **Input parity:** compare the official outlook (wind/solar/load forecasters, installed, thermal announced) with
   the rebuilt brief. Report max |Δ| and the number of days that differ.
2. **Official scoring:** re-run Gate 2 at k 0.02 ×1.0 with DA, settlement and spread replaced by the official
   market rows. Also run the fixed-price proxy q·spread − 0.02q² on official spreads.

**Pass** needs official-window Δ > 0 on the re-clear at k 0.02.

## Verdict
**PASS** = Gate 1 ∧ Gate 2 ∧ official check. On PASS, README gets the minimal exact bot/ diff (not applied).
Anything else is **FAIL**. No rescue variants.

## Diagnostic (not a gate)
First settled live 180 MW days (research/sf_r6_180, 10 days).
- corr(Ŝ_arm, spread) vs corr(Ŝ_frozen-or-logged, spread).
- Proxy PnL of both at β 0.10.
- This is computed only if those days' gate briefs can be rebuilt. N is tiny, so no conclusion follows from it.
