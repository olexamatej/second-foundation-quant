# sf_refit26 pre-registration (written 2026-11-29 before any arm is scored)

Question: does refitting the live v2/v2r stack on the live data (2025-01..latest settled, ~590 days) beat the frozen
live model (trained on the 2023-01..2024-12-31 archive only, `cutoff = min(gate, t_end)`)? Wind provider weights
get one dedicated arm.

## Arms (4, fixed; no re-tuning after scoring)
Every refit is gate-legal: for delivery day D the training rows have delivery < D−1 12:00 UTC. Refit daily.
Live training rows are `strategy_v2.day_frame` on the rebuilt gate brief (sf60_refit2/livedata) plus the released
outcomes, exactly as in sf60_refit2/walk.py.

| id | rule |
|---|---|
| R1 `w1` | Full refit (4 imbalance ridges, c, final spread ridge, D̂ ridge, v2r γ) on archive ∪ live rows, live weight 1. |
| R2 `w2` | Same, live weight 2 (≡ row repetition, as sf60_refit2). |
| R3 `wind` | Frozen model + ΔŜ = ridge(λ 50, bot `ridge_fit`) of the live residual (spread − frozen Ŝ_v2r) on the 8 final-ridge wind provider columns (`wind_forecaster_{1..4}`, `…_t`), live rows only, expanding; ΔŜ = 0 until ≥ 90 live days. D̂ frozen. |
| R4 `hl180` | Full refit, row weight 0.5^(age_days/180) at the cutoff for every row (archive and live), normalised to mean 1 over the training rows. |

Weighted ridge = the bot `ridge_fit` with weighted mean/std and weighted normal equations; with all weights 1 it must
reproduce the frozen fit exactly (checked). Full-refit arms use their own D̂ for the limit reference and the v2rd
bias, and their own Ŝ_v2r store for the v2rb drift shift. Thermal adjustment stays the frozen one.

## Book and scoring
- Book: current config (v2rs-kguard-nosolar-thermal-nuc-h13-nonight), Ŝ' = Ŝ_v2r + drift + thermal, rs.ladder,
  60 MW, 10 orders, hours 06–23, on every day (as sf_wind_gap/live.py). Control = the same book on the frozen model,
  rebuilt (not the actual PnL: 2026-06-22..08-08 has a second writer).
- Primary: DA-curve re-clear (sf_mayjun/cf.py method, K 0.0195). Our settled orders are removed from the curve
  (2026 clean days: runs/live/pnl.jsonl orders; 2025 and second-writer days: krejzac net as a price-insensitive
  order). Days without curves fall back to the proxy q·spread − 0.02q² (q = sgn·min(60, |Ŝ'|/0.039)).
- Δ = arm − control per day. Days 2025-01-10..latest settled with feeds.
- Windows: 25H1 (01-10..06-30), 25H2 (07-01..12-31), 26H1 (2026-01-01..05-31), NEW (2026-06-01..latest).
- Also ex-top-5 (drop the arm's 5 best Δ days), proxy-only totals, and a wind-day split (krejzac overview
  `dominant_driver == wind`; diagnosis only, never a filter).

## Tiers
- Tier A (R1, R2, R4, and R3 if it clears it): t ≥ 2 on all days, ex-top-5 > 0, no window with t ≤ −2, NEW Δ ≥ 0.
- Tier B (R3 only, the small tweak): Stouffer z = Σ t_window / √4 ≥ 2 over the 4 windows, all-days t > 0, and no
  catastrophic window (no window t ≤ −2 and no window Δ < −50 % of |total Δ|).
- If two arms pass, the higher all-days t wins. No conclusion from the NEW window alone.

## Amendment 1 (2026-11-29 ~02:55 UTC, on a steer from the lead thread; committed before R4' is scored)
State at amendment time: R3 `wind` has been scored at 60 MW (seen). R1/R2 are computing and have not been seen.
R4 `hl180` was stopped before it finished; none of its output was read. It is **dropped** and replaced, so there
are still 4 arms.

- **R4' `prov`: provider-weight-only refit on physical actuals.** The model stays frozen except for the solar,
  wind and load imbalance predictions inside s_struct.
  - For each tech, fit OLS of e = (actual − DA view)/1000 on [1, (f_p − DA view)/1000 for p = 1..4]. Use live rows
    in the trailing 180 days before the cutoff. The fit is gate-legal and needs ≥ 60 live days, else ΔŜ = 0.
  - ê′ replaces the frozen ridge's ê. The c coefficients, the thermal imbalance, the final ridge and D̂ stay frozen.
    So ΔŜ = (β_struct/σ_struct)·Σ_tech c_tech·(ê′_tech − ê_tech).
  - The intercept absorbs the DA-view bias (wind +931 MW in 2026-05..07, per STATE.md). The fit uses physical
    actuals, not the spread (STATE.md dead end: a naive refit on the crowded spread).
  - This differs from the dead-end sf_r6_pv (flat inverse-MSE weights), because here the weights are a regression
    on the imbalance itself.
- **Second book: 180 MW with β = 0.10 conviction sizing.** This is live since 3ae1c1e:
  q = min(180, 0.10·|Ŝ′|/(2·0.0195)), split with `strategy.beta_ladder` (v2rs FRAC/OFF/H13), 10 orders, hours 06–23.
  It uses the same Ŝ′, limit reference and re-clear as the 60 MW book. Proxy fallback:
  q·spread − 0.02q² with that q.
- **Tiers.** They are evaluated per book. An arm counts as passing, and gets a deploy write-up, only if it passes
  (A, or B for R3/R4′) at **both** 60 MW and 180 MW β.
  - Tier B is now open to R4′ as well, since it is also a small tweak.
