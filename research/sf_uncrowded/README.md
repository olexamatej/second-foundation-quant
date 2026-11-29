# sf_uncrowded: reweight Ŝ' toward the parts the crowd does not trade (research only, nothing deployed)

**Verdict: no variant passes Tier A or Tier B. Keep the live book.**

- **Best candidate: V1 cons50**, Ŝ = sstr + 0.5·(rest + ov + drift) + th. Pre-declared and the simplest variant.
  - Positive in every window since 07-31: 07-31+ Δ +452k, t 2.12. Newest block L5 (2026-03-01..04-28) +1549 €/d, t 0.81.
  - It fails on history, hist t 0.26 with ex5 −138k. It also fails on the 20 MW live window L1, −3.4k €/d at t −2.82. The pooled live t is 0.05 and z 0.22.
- **The crowd-fitted V8 fixF tells the same story.** It is a ridge on fund = spread + 0.029·net, which gives weights sstr 0.94, rest 0.51, ov 0.63, drift 0, th 1.37. Result: 07-31+ t 2.22, L5 t 0.66, hist t −0.16, L1 t −3.14.
- **History disagrees, and legitimately so.** The 2023–24 history has no crowd. There, the consensus parts carry real skill: OLS on spread gives ov 1.61, rest 0.28, drift 0.57. So shrinking them costs money: 2024H2 −833 €/d for V1.
  - The improvement is a crowd-regime effect. It is visible only at 60 MW, which is what sf_r4_br predicts.
  - Under the pass rules that is "justified only by a recent window". Tier A/B cannot pass it, and I do not propose it.
- **It is composition, not size.** The 60 MW cap binds, so V1's mean |q| on 07-31+ traded hours is 56.9 against 57.3 for the base.
  - A uniform Ŝ'·0.88 with the same mean |q| gives −7 €/d (t −0.30) on 07-31+.
  - V1 raises corr(Ŝ, spread) from 0.081 to 0.113 in L4 and from 0.098 to 0.126 in L5. Against fund, corr goes from 0.256 to 0.287 in L4.

## Setup (`eval.py`, output `out.txt`)
- **Panel**: sf_conf_size `features.py` / `table.py` features, with the live part extended to 2026-04-28. The extension (`features.py live 2026-02-28 2026-04-29`) used caches that were already fresh, so I made **no API calls**.
  - 1032 complete days: hist 549; live L1 90, L2 121, L3 93, L4 120, L5 59.
  - The parts add up exactly to the live Ŝ' (asserted): sstr + rest + ov + drift + th = Ŝ'.
- **Ŝ_new** = a·sstr + b·rest + c·ov + d·drift + e·th, with every model part frozen.
- **Live proxy**: q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02q², with hours 00-05 UTC flat as in the live `NIGHT_OFF_UTC`.
- **History**: the 550-day gate engine, as in sf_r3/arch_eval and sf_conf_size/eval.
  - DA-curve re-clear plus self-impact 0.0195, `strategy_v2rs.ladder` (v2rs + H13), 60 MW, 10 orders, hours 00-05 flat.
  - The base without night-off reproduces 8258.5k (sf_r3 `on` 8259.2k ✓). The night-off base is 6294.4k.
  - History has no thermal term, so `th` weights do not enter history.
- **Scoring**: Δ = variant − base, paired daily. z = (t_hist + t_live)/√2. Live means all of 2025-01-01..2026-04-28.
  - Tier B's "catastrophic" check: worst live window below −2000 €/d.

## Pre-declared variants (8, fixed before the first run; the count is 8)
| # | a sstr | b rest | c ov | d drift | e th | idea |
|---|---|---|---|---|---|---|
| V1 cons50 | 1 | .5 | .5 | .5 | 1 | halve every consensus part |
| V2 strth | 1 | 0 | 0 | 0 | 1 | only the uncrowded parts |
| V3 str150 | 1.5 | 1 | 1 | 1 | 1 | structural ×1.5 |
| V4 nodrift | 1 | 1 | 1 | 0 | 1 | small tweak: drop drift |
| V5 th2 | 1 | 1 | 1 | 1 | 2 | thermal ×2 (history-blind) |
| V6 wfS | WF | | | | | walk-forward ridge toward 1, target spread |
| V7 wfF | WF | | | | | **crowd variant**: same, target fund = spread + 0.029·net |
| V8 fixF | .94 | .51 | .63 | 0 | 1.37 | **crowd variant**: one ridge on fund over 07-31..01-27, frozen |

How the ridges are fitted:
- **Objective**: w = argmin Σ(y − Xw)² + Σ λ_j(w_j − 1)², with λ_j = 1·n·max(var x_j, 1).
- **Fit set**: hours 06-23 only, no intercept, w clipped to [0, 2].
- **Walk-forward window**: the last 120 days with a target, up to D−2.
- **wfF target**:
  - spread before 2025-05-16 (no decoded net there; history has no teams);
  - fund on 05-16..01-27, where the decoded net exists;
  - no target after 01-27, so the window freezes on the last 120 fund days.
- **V8** is in-sample on L3/L4 (07-31..01-27). For V8, only history, L1, L2 and L5 are out of sample.

## Results
| cand | hist Δk (t, ex5k) | live Δk (t) | L1 t | L2 t | L3 t | L4 t | 07-31+ Δk (t) | **L5 newest** €/d (t) | z | tier |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 cons50 | +61 (0.26, −138) | +15 (0.05) | −2.82 | −0.79 | 1.15 | 1.61 | +452 (**2.12**) | +1549 (0.81) | 0.22 | ✗ |
| V2 strth | −561 (−1.25, −869) | +115 (0.21) | −2.68 | −0.56 | 1.37 | 1.68 | +803 (1.98) | +656 (0.19) | −0.73 | ✗ |
| V3 str150 | −23 (−0.14, −189) | −28 (−0.13) | −2.55 | −0.67 | 1.43 | 1.08 | +287 (1.95) | +1234 (0.90) | −0.19 | ✗ |
| V4 nodrift | −182 (−0.95, −348) | −129 (−0.75) | −2.50 | −0.50 | 1.63 | 0.95 | +107 (0.92) | −695 (−0.50) | −1.20 | ✗ |
| V5 th2 | 0 (n/a, history-blind) | +7 (0.09) | −0.16 | 0.06 | −0.16 | 0.90 | +7 (0.27) | −145 (−1.00) | n/a | ✗ |
| V6 wfS | +28 (0.15, −177) | +380 (**1.26**) | −1.19 | 1.64 | −0.37 | 1.26 | +308 (1.12) | +1487 (0.50) | **0.99** | ✗ |
| V7 wfF | +28 (0.15, −177) | +224 (0.97) | −1.19 | 1.52 | −1.63 | 1.14 | +154 (0.82) | +1443 (0.67) | 0.79 | ✗ |
| V8 fixF | −45 (−0.16, −281) | −82 (−0.28) | −3.14 | −0.93 | 1.40* | 1.71* | +441 (2.22*) | +1206 (0.66) | −0.31 | ✗ |

\* in-sample for V8.

History engine Δ €/d by half-year:
- V1: +130 / +1042 / −833
- V2: +105 / −87 / −3086
- V6/V7: +534 / +648 / −1031

V6 and V7 are identical in history and L1, because fund = spread there.

What the walk-forward ridge learns (mean weights, `out.txt`):
- **On spread (V6)**: rest goes 0.84 (L1) → 0.25 (L4) → 0.04 (L5); drift goes to 0 from L3; ov goes 1.21 → 0.30. sstr stays at 0.63–0.90.
- **On fund (V7)**: the shrink is milder. In L5 it is rest 0.43, ov 0.45, drift 0, th 1.58.
- **Raw OLS on the 60 MW net window**: on fund, sstr 0.87, rest 0.19, ov 0.26, drift −1.58, th 2.23. On spread, sstr 0.38, rest −0.29, ov −0.44, drift −2.5, th 2.92.

Both fits agree with the hypothesis:
- sstr and th keep their weight;
- rest, ov and drift lose theirs;
- drift goes negative even on the crowd-cleaned target.

## Reading
1. **The hypothesis holds in direction, but only inside the crowd regime.** Every consensus-shrinking variant (V1, V2, V3, V8) is positive in L3, L4 and L5 and negative in L1 and L2. L1 and L2 were 20 MW live, where the crowd tax was a third as large. All four are flat to negative on the crowd-free history.
   - The sign flips exactly where sf_r4_br says the tax switched on (cap 20 → 60 MW on 07-31). That is consistent evidence for the mechanism.
   - Under the pass rules it is still a recent-window result. L3 and L4 were also the windows in which sf_r4_br and sf_conf_size formed the hypothesis.
2. **Only L5 is clean out of sample.** It is positive for V1, V2, V3, V6, V7 and V8, at t 0.2–0.9. That is weak support, not proof.
3. **V6 wfS is the only rule that does not need a regime label.** It is the walk-forward ridge on spread. It has the best z (0.99) and the best live t (1.26), its worst window is only −1.0k €/d (L1), and it is the only variant positive in L2. It still loses in 2024H2 (−1031 €/d), and history t is 0.15.
4. **No drift (V4) is not the answer.** It is negative in history, L1, L2 and L5. The walk-forward ridge pushes drift to 0, but dropping drift as a fixed rule does not pay.
5. **Thermal ×2 (V5) does nothing.** The thermal term is too small and too sparse to move the book, and L5 is −145 €/d.

## Best candidate and the evidence it needs
**V1 cons50, gated on the cap**: apply it only when the round's per-product limit is ≥ 60 MW.

Why the gate is legitimate:
- The cap is a published game parameter known at the gate, not a fitted window. The crowd tax scales with it (K·net, with sd net ∝ cap).
- With the gate, the history and L1/L2 losses are outside its domain by construction. That is also exactly why history cannot test it. This is a Tier L (live-only) question, and per the pass tiers it is **not** proposable on current evidence.

Evidence it would need:
1. **Fresh out-of-sample 60 MW days after 2026-04-28 (L6).** L5 alone gives +1549 €/d with daily sd ≈ 14.7k. Reaching t ≥ 2 on fresh data alone would take about 360 days at that effect size, which is not realistic before the hackathon ends.
   - A more practical bar: pooled 07-31+ stays ≥ 2.0 **and** L5 ∪ L6 is ≥ 1.5, over about 120 more days.
2. **A re-clear with the H13 ladder on post-09-03 curves.** The proxy ignores the ladder and the limit placement, and no 60 MW curves after 2025-09-03 are cached.
3. **Actual-fill replay**: halve the consensus parts on pnl.jsonl hours since 11-01. This was not run here, because component Ŝ for traded hours would need the store-exact drift.
4. **A paired check against the leaders' recorded books** over the same days, as for lag1. Partial check done here: V1 flips the side on 7.0 % of 07-31+ traded hours, and the mean Ŝ barely moves (3.2 → 3.1), so the gain is not a level bet. It comes from the ~7 % of hours where the consensus outweighs the structural and thermal parts.

No bot/ patch, because nothing passed. If it ever does, the change belongs in `strategy_v2rb.decide`, where the spread is composed. That function only sees Ŝ_v2r as one number, so the patch would also need `_v2r_core` to expose sstr / rest / ov. That is not minimal, which is one more reason to wait for the evidence above.

## Files
- `eval.py`: panel, the 8 variants, walk-forward and fixed ridges, live proxy plus history engine. Writes `results.csv` and `out.txt`, plus `out/` (S_all.parquet and hist_S.parquet; git-ignored).
- `control.py`: post-hoc and **not tier-eligible**. Size-matched uniform shrink, corr/hit by window, fund corr. Writes `out_control.txt`.
- Run order:
  1. `../sf_conf_size/features.py live 2026-02-28 2026-04-29 /tmp/sfun/live_ext.parquet` (needs /tmp/sfcs/{arch,live}.parquet)
  2. `eval.py`
  3. `control.py`
