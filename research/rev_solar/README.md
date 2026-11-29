# rev_solar: does a pre-gate SOLAR forecast revision work like the wind/load midnight jumps?

Research only. Nothing in `bot/` changed, nothing deployed, no game API call. Data: local caches only
(`data/history/*/forecasts` archive runs 2023-24, `data/live_forecasts/<day>.json` gate-filtered runs, curves
`data/orders_decode/curves ∪ data/sf_shadow/curves`, the audit's `/tmp` frame caches).

## Pre-registration (written before any result was computed)

**Signal.** For delivery day D every provider publishes runs at D-2 19:00 (lead 17 h before gate), D-1 03:00
(lead 9) and D-1 11:00 (lead 1). The gate (D-1 12:00) outlook is the lead-1 run. Hourly means of the 15-min values.

- `rev_p(h) = (solar_p_l1(h) − solar_p_l9(h)) / solar_installed_mw(h)` (capacity-factor units), h in 06..18 UTC.
- Clear-sky weight `w(h, D)` = `bot/solar_geometry` envelope (geometry fitted on the archive before 2024-01-01),
  normalised so max_h w = 1 on each day, zero outside 06..18.
- Day signal `X_src(D) = Σ_h w·rev_src(h) / Σ_h w`, `z_src = X_src / σ_src`, σ_src = SD of X_src over the archive
  2023-24 (outside every scored window). Clip z to ±4.
- `src`: **mean** = mean of the 4 providers; **best** = the single provider with the lowest archive-2023-24 daylight MAE
  of its lead-1 run vs realised solar (fixed from the archive, reported below).

**Candidate.** Increment over the live 2a9c2b4 book (the audit's `NEW` variant, re-cleared 1:1 on the DA curve with own
MW stripped): ladder centre `r_hat_ew + 0.60·q0 + ne + ld` gets `+ c · z_src · w(h, D)` (EUR). Sign `+` is fixed by
analogy with the wind jump (forecast revised up → DA clears lower → buy). Nothing else changes.

**Grid (6 cells):** c ∈ {5, 10, 20} EUR/z × src ∈ {mean, best}.

**Fix variants (only if the grid fails, 2 cells, c = 10, mean-provider shape):**
- F1 `da`: provider blend with the bot's DA weights (exactly the `solar_rev` the v2 extras model sees).
- F2 `l17`: the older vintage, `l1 − l17` (closer to the ~24 h vintage gap behind the wind jump).

**Evaluation.** PnL `q·(rt − k·(q − q_own) − cp)`, k 0.02 (also 0.0087 / 0.028). Windows as in the audit: R2a
2025-07-31..2026-03-31, R2b 2026-04-01..2026-11-22 (real 60 MW cap and the 180 MW counterfactual), R3 by month,
H1/H2, FRESH = delivery days from 2027-08-08. Ex-top-5, worst day. Also: correlation of z_solar with the wind jump
`jz` and the load jump `jlz`; univariate IC of z_solar vs realised spread on the archive (no book).
Tiers: A = paired t_hist ≥ 2, fresh not worse, ex-top-5 > 0; B = same sign hist & fresh, (t_hist + t_fresh)/√2 ≥ 2.

**Known data limit (checked before the grid ran).** Forecast vintages exist locally only through **2026-10-17**
(`data/live_forecasts`, fetched once via the game API by `research/deep_audit/r3_ext/fetch_fc.py`). The dashboard GET
API (`weather`, `rounds/*/analysis`, round briefs) exposes only the gate run, one value per hour, so the l1 − l9
revision cannot be rebuilt for R3 or the fresh window without a game API call, which this research does not make.
Unlike wind/load, a solar revision has no midnight proxy (solar is 0 at 23:00 and 00:00), so the cross-midnight
trick the live jumps use does not transfer. The scoreable window is therefore R2 (2025-07-31..2026-10-17) plus the
archive IC; R3 and FRESH are reported as "n/a".

**Amendment 1 (after the book-free archive IC in `out_ic.txt`, before any re-clear result was computed).**
The pre-registered sign `+` was an analogy guess. The archive 2023-24, which is outside every scored window, gives the
opposite sign: realised spread on w·z_mean is −7.8 EUR/z (t −2.75) in 2023 and −9.5 (t −3.08) in 2024. An upward solar
revision means a lower RT−DA spread, so the market under-reacts to the newest run, and the trade is to SELL. The same
grid is therefore run with the sign flipped: `n5/n10/n20` (mean) and `nb5/nb10/nb20` (best), with the fixes `nF1da`
and `nF2l17` at −10. The `+` cells are still reported. The verdict uses the `−` grid, because its sign was fixed on
data outside the scored window. Size is not picked: all three sizes are reported.

**Amendment 2 (data coverage only, before any re-clear result was looked at; `out_eval.txt` did not exist yet).**
A second GET cache of the same game forecast feed exists on disk: `../sf-cleanroom/data/live/forecasts.parquet`
(delivery 2025-01-01..2027-07-01, the same three runs per day, every row `create_date <= D-1 12:00`; used the same way
by `research/rev_timing`, the sealed clean-room holdout is not touched). `build_signal.py` now appends its rows for
delivery days after 2026-10-17, so the grid is also scored on **R3 2026-11-23..2027-07-01 at 180 MW** (by month, H1 to
03-31, H2 from 04-01). Nothing else changes: same grid, same sign (`−` primary, `+` reported), same fixes, same
σ (archive 2023-24). FRESH (delivery >= 2027-08-08) stays **n/a**: no vintage exists on disk for it, and getting one
needs the game API. Tier A/B both require fresh, so the best reachable verdict is PROMISING
(t_hist >= 2, ex-top-5 > 0, R3 sign positive, no R3 half with t < −1), as in `rev_timing`.
Caveat on Amendment 1: `out_ic.txt` printed the R1/R2 IC rows alongside the archive rows, so the sign flip was made
having seen R2 IC too (same sign as the archive). R3 had not been seen.

## Results

(filled in below after the run)
