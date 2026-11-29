# R2V1: R2-only re-clear of cons-m (V1), tilt3, C6 conf-size, F20 and their combos

Research only. Nothing under `bot/` was touched, nothing was committed, and nothing was written to note-mcp.

- **Scripts:** `research/deep_audit/r2v_R2V1/reclear.py` and `research/deep_audit/r2v_R2V1/analyse.py`.
- **Scratch output:** `/tmp/r2v_R2V1/` (`hourly.csv`, `table.csv`).

## Headline (REPLAY, paired daily Δ vs the live H13 book, K 0.0195, 226 days 2025-07-31..2026-04-07)
| cand | 60 MW €/d (NW t) | 60 ex-top-5 | 60 blocks + | 180 MW €/d (NW t) | 180 ex-top-5 | 180 blocks + | R2 verdict (t≥2 & ≥3/3 blocks) |
|---|---|---|---|---|---|---|---|
| cons25 (m 0.25) | +1744 (2.02) | +100k | 3/3 | +5933 (2.50) | +522k | 3/3 | pass (both caps, barely at 60) |
| **cons50 (V1)** | +1037 (1.94) | +50k | 2/3 | +3997 (2.66) | +393k | 3/3 | 60 fail, 180 pass |
| cons75 (m 0.75) | +565 (2.38) | +39k | 3/3 | +1905 (2.40) | +175k | 3/3 | pass (both) |
| tilt3 | +399 (1.62) | +24k | 3/3 | +1230 (1.30) | +26k | 3/3 | fail (t) |
| tilt3 on long days, gate-legal (day-mean Ŝ>0) | +185 (1.16) | −3k | 2/3 | +126 (0.19) | −152k | 1/3 | fail |
| tilt3 on long days, gate-legal (trailing 7-d spread>0) | +73 (0.48) | −26k | 2/3 | +258 (0.39) | −159k | 2/3 | fail |
| tilt3 on long days, ORACLE (ex-post, not tradable) | +1212 (7.19) | +208k | 3/3 | +5195 (8.50) | +923k | 3/3 | n/a (look-ahead) |
| C6q (sf_conf_size form, m on q) | +78 (2.30) | −0k | 3/3 | +821 (1.95) | +40k | 3/3 | 60 pass on t, €-nil; 180 fail |
| C6c (m on the cap) | +412 (1.71) | +3k | 3/3 | +1050 (1.80) | +10k | 3/3 | fail |
| F20 | +17 (0.14) | −31k | 2/3 | +92 (0.29) | −86k | 2/3 | fail |
| cons50+F20 | +1070 (2.04) | +50k | 2/3 | +4135 (2.73) | +416k | 3/3 | 60 fail (blocks), 180 pass |
| cons50+C6c | +1098 (1.90) | +51k | 2/3 | +4029 (2.58) | +374k | 3/3 | 60 fail, 180 pass |
| F20+C6c | +422 (1.75) | +7k | 3/3 | +1134 (1.83) | +31k | 3/3 | fail |
| tilt3+F20 | +459 (1.71) | +28k | 3/3 | +1291 (1.26) | −0k | 3/3 | fail |
| cons50+tilt3 | +1559 (2.25) | +119k | 2/3 | +5423 (2.80) | +597k | 3/3 | 60 fail (blocks), 180 pass |

Baseline (re-built H13 on logged Ŝ) totals:
- 60 MW: 517.7k €. The logged book re-clears to 524.4k €, which equals logged PnL exactly (corr 1.000).
- 180 MW: **only 21.0k €** over the same 226 days. At 180 the book nearly eats its own edge on these curves.

## Block detail and win share (REPLAY; total k€, NW t in brackets)
| cand | cap | total | win-day share | Aug–Oct | Nov–Jan | Feb–Apr 7 | short-mkt days | long-mkt days |
|---|---|---|---|---|---|---|---|---|
| cons25 | 60 | +394k | 0.51 | +86k (0.87) | +300k (2.15) | +8k (0.08) | +185k | +209k |
| cons50 | 60 | +234k | 0.50 | +41k (0.71) | +209k (2.34) | −15k (−0.24) | +99k | +136k |
| cons75 | 60 | +128k | 0.44 | +29k (1.42) | +94k (2.10) | +5k (0.22) | +53k | +75k |
| tilt3 | 60 | +90k | 0.46 | +48k (1.87) | +15k (0.41) | +28k (0.86) | −184k | +274k |
| C6q | 60 | +18k | 0.15 | +3k (2.43) | +7k (1.10) | +7k (1.42) | +4k | +13k |
| C6c | 60 | +93k | 0.23 | +14k (0.48) | +70k (1.81) | +9k (0.32) | +43k | +50k |
| F20 | 60 | +4k | 0.19 | +2k | −5k | +7k | −22k | +25k |
| cons25 | 180 | +1341k | 0.56 | +226k (0.90) | +874k (2.18) | +240k (0.84) | +581k | +759k |
| cons50 | 180 | +903k | 0.55 | +140k (0.82) | +624k (2.44) | +140k (0.85) | +392k | +511k |
| cons75 | 180 | +431k | 0.54 | +76k (0.89) | +326k (2.32) | +28k (0.37) | +179k | +252k |
| tilt3 | 180 | +278k | 0.53 | +89k (0.75) | +81k (0.63) | +108k (0.89) | −896k | +1174k |
| C6q | 180 | +186k | 0.24 | +36k | +133k (2.03) | +17k | +65k | +120k |
| C6c | 180 | +237k | 0.23 | +22k | +189k (2.12) | +26k | +146k | +92k |
| F20 | 180 | +21k | 0.21 | +8k | −15k | +28k | −43k | +64k |

Short-market days = daily mean spread < 0 over traded hours: 105 of 226 days.
Win-day share is low for C6 and F20 because they leave most days unchanged (Δ = 0).

## Method (provenance: REPLAY unless marked)
- **Engine:** the sf_r2_tl/re6 live re-clear. For each hour with our logged book and logged Ŝ:
  - strip our logged orders from the released curve;
  - infer d̂ from the logged ladder (A or H13 shape; hours whose shape does not match are dropped);
  - rebuild the H13 ladder on Ŝ_variant and re-clear with `bot/_v2_backtest.clear_book`;
  - pnl = net·(realised − 0.0195·(net − net_act) − DA').
  - 180 MW uses the same stripped curve and the same d̂, with ladder cap 180.
  - Other teams are frozen as submitted, so there is no crowd reaction. That matters most at 180.
- **Data:**
  - Curves: `research/live_impact/cache/curves_*.json`, which end on 2026-04-07. **There are no May–Jun 2026 curves, so that block is missing.** (krejzac all-team data has no curves.)
  - Logs: `/tmp/sfm` + `runs/live` `pnl.jsonl` and `v2rb_shat.jsonl`.
  - Coverage: 226 days, 4,332 hours (about 19 h/day).
- **Ŝ components:**
  - Taken from `research/sf_uncrowded/out/S_all.parquet`, with cons = rest+ov+drift = 2·(base − V1) and sstr = 2·(V3 − base).
  - The panel base is not identical to logged Ŝ (corr 0.974; median |diff| about 2 €; same sign on 91–96 % of hours). So each variant = logged Ŝ + the component change, e.g. cons-m: Ŝ − (1−m)·cons. Coverage is 100 % of re-cleared hours.
- **C6:** C6 is on for a day if the mean edge sgn(Ŝ)·spread over disagreeing hours (sign sstr ≠ sign Ŝ) in days D−29..D−2 is < 1.8 € and there are at least 10 such hours.
  - The edge uses logged traded hours, so it is gate-legal.
  - Gate on: 69 % of days. Disagreeing hours: 11.9 % of hours. C6 active: 8.6 % of hours.
  - The C6q form (q = min(cap, 0.5|Ŝ|/2K), as in sf_conf_size) barely binds while the cap binds, so C6c also halves the cap.
- **tilt3 long-day:**
  - Gate-legal predictors: day-mean logged Ŝ > 0 (45 % of days), and trailing 7-d mean spread (D−8..D−2) > 0 (55 %).
  - The ORACLE row uses the realised long-day label and is a diagnostic only.
- **Stats:**
  - NW (Bartlett) t on the 226 daily Δ, lag floor(4(n/100)^(2/9)) = 4.
  - ex-top-5 = total minus the 5 best days.
  - Blocks: Aug–Oct 2025, Nov 2025–Jan 2026, Feb–Apr 7 2026.

## Verification of the earlier claims
1. **V1 cons50, "07-31+ Δ +452k (t 2.12)".**
   - That claim was a **PROXY** (all fills, q = min(60, |Ŝ|/0.039)) over 07-31..04-28 on the whole panel.
   - On the same traded hours as here (07-31..04-07):
     - PROXY on panel Ŝ: +207k (t 2.30).
     - PROXY on logged Ŝ shifted by the component change: +194k (t 1.49).
     - REPLAY at 60 MW: **+234k (t 1.94)**.
   - The sign and size hold up roughly, but the gain is concentrated:
     - The top 5 days give 79 % of it (01-22 +55k, 01-17 +39k, 01-11 +33k, 02-15 +31k, 08-12 +27k).
     - Nov–Jan carries it at t 2.34. Feb–Apr, the only block after the window in which the hypothesis was formed, is −15k (t −0.24) at 60 MW and +140k (t 0.85) at 180 MW.
   - Side flips: 4.5 % of hours for m 0.5 and 9.4 % for m 0.25.
   - The multiplier response is not monotone in t: m 0.75 has t 2.38, m 0.5 1.94 and m 0.25 2.02. The daily Δ series are highly correlated (0.96 / 0.82), so this is one effect, not three.
   - "Lost at 20 MW" (sf_uncrowded L1 t −2.82) is outside R2 and was not re-tested.
2. **tilt3, "+68k (t 1.53) over 159 d, loses on short days".**
   - Confirmed: +90k (t 1.62) over 226 days.
   - Short days −184k, long days +274k at 60 MW. At 180 MW: −896k / +1,174k.
   - Mean net rises from +3.1 to +6.6 MW (60) and from +8.3 to +23.6 MW (180), so it is a long-share bet.
   - Neither gate-legal long-day predictor keeps the gain (t 1.16 and 0.48; ex-top-5 negative). Only the look-ahead oracle works.
3. **C6 conf-size (proxy only before).**
   - As defined (C6q), the REPLAY is +18k at 60 MW (t 2.30, positive in all 3 blocks), but ex-top-5 is ≈ 0 and it is about 78 €/d. The rule hardly changes the book while the 60 MW cap binds.
   - The stronger cap-halving form C6c gives +93k (t 1.71) at 60 MW and +237k (t 1.80) at 180 MW, with ex-top-5 ≈ 0. Most of that is Nov–Jan.
4. **F20.**
   - REPLAY: +4k (t 0.14) at 60 MW and +21k (t 0.29) at 180 MW. Ex-top-5 is negative at both caps. Nothing there.

## Tiers
History numbers are from the repo, not re-run:
- sf_uncrowded V1: hist t 0.26.
- sf_r2_tl tilt3 on H13: hist t 2.21.
- sf_conf_size C6 adapt28: hist t 0.38. F20: hist t 2.12.

The live leg uses this R2 REPLAY at 60 MW.

| cand | hist t | R2 t (60) | z (Tier B) | Tier A | Tier B | R2-only (primary) |
|---|---|---|---|---|---|---|
| cons50 | 0.26 | 1.94 | 1.56 | ✗ (hist t < 2) | ✗ | 60 ✗ (2/3 blocks), 180 ✓ (t 2.66, 3/3) |
| cons25 / cons75 | not run | 2.02 / 2.38 | n/a | n/a | n/a | ✓ / ✓ at both caps |
| tilt3 | 2.21 | 1.62 | 2.71 | letter ✓ (live not worse, ex-5 +24k) | ✓ | ✗ (t 1.62) |
| C6q | 0.38 | 2.30 | 1.90 | ✗ | ✗ | ✓ on t, but €-negligible, ex-5 ≈ 0 |
| F20 | 2.12 | 0.14 | 1.60 | ✗ (ex-5 < 0) | ✗ | ✗ |
| cons50+tilt3 | n/a | 2.25 | n/a | | | 60 ✗ (2/3 blocks), 180 ✓ (t 2.80) |

**Variant count:** 15 tradable variants × 2 caps, plus 1 oracle diagnostic. With about 15 variants, Bonferroni (one-sided α 0.05) needs t ≈ 2.7.
- At 60 MW nothing clears that.
- At 180 MW only cons50+tilt3 (2.80) and cons50+F20 (2.73) reach it, and both are just cons50 (2.66) plus noise.

## Reading
- **The consensus shrink is the only real R2 lever, and its strength is at 180 MW.** At 60 MW the cap binds, so it changes composition only, and the gain is Nov–Jan-heavy with Feb–Apr flat. At 180 MW the same Ŝ change moves far more MW: every block is positive, ex-top-5 is +393k, and the win-day share is 0.55.
  - Caveat: the 180 MW REPLAY has a frozen crowd and a base of only 21k €. Any lever that reduces exposure on bad hours looks good there, so 180 MW Δs are upper-bound-ish.
- **m 0.75 is the robust choice; m 0.25 has the largest € gain.**
  - m 0.75: highest t at 60 MW (2.38), 3/3 blocks, half the side flips of m 0.5.
  - m 0.25: largest € and ex-top-5, but 9 % of hours flip side, and history is untested.
  - Recommendation if anything ships: **cons75 as a SHADOW / small-tweak candidate**. It is the smallest change with a passing R2 verdict at both caps. It still needs the `_v2r_core` component exposure noted in sf_uncrowded, so it is not a one-line patch.
- **tilt3:** formally Tier B on the old numbers, but R2 t is 1.62. No gate-legal long-day filter rescues it. It remains a regime bet on the long-day share. Keep it out.
- **C6** works in direction (3/3 blocks), but it is too small to matter at 60 MW and not significant at 180 MW.
- **F20:** no effect on R2.
- **Combos** add nothing beyond cons50 alone, except cons50+tilt3, which stacks the long-share bet on top: short days −225k at 60 MW.

## Verdict (one line per candidate)
V1 cons-m: SHADOW (prefer m 0.75; R2 pass at both caps, t 2.38 / 2.40, but Feb–Apr ≈ 0 at 60 MW, top-5 days carry most of the m 0.5 gain, and it fails Bonferroni at 60) | tilt3 (incl. long-day gating): NOTHING | C6 conf-size: NOTHING (C6q t 2.30 but about 78 €/d; C6c t 1.71) | F20: NOTHING | combos: NOTHING beyond cons-m alone.
