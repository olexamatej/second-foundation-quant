# Adversarial verification: WREV_wf_live (commit 0f8a437)

Claim: Ŝ' = Ŝ + γ_t·wrev_h, where wrev = consensus v11 − v19 wind revision (GW) and γ_t is a walk-forward OLS on live
data from 2025-01-01 (≈ −3 €/MWh per GW). Reported: live60 re-clear +312 €/d (t 1.51), proxy t 2.05, fresh +400 €/d,
ex5 +124, z 1.07. Verdict given: PROMISING.

**My verdict: REFUTED.** It does not pass any tier, and most of the measured gain is the bot sizing up (a β change in
disguise), not new wind information. The part that is new information is weaker, t 1.29, and absent on history.
Not deployable. Research only: disk data, no game API, nothing in bot/ touched.

## What holds
- **Gate legality OK.** v19/v03/v11 vintages are issued D-2 19:00, D-1 03:00, D-1 11:00. build.py keeps only those
  exact lags with create_date ≤ D-1 12:00, and the live files assert it (checked: 2026-10-17 file, gate 10-16 12:00).
  No krejzac quantity enters the feature. krejzac realised prices are used only as the re-clear PnL target.
- **γ fit has no leak.** I refit γ myself at 2025-09-29, 2026-02-26 and 2026-08-25. Each fit uses training days
  ≤ D-2 and matches the file exactly (−3.258, −2.588, −2.918).
- **Re-clear uses the current bot**: strategy.beta_ladder with SIZE_BETA 0.10 (asserted), cap 180, logged orders
  stripped. I reproduced the numbers exactly: rc live60 +312 (t 1.51), fresh +400 (t 1.31), px live60 +416 (t 2.05).
- **Not a rerun of a killed shrink.** It goes the other way: corr(γ·wrev, Ŝ) = +0.32 on live60, and |Ŝ'|/|Ŝ| = 1.048.

## Why it fails
1. **Tiers.** Tier A cannot apply because history is zeroed by construction. Tier B z = (0 + 1.51)/√2 = 1.07, below 2.
   The author says the same. "PROMISING" is a non-pass.
2. **Most of the gain is size.** wrev is correlated −0.33 with Ŝ in both history and live60, because the wind revision
   is already inside Ŝ. Multiplying Ŝ by 1.048 (the same average scale-up, with no wind information) gives:
   - re-clear live60: +180 €/d, **t 1.93** (higher than WREV's 1.51), months +12/−4 (same as WREV);
   - proxy: hist t 6.2, live60 t 2.25.

   So the proxy t 2.05 and much of the re-clear t come from trading bigger. That is a β question, already settled at
   β 0.10 / cap 180 by the R3 out-of-sample re-clear. It is not information from this candidate.
3. **Wind information alone is weak.** I took wrev ⊥ Ŝ (wrev with its projection on Ŝ removed; diagnostic only) at
   γ = −3:
   - re-clear live60 +247 (t 1.29), fresh +561 (t 1.56, ex5 −98);
   - proxy hist +35 (t 0.21), live60 t 1.65.
4. **Tails and holdout.**
   - Fresh ex-top-5 is negative: −178 €/d re-clear, −143 proxy.
   - Live60 re-clear without the top 10 days: −20 €/d (pre-fresh: −78).
   - The median day is positive (+180), but the edge sits in a few large days. 2026Q2 is −168, 2026Q4 (10 days) −79.
5. **Selection on the test data.** The screen that picked wrev (y ~ shm + x, live60 t −2.0, out_screen.txt) ran on
   live60 through 2026-10-17, so it already saw the fresh holdout. On top of that, the pre-registration covered
   6 PnL arms and about 8 screened features. The live and fresh numbers are therefore not clean OOS for choosing the
   feature. Walk-forward γ removes only the coefficient leak.
6. **Era splits** (rc = re-clear on live curves; px = proxy):

   | era | result |
   |---|---|
   | 20 MW (live20) | px +191, t 0.62 |
   | 60 MW (live60) | rc +312, t 1.51 |
   | 180 MW | no days on disk (krejzac cap 60) |
   | history, γ fitted on all data (wf_all) | −83, t −0.99 |
   | history, wf_all at cap 60 | t −1.87 |

   wf_all history is dragged down by an early noisy fit: γ = +3.3 from 2023-10-30 to 2023-11-28, −2007 €/d that month.

## Fix variants tried (before killing)
| variant | hist px | live60 rc | fresh rc | note |
|---|---|---|---|---|
| WREV wf_live (claimed) | 0 (by construction) | +312, t 1.51 | +400, t 1.31 | z 1.07 |
| fixed γ = −3, raw wrev | +529, **t 3.01** | +374, t 1.74 | +425, t 1.36 | nominal Tier B z 3.4, **but it is a size effect** |
| Ŝ × 1.048 (size only, no wind) | +561, t 6.20 | +180, t 1.93 | +156, t 0.88 | shows the confound |
| fixed γ = −3, wrev ⊥ Ŝ | +35, t 0.21 | +247, t 1.29 | +561, t 1.56 | the real wind information; z ≈ 0.9 |

The fixed-γ variant looks like a Tier B pass, but most of that comes from the hidden scale-up of Ŝ. A plain β bump
earns more history t without any wind information. Once the size part is removed, nothing passes.

Day-block placebo: wrev was permuted across days, keeping each day's hourly profile, then the walk-forward fit was
rerun 150 times. Live60 proxy t has mean −0.3, sd 0.93, and P(t ≥ 2.05) = 0.007. The permutation also breaks the
corr(wrev, Ŝ) link, though. So the placebo rejects "pure noise" but not "size effect"; point 2 shows the size effect
accounts for it.

## Recompute scripts
Temporary scripts /tmp/vw1.py … /tmp/vw6.py (not committed). They read data/dayside3_wind/{cand,hours}.parquet and
eval_res.pkl, and import eval.py's reclear/proxy/stats.

Verdict: **REFUTED / KILL as a live candidate.** If anyone revisits it, test only the Ŝ-orthogonal wind revision,
fitted walk-forward and judged against a size-matched control, never against the base book.
