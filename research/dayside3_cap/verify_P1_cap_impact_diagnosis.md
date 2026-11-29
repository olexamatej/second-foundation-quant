# Adversarial verify: P1 cap-impact diagnosis (dayside3_cap, commit 4670f28)

Claim: daily R_res ≈ b0 − κ·cap·shm, κ fit on 20 MW only, the out-of-era 60 MW prediction holds on 60a and fresh 60f,
and the effect runs through decoded field volume. It is a diagnosis, not a trading change.

**Verdict: NOT REFUTED on the core P1 number. The "mediated by field volume" part is overstated. The 180 MW
extrapolation depends on the model.** Nothing here can be traded, so no live change follows from it.

Read-only. No game API calls, nothing under bot/ touched. krejzac mirror re-fetched (incremental): it now runs to
2026-11-24, which adds 31 new settled 60 MW days (2026-10-23..11-22, called "60g" below) and 2 days at 180 MW.
I rebuilt the hourly frame with research/dayside3_cap/build.py, pointing OUT at a scratch dir; the candidate's data/
was not touched. Scripts are in /tmp/vp1 and were not committed.

## Recomputed key number (daily 06–23, n≥17; 7-day moving-block bootstrap instead of the iid day bootstrap)

| era | n | b = slope R_res\|shm | 95 % | ex-top-5-influence | y\|shm |
|---|---|---|---|---|---|
| hist | 549 | +0.079 | [+0.025, +0.131] | +0.057 | 0.85 |
| 20 MW Jan–Apr 2025 | 120 | −0.096 | [−0.156, −0.019] | −0.149 | 0.77 |
| 20 MW May–Jul 2025 | 91 | −0.228 | [−0.316, −0.124] | −0.226 | 0.29 |
| 60a (..2026-08-25) | 386 | −0.628 | [−0.691, −0.560] | −0.639 | 0.33 |
| 60f (08-26..10-22) | 57 | −0.641 | [−0.853, −0.439] | −0.678 | 0.14 |
| **60g (10-23..11-22, new, unseen by the candidate)** | 31 | **−0.465** | [−0.657, −0.375] | −0.456 | −0.65 |
| 180 MW | 2 | – | – | – | – |

κ̂ = 0.0105/MW, predicted b_60 = −0.550, band [−0.744, −0.324]. This matches the candidate's figures (−0.550,
[−0.764, −0.335]). 60a, 60f and the new 60g all fall inside the band. HAC (lag 7) slope SEs are 0.028, 0.033,
0.033 and 0.106 (hist, 20, 60a, 60f), so the era differences are many SEs wide. Dropping the 5 most influential days
per era changes no conclusion. With the 20 MW ex-top-5 κ, the predicted b_60 is −0.68, still inside.

## Checks

- **Look-ahead.** None that matters. In a diagnosis R_res is the outcome variable. Ŝ is the gate-time Ŝ: logged
  shat_final, plus the r3_OOS recompute up to 08-25. The overlap check gives mean |Δ| 0.72 and max 21.8, so "equals
  logged" is only approximately true. Nothing is fitted on 60 MW data. The structural map c is the archive fit, so
  hist R_res is in-sample, which slightly affects the anchor b_hist. Live R_res is out-of-sample.
- **Leakage / not blind.** The pre-registration says round 2 already knew the 20→60 ratio. For 60a the "prediction"
  is therefore effectively in-sample. The model form (anchor b0 = b_hist) was chosen after seeing that ratio. The
  alternative anchor b0 = 0 with all 20 MW days predicts −0.39 [−0.56, −0.19], and 60a falls outside that band. Only
  60f and 60g are new data, and they test whether the 60 MW level persists, not whether the effect scales with the cap.
- **Robustness of the scaling.** Within the 20 MW era the slope is not constant: about 0 in Jan–Apr and −0.23 in
  May–Jul, at the same cap. So the dose is cap × field maturity, not cap alone (a time confound). Even so, every 20 MW
  sub-split I tried (all, early, late) puts 60a/60f/60g inside its band. The late-20 MW split with anchor 0 fits
  exactly (−0.68), and the 60/late-20 ratio is ≈ 3. Within 60 MW the slope is flat by quarter (−0.57, −0.51, −0.64,
  −0.59, −0.61) for 15 months. The scaling with the cap is real at roughly 1:1 (exponent ~0.8–1.3 is compatible).
- **180 MW prediction.** It depends on the model. The 20 MW split moves it from −1.50 (early) to −1.81 (all) to
  −2.69 (late); a saturating field gives −0.63. Only 2 settled 180 MW days exist (checker needs ≥ 10). Do not use
  the −1.81 figure as a point forecast.
- **"Mediated by decoded field volume".** Overstated. The pre-registered P4 day-level prediction from the 20 MW
  hourly K̂ fails on 20, 60a and 60f (all outside the band; it under-predicts by about 40 %). The support comes only
  from post-hoc P4b: R_D ~ shm + crowd_D, where crowd_D correlates with Ŝ at about 0.7 and is realised after the gate.
  Absorbing shm in that regression is close to mechanical. Wording should be "consistent with field volume", not
  "mediated".
- **Multiple testing.** P1 was declared primary in advance. The OR-gate (P1 or P4) and the P2 within-day result
  (outside the band) are mixed, but P1 alone carries the verdict, and it replicates on 60g.
- **Current bot / re-clear / Tier A-B / ex-top-5 PnL.** These do not apply to P1, since it has no PnL. P5 (price-shift
  fixes on β 0.10, cap 180) are all KILL in the candidate's own run; not re-verified here.
- **Killed shrink rerun?** No. P1 changes no sizing.

## Bottom line

Keep P1 as a diagnosis. The day-level R_res slope scales about linearly with the cap: 20 → 60 MW gives a factor of
about 3, and the 60 MW level −0.6 holds on 31 new days. Correct the description: mediation is unproven (P4 failed as
pre-registered); the effect also grew within the 20 MW era (it is not cap alone); the 180 MW number has a range of
−1.5 to −2.7, or −0.63 if the field does not scale. Note: in 60g, y|shm is −0.65 on 31 days. That is a recent window,
so no decision should rest on it, but it points the way the 180 MW scaling story predicts. Re-run check180.py once
there are ≥ 10 settled 180 MW days with logged Ŝ.
