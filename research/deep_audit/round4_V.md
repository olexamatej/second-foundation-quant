# Round 4 — V: adversarial verification of β=0.10 conviction sizing (cap 180) against the HB14 baseline

Author: V (read-only research sub-agent), 2026-11-29 ~02:55 UTC. Nothing under `bot/` edited, no commits, no service touched.
Scripts: `research/deep_audit/r4_V/{verify_beta.py, cap_sweep.py}`; HB14 sources restored from git (`1a93120^`) into
`r4_V/hb14_src/`. Full output: `/tmp/r4_V/verify.txt`, `/tmp/r4_V/verify_beta.csv`.
Frame: `r3_OOS/out/hours_base.pkl` (read-only), `r3_N3/common.py` with `NH = r3_OOS/out`. All PnL is **REPLAY**
(re-clear on live curves, K_self 0.0195, HAC t on paired daily Δ). Crowd worlds are **PROXY**.

## Headline

1. **β=0.10 is already live.** Commit `3ae1c1e` (02:34:59 UTC) sets `SIZE_BETA = 0.10` and `QMAX_MW = None`.
   `pnl.jsonl` rows from 02:38 UTC carry the strategy name `…-nonight-b0.1-hb14`. Until 03:00 the game cap is 60, so
   live is "β at cap 60". At 03:00 it becomes β at cap 180, with no QMAX clamp. This is a post-deploy check.
2. **Against the correct baseline (live H13 ladder, Q60, HB14 anchor), the gain shrinks and fails the pre-registered rule.**
   - Holdout 04-26..08-25 (95 d): **+3,230 €/d, t 2.03, ex-top-5 +21k**, Δ>0 on 62% of days, months `-++++` (April −4.4k/d).
   - In-sample 07-31..04-25 (253 d): **+584 €/d, t 0.62, ex-top-5 −145k**.
   - The brief's rule needs in-sample t ≥ 2 and ex-top-5 > 0 in both windows, so this **fails**. The holdout
     ex-top-5 rests almost entirely on 07-11 (+92k) and 07-06 (+87k).
   - Against the pre-HB baseline I reproduce the OOS report exactly: +4,660 €/d, t 3.03. **About 1.4k €/d of that
     claimed gain overlaps with HB14.**
3. **The overlap is not the limit-price channel. The whole gain is size.**
   - β volumes at live-ladder prices: +3,245 €/d (t 2.04).
   - Live volumes at β prices: −70 €/d.
   - Why price barely matters: a change in q moves a limit by only 2·K·(i−½)·q/m ≤ ~1 €/MWh. HB14's shift is
     |21.8| €/MWh on the holdout.
   - Where the overlap comes from: HB14 earns most in small- and mid-|Ŝ| hours, which β shrinks. HB14 is worth
     +2,392 €/d on the Q60 book but only +961 €/d on the β book.
4. **Crowd stress: the gain disappears in the ×3-linear world**, which is the world the 03:00 cap jump for all 21 teams could create.
   - γ 0.62 (×3lin): holdout −179 €/d (t −0.11), in-sample −1,056 €/d (t −1.12).
   - γ 0.42 (×3): holdout +921 €/d (t 0.60), in-sample −527 €/d.
5. **The tail gets worse.** Daily PnL level, β cap-180 + HB14 vs live Q60 + HB14:
   - Holdout worst day −105k vs −82k; p05 −49k vs −44k.
   - In-sample worst day −199k vs −131k.
   - Worst paired Δ day: −62.6k on 2026-06-08.
6. **No bug or look-ahead found** in `fn_beta`, the frame or the masks. It matches live `beta_ladder` (see §4). The
   problem is the baseline, not the code.

## 1. HB14 baseline (REPLAY)

Paired daily Δ vs the stated baseline at K 0.0195 and world ×1.

| arm | baseline | IS €/d (t) | IS ex5 | HO €/d (t) | HO ex5 | HO months | HO mean \|MW\| |
|---|---|---|---|---|---|---|---|
| LIVE Q60 + HB14 | Q60, no HB | +968 (2.82) | +133k | +2,392 (1.89) | +59k | +++++ | 48.9 |
| β180, no HB (OOS claim) | Q60, no HB | +1,093 (1.22) | −10k | **+4,660 (3.03)** | +140k | +++++ | 41.0 |
| β180, no HB | **LIVE Q60 + HB14** | +125 (0.13) | −251k | +2,269 (1.23) | −64k | -++++ | 41.0 |
| **β180 + HB14 (= live from 03:00)** | **LIVE Q60 + HB14** | **+584 (0.62)** | **−145k** | **+3,230 (2.03)** | **+21k** | **-++++** | 44.5 |
| β60 + HB14 (= live right now) | LIVE Q60 + HB14 | −866 (−1.41) | −396k | −178 (−0.22) | −109k | --+-+ | 34.6 |
| Q180 + HB14 (full cap) | LIVE Q60 + HB14 | +1,770 (0.51) | −328k | +2,429 (0.40) | −534k | ++-+- | 135.5 |

- K robustness, β180 + HB14 vs LIVE: holdout t 2.10 at K 0.0087 and t 1.98 at K 0.028.
- Exact-rebuild hours only: in-sample +940 €/d (t 1.02); holdout +3,308 €/d (t 2.11, ex5 +28k).
- HB14 coverage: the inferred anchor matches D̂ + g7 on 87.6% of holdout hours. In-sample it is only 55.9%, because
  the D̂ log starts around 2025-11. Hours that don't match keep shift 0, as in `sf_r8_hf/reclear.py`, so the
  in-sample run understates HB14 for Aug–Oct.
- Levels, live Q60 + HB14: in-sample +4,366 €/d (t 2.29); holdout +4,497 €/d (t 1.38).

## 2. Decomposition: size vs price (REPLAY, holdout, vs LIVE Q60 + HB14)

| arm | €/d (t) | ex5 |
|---|---|---|
| full β (β volumes, β prices) | +3,230 (2.03) | +21k |
| β volumes, live-ladder Q60 prices | +3,245 (2.04) | +22k |
| live Q60 volumes, β prices | −70 (−1.76) | −10k |

In-sample the pattern is the same: +603 (0.64) for β volumes at live prices, −63 for live volumes at β prices.

**The gain is 100% size.** Holdout Δ by |Ŝ| bucket, €/d:

| \|Ŝ\| bucket | <5 | 5–13 | 13–23.4 | 23.4–30 | 30–70 | ≥70 |
|---|---|---|---|---|---|---|
| holdout Δ €/d | −160 | −308 | +289 | +189 | **+2,467** | +752 |
| live mean MW | 31 | 44 | 53 | 58 | 59 | 60 |
| β mean MW | 4.5 | 17 | 41 | 66 | 103 | 180 |

In-sample the 30–70 bucket gives +1,430 €/d, but the <23 buckets lose −866 €/d.

## 3. Crowd stress and tails (PROXY / REPLAY)

β180 + HB14 vs LIVE Q60 + HB14:

| world | IS €/d (t) | HO €/d (t) | HO ex5 |
|---|---|---|---|
| ×1 | +584 (0.62) | +3,230 (2.03) | +21k |
| ×2, γ .31 | −236 (−0.26) | +1,525 (1.00) | −95k |
| ×3, γ .42 | −527 (−0.58) | +921 (0.60) | −139k |
| **×3lin, γ .62** | **−1,056 (−1.12)** | **−179 (−0.11)** | −218k |

- Level worst / p05 at ×1: holdout −105.5k / −48.7k (live −81.6k / −44.1k); in-sample −198.7k / −40.5k (live −131.4k / −45.8k).
- At ×3lin both books lose money on the holdout: live −6.9k €/d, β −7.1k €/d.
- Post-hoc cap sweep (`cap_sweep.py`, NOT pre-registered, selected on the holdout, information only). β + HB14 vs LIVE:

| β cap | HO ×1 €/d (t) | IS ×1 €/d (t) | HO ×3lin €/d | IS ×3lin €/d |
|---|---|---|---|---|
| 60 | −178 | −866 | +1,197 | +641 |
| 90 | +1,609 (1.74) | −61 | +118 | −530 |
| 120 | +2,512 (2.02) | +328 | −335 | −988 |
| 180 | +3,230 (2.03) | +584 | −179 | −1,056 |

  No cap passes in-sample. The higher the cap, the more crowd-fragile the book.

## 4. Bugs and look-ahead

- **`fn_beta` (`r3_OOS/run_oos_eval.py:378`) matches live `bot/strategy.py:beta_ladder`:**
  - same q = min(cap, β|Ŝ|/2K);
  - same 5 + 5 split with FRAC 0.5;
  - per-half tranche count m from `_tranches`;
  - aggressive half at WEAK_OFF 10 if |Ŝ| < 13, else OFF 20; passive half at off 0.
  - `common.reclear_book` forces `rs.WEAK_S = 13`. Live is `WEAK_S=13`, `FRAC=0.5`, `OFF=20`, `WEAK_OFF=10`, n=10
    (I asserted all of these at runtime).
  - My independent `split_book` reproduces `rs.ladder` exactly on sampled hours and reproduces the OOS +4,660 / t 3.03 to the euro.
- **Look-ahead:** none found.
  - `fn_beta` uses only the rebuilt Ŝ and the inferred anchor d, which is the anchor the live book used.
  - Holdout masks are date-string comparisons on `day`, with 08-26..08-29 excluded because their feeds are missing.
  - The HB14 shifts are causal: t + 1 h ≤ gate, over 14 days.
- **Model risks, not bugs:**
  1. K_self 0.0195 is a linear own-impact estimate made at ≤ 60 MW. β puts 100–180 MW exactly on the hours that
     carry the gain, so a convex impact would cut the gain.
  2. The Ŝ rebuild is 88.7% exact on the holdout. The exact-only result is similar (+3.3k, t 2.11).
  3. Sub-1 MW tranches occur: live minimum order 0.81 MW. They are accepted today, and no reject field appears in `pnl.jsonl`.
- **The real defect is the baseline.** The OOS PASS was measured against Q60 without HB14. The commit comment in
  `bot/strategy.py` (+4.8k €/d, t 3.16) uses the same wrong baseline.

## 5. Implementation (already in the tree; no edit needed for either path)

- **Current code:** `bot/strategy.py`.
  - `recording_ladder` first clamps `cap_mw` to `QMAX_MW`, if set.
  - It then calls `beta_ladder(s_hat, d_hat, cap_mw, …)` when `SIZE_BETA` is set.
- **HB14 interaction:** HB14 enters upstream, in `strategy_v2rd.book`. It passes `d_hat + _HOUR_SHIFT[hour]` to
  `v2.ladder_for_product`, which ends at `recording_ladder`. So β sizes around the HB14-shifted anchor, the same as
  the "β180 + HB14" arm. `shat_final.jsonl` logs the shifted d_hat.
- **QMAX interaction:** `QMAX_MW = 60` together with `SIZE_BETA = 0.10` gives "β60 + HB14". That is **worse than
  plain Q60 + HB14** (−866 €/d in-sample, −178 €/d holdout), so don't use it as a hedge.
- **Rollback to the verified baseline:** two constants in `bot/strategy.py`, `SIZE_BETA = None` and `QMAX_MW = 60.0`.
  - Both are hot-reloaded through the selector.
  - The NAME becomes `…-nonight-q60-hb14`.
  - Making the change is the user's decision; I did not touch it.
- If the user keeps β anyway, the one cheap guard is a β cap of 120 (post-hoc only): about 0.7k €/d less on the
  holdout at ×1, a smaller tail (−94k vs −105k), and the same crowd fragility.

## Verdict

β=0.10 at cap 180 is positive in expectation at a static crowd: +0.6k €/d in-sample, +3.2k €/d holdout vs live Q60 +
HB14. But it fails the pre-registered pass rule against the correct baseline (in-sample t 0.62, ex-top-5 −145k), it is
a big-change Tier-A item, its gain goes to zero or below under ×3-linear crowd scaling at the moment every team gets
180 MW, and its worst day is about 1.3–1.5× worse. It is live already, so the decision is whether to roll it back.

DO-NOT-DEPLOY (roll back to `SIZE_BETA = None`, `QMAX_MW = 60.0`, keep HB14 — user's call)
