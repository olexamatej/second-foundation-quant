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

## Results (`build_signal.py` → `reclear_eval.py` → `analyze.py` → `out_eval.txt`)

**Verdict: KILL for all 16 cells, including both fixes, at all three k values.** The archive IC is real
(−8 EUR/z, t ≈ −3, sign = SELL on an upward revision). The live 2a9c2b4 book does not monetise it, though: the paired
increment is at most +0.3k/day with t < 2, the sign flips between R3 halves, and FRESH cannot be scored.

Validation:
- The NEW book equals the audit's `NEW` on all 16,584 common hours (max |Δq| 0, max |Δcp| 0).
- 691 scored days, 2025-07-31..2027-07-01. 221 of them are R3 days at 180 MW.
- The archive σ is unchanged by Amendment 2.
- NEW level: R2 +6.5k/day, R3 +25.5k/day.

Paired Δ = variant − NEW, EUR/day, k 0.02 at real caps. R2a and R2b are at 60 MW. For R2 @180 see `out_eval.txt`.
Rows from k 0.0087 and 0.028 differ by < 10 %.

| cell | R2a | R2b | R3 H1 | R3 H2 | R3 | HIST (691 d) | t_hist | ex-top-5 | worst day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| n5 (mean, −5) | +217 | +206 | −201 | +958 | +281 | +234 | 1.44 | +59 | −36k |
| n10 | +328 | +266 | −715 | +1237 | +98 | +234 | 0.77 | −84 | −67k |
| n20 | +401 | +333 | −1443 | +2701 | +282 | +340 | 0.59 | −304 | −120k |
| nb5 (best, −5) | +158 | +147 | −72 | +1700 (t 2.01) | +666 | +317 | **1.99** | +128 | −41k |
| nb10 | +267 | +240 | −257 | +2499 | +890 | +457 | 1.59 | +168 | −71k |
| nb20 | +250 | +215 | −484 | +4282 | +1500 | +638 | 1.21 | +129 | −129k |
| nF1da (fix 1) | +313 | +279 | −669 | +1359 | +175 | +257 | 0.88 | −33 | −60k |
| nF2l17 (fix 2) | +190 | −96 | −616 | +1700 | +348 | +145 | 0.50 | −169 | −65k |
| m10 (+ sign, orig.) | −590 | −503 | +642 | −2235 | −556 | −550 | −1.77 | −840 | −73k |
| b10 (+ sign, orig.) | −372 | −451 | +218 | −4360 | −1688 | −819 | −2.74 | −1085 | −58k |

- **R3 by month** (n10 / nb10): XI −4.4k / −2.4k, XII +0.1k / −0.1k, I −0.9k / −0.2k, II −0.9k / −0.6k,
  III −0.3k / +0.5k, IV +4.2k / +5.4k, V +1.2k / +1.6k, VI −1.9k / +0.6k.
  - Almost all of the R3 gain comes from April–May.
  - H1 is negative for every `−` cell.
  - This is not a stable edge.
- **FRESH (delivery ≥ 2027-08-08): n/a.** No solar vintage after 2027-07-01 exists on disk. Tier A and Tier B are
  therefore unreachable.
- Even on the weaker PROMISING rule (t_hist ≥ 2, ex5 > 0, R3 > 0, no R3 half with t < −1), nothing passes.
  - The closest cell is nb5 at t 1.99. It is one of 16 cells, so it does not count as evidence. Its R3 H1 is −72.
- **Size of the effect.** At a z of 1 the solar term moves the centre by 5–20 EUR on midday hours. It barely changes
  volume (mean |q| 43.2 → 43.4–44.5 MW). The ladder already sits around R_hat, and R_hat's v2 extras already include
  a DA-weighted `solar_rev`, so most of the archive IC is plausibly priced in already.
- **Correlation with the existing jumps is ≈ 0** (z_mean vs jz −0.00, vs jlz +0.02, 691 d; z_best −0.04 / +0.05).
  The solar signal is orthogonal to the wind and load jumps but adds no tradeable increment.
- The `+` sign (the pre-registered analogy) loses everywhere: b10 hist −0.8k/day, t −2.74. That confirms the
  Amendment 1 flip, but the flip itself does not earn money.

**Recommendation:** no live change. Do not re-tune the sizes (that would be in-sample picking). If solar revision is
revisited, the only open angle is a regime split (spring months), and that needs a fresh vintage source, which today
means a game-API call that research may not make.
