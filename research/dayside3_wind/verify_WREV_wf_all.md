# Adversarial verification: WREV_wf_all (commit 0f8a437)

Research only. No game API calls, nothing under bot/ edited, no live change. Script: `verify_WREV_wf_all.py`,
output: `out_verify_WREV.txt`. (wf.py was re-run once; it is deterministic, and cand.parquet is unchanged: max diff 7e-15.)

## Recomputed headline (independent re-clear, β = 0.10, cap 180, `st.beta_ladder`, asserted `SIZE_BETA == 0.10`)
All of the candidate's numbers reproduce exactly:

| slice | Δ €/d | t | ex-top-5 | notes |
|---|---|---|---|---|
| hist px (549 d) | −83 | −0.99 | −162 | 2023H2 −339 (t −2.06); 2024 +46 (t +0.55) |
| live20 px (211 d) | +207 | +1.27 | +31 | |
| live60 rc (394 d, incl. fresh) | +190 | +1.66 | +74 | months +12/−4, halves +1.08/+1.24 |
| live60 rc pre-fresh (348 d) | +178 | +1.40 | +47 | |
| fresh rc 2026-08-26..10-11 (46 d) | +282 | +1.45 | **−102** | ex-top-5 negative |
| 180 MW era | none | | | no 180 MW day on disk |

Tiers as pre-registered: Tier A fails (t_hist −0.99). Tier B fails (signs differ; z = (−0.99 + 1.66)/√2 = **+0.47**).
**As specified, WREV_wf_all is not a pass.** The PROMISING label holds only as "worth a fix", not as deployable.

## Look-ahead / leakage: none found
- Vintages v19 (D-2 19:00), v11 (D-1 11:00). build.py keeps only exact lags 29 h / 13 h and filters create_date ≤ gate.
  Live files assert this too.
- γ refits use days ≤ D−2 (asserted). Spread of D−2 is fully settled before D−1 12:00 (the bot already uses D−1 00..11).
- krejzac data enters only as the realised price/spread **outcome** in re-clear and as a fallback realised spread for
  training days ≤ D−2. It is never a feature. (Day D−2 is complete in the mirror before the D−1 gate.)
- Re-clear base Ŝ equals the logged/record Ŝ exactly (max diff 0). Our orders are stripped from the curves.
- Placebo check (wrev of the same hour 7 days earlier, same γ path): rc live60 +44 (t +0.38), proxy live60 −18. Null,
  as it should be, so the effect is hourly information, not an artefact of the harness.

## Not a rerun of a killed shrink
The tilt agrees in sign with Ŝ in 54% of hours and opposes it in 36%. corr(add, Ŝ) = +0.24. Median |γ·wrev|/|Ŝ| = 3.7%.
It is a small hourly tilt, not a cut to the day book.

## The "history sign flip" is an artefact of the warm-up fit
- The first walk-forward fit (2023-10-30, about 120 days of training) gives γ = **+3.29**, the wrong sign. Every later fit
  is negative (−0.5 to −2.5). All of the history loss is in 2023H2 (t −2.06). 2024 is +46 (t +0.55).
- In-era OLS γ (spread ∼ 1 + Ŝ + wrev): hist −0.56, live20 −3.07, live60 −3.20. The sign is the same in every era, and it is
  the economic prior (an upward wind revision means lower spread). Only the size grows on live.
- The proxy is roughly linear in γ, so for any fixed γ < 0 the t-stat is the same:

| fix variant (gate-legal) | hist px | live20 px | live60 rc | fresh rc | Tier |
|---|---|---|---|---|---|
| wf_all, min 180 training days (skips the γ>0 fit) | +30 (t +0.53) | +207 (+1.27) | +190 (+1.66) | +282 (+1.45) | fails A and B (z 1.55) |
| γ = −1 fixed (sign from prior) | +180 (**t +3.07**, ex5 +131, halves +2.15/+2.20) | +261 (+2.11) | +125 (**+1.70**, ex5 +47) | +147 (+1.40, ex5 −37) | **A nominal**; B z = 3.37 |
| γ frozen at the history fit −0.56 (proxy only) | +100 (t +3.08; in-sample) | +146 (+2.12) | px +91 (+2.33) | px +84 (+1.45) | — |

## Caveats against the fix (why this is not a deploy recommendation)
- The γ = −1 variant was chosen after seeing the walk-forward path. The sign is a priori, and the t-stat does not depend on
  |γ|, but this is still a post-hoc arm. Counting the 6 pre-registered arms and these 3 probes, the live t of 1.70 is
  not significant on its own. History t +3.07 is the strong leg, and it is proxy-only (there is no re-clear on history).
- The edge is small: +125–190 €/d on a base of about 4.9–5.1 k€/d (2–4%). The fresh holdout is positive, but its ex-top-5 is
  negative (−37 to −102), so a few days carry it.
- There is no 180 MW data. Re-clear at cap 180 runs on curves from a field capped at 60 MW, so crowd impact at 180 MW is
  untested (see dayside_SYNTHESIS: the R_res step scales with cap).

## Verdict
WREV_wf_all **as specified** fails Tier A and Tier B, so it is refuted as a pass, and its stated explanation (a sign flip
on history) is wrong. The cause is the 2023Q4 warm-up fit. The underlying signal, −wrev (v11 − v19), is gate-legal,
consistent in sign in every era, and not a shrink. A fixed-negative-γ fix nominally meets Tier A (hist t +3.07, live rc
+125 t +1.70, ex5 > 0). Status: PROMISING-fix. It needs a fresh pre-registered re-test of the fixed-γ arm before any live
proposal. No live change.
