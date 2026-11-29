# SF stage-1 refit: online refit of only the per-tech imbalance ridges (research only, nothing deployed)

**Verdict: FAIL, DON'T DEPLOY.**
- The arm picked on Jul–Sep (h21, live only) gives Oct+ **+235 k€ at t 0.89**, with **ex-top-5 −115 k€**.
- The same arm is much worse in Mar–Jul: **−1084 k€, t −2.16**.
- No arm in any mode reaches Oct+ t ≥ 2.
- The refit does not fix the imbalance forecast. Per-tech MAE moves by at most about 3%, and wind MAE improves by at most 1.2% (Oct+).

## Hypothesis
- The live v2 stage 1 (solar/wind/load imbalance ridges, frozen on 2023–24) is where the error starts, because the provider ranking inverted in 2025.
- The fix tested: refit only those three ridges daily, gate-causally, with recency weights on live rows.
- Everything else stays at the frozen live fit: thermal ridge, the c-mapping, the final ridge, the DA ridge and the lag-1 γ.

## Method (`walk.py`, then `eval.py` → `out.txt`)
- **Inputs.** Live gate frames come from research/sf60_refit2 (rebuilt briefs from GET caches /tmp/sfrefit and /tmp/sfrefit2; no new API calls were needed). Each frame is `strategy_v2.day_frame` plus realised fundamentals, giving 7800 live rows for 2025-01-01..11-21.
- **Training rows.** A live row enters the day-D fit only if its delivery is before D−1 12:00 UTC.
- **Weighted ridge.** Same as `v1.ridge_fit`, but with weighted mean/sd and Z'WZ + λI, λ = 50 (the live LAM). Live row weight is 0.5^(age/HL).
- **Archive prior.** Archive rows (2023–24, 17.5k) get weight A ∈ {0, 0.2}.
- **Arms.** HL ∈ {21, 45} d × A ∈ {0, 0.2}, refit daily.
- **Control.** The frozen live Ŝ_v2r, which is v2 with extras plus the lag-1 overlay.
  - It reproduces the VM log /tmp/sfvm/v2rb_shat.jsonl at **corr 1.0000, max |Δ| 6e-13** over 4104 h.
  - Against the local runs/live log (1104 overlapping h, Oct+) it reaches only corr 0.9992 (max |Δ| 4.1). The likely cause is small brief or feed differences at gate on the local bot.
- **Overlays.** The control and the arms use the same overlays.
  - **raw** = Ŝ_v2r with no v2rb drift, wind-level, thermal-nuc or v2rs ladder.
  - **shift** = raw plus the v2rb drift shift (K 0.5, hl 10, cap 15), computed on each series' own Ŝ history.
  - Wind-level, thermal-nuc and the v2rs ladder were not modelled in either mode.
- **Proxy PnL.** Same as sf60_refit/vs_live.py: q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02q².
- **Stats.** Δ = arm − frozen. t is the paired daily t. ex5 drops the 5 best Δ days.

## Results, raw (Δ k€, t, ex-top-5; frozen proxy: A 1373, B 83, OOS −334 k€)

| arm | A 03-15..07-30 | B 07-31..09-30 (pick window) | **OOS 10-01..11-21** | OOS wkday / wkend | OOS hit arm / frozen |
|---|---|---|---|---|---|
| h21 a0 | −1084, −2.16, −1607 | **+449, 1.24**, −142 | +235, 0.89, −115 | +304 / −70 | 0.497 / 0.463 |
| h21 a0.2 | +24, 0.13, −202 | +131, 0.63, −189 | −5, −0.05, −134 | +48 / −53 | 0.467 / 0.463 |
| h45 a0 | −541, −1.31, −1000 | +305, 0.93, −207 | +328, 1.31, −38 | +267 / +62 | 0.497 / 0.463 |
| h45 a0.2 | −8, −0.04, −256 | +102, 0.46, −221 | +30, 0.22, −148 | +48 / −18 | 0.475 / 0.463 |

## Results, shift

| arm | A | B | OOS |
|---|---|---|---|
| h21 a0 | −826, −1.83, −1344 | +435, 1.22, −124 | +290, 1.12, −65 |
| h21 a0.2 | −118, −0.65, −333 | +102, 0.55, −182 | −28, −0.29, −138 |
| h45 a0 | −492, −1.35, −919 | +286, 0.90, −211 | +366, 1.51, +2 |
| h45 a0.2 | −62, −0.30, −300 | +102, 0.47, −217 | +28, 0.20, −147 |

**Pre-registered pick on B.** The pick is h21 a0, the best B Δ; every arm has ex5 < 0 on B. On OOS it gives t 0.89 and ex5 < 0, and window A is far worse. **Fail on all three criteria.** The best OOS row after the fact (shift h45 a0: t 1.51, ex5 +2, A −492) would also fail.

## Per-tech imbalance forecast MAE (GW, actual − DA view)

| window | tech | frozen | h21 a0 | h21 a0.2 | h45 a0 | h45 a0.2 |
|---|---|---|---|---|---|---|
| A | solar | 1.140 | 1.235 | 1.132 | 1.181 | 1.130 |
| A | wind | 1.455 | 1.596 | 1.475 | 1.565 | 1.483 |
| A | load | 0.725 | 0.723 | 0.713 | 0.716 | 0.714 |
| B | solar | 0.997 | 1.148 | 0.985 | 1.069 | 0.981 |
| B | wind | 1.347 | 1.379 | 1.328 | 1.326 | 1.332 |
| B | load | 0.688 | 0.669 | 0.686 | 0.683 | 0.687 |
| OOS | solar | 0.658 | 0.709 | 0.641 | 0.700 | 0.633 |
| OOS | wind | 1.524 | 1.542 | 1.514 | 1.505 | 1.506 |
| OOS | load | 0.824 | 0.825 | 0.816 | 0.815 | 0.816 |

## Reading
- **The imbalance forecast barely improves.** Recency-weighted refits with gate-known features do not materially beat the frozen ridges. The A = 0.2 arms gain 1–4% MAE; the live-only arms are often worse because of variance.
- **So the inverted provider ranking does not seem to be exploitable** with this feature set at a 21–45 d horizon. The wind error (about 37% of spread error) looks like noise the providers themselves don't forecast, not a stale provider weighting.
- **The live-only PnL swings are not forecast gains.** The large swings for A = 0 (−1084 in Mar–Jul, +235..+449 later) come with worse MAE, so they reflect level and variance changes of Ŝ, not better imbalance forecasts.
- **The live-only arms help on the coin-flip OOS hit.** They raise it from 0.463 to 0.497, but without significance.
- **The c-mapping holds**, consistent with the diagnostics. A fix, if one exists, is not in stage 1.

## Rerun
`.venv/bin/python research/sf_stage1_refit/walk.py` (≈1 min; reads /tmp/sfrefit, /tmp/sfrefit2 caches; writes /tmp/sfstage1/pred.parquet), then `.venv/bin/python research/sf_stage1_refit/eval.py > research/sf_stage1_refit/out.txt`.
