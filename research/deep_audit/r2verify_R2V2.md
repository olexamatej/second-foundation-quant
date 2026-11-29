# r2verify R2V2: hour blocks, wind days, low-confidence days (R2 only)

Agent R2V2, written 2026-11-29. Read-only: nothing in `bot/` changed, no service touched, no commit, no note-mcp.
Scripts: `research/deep_audit/r2v_R2V2/{build.py,analyse.py,control.py}`. Scratch and full raw output: `/tmp/r2v_R2V2/out.md` (K 0.0195), `/tmp/r2v_R2V2/allk.md` (all three K).

## Headline (Δ vs live baseline, paired daily, REPLAY re-clear, K 0.0195, 253 R2 days 2025-07-31..2026-04-25)

| candidate | 60 MW Δ €/d (NW t) | 180 MW Δ €/d (NW t) | blocks same sign (60 / 180) | ex-top-5 total (60 / 180) | R2 verdict |
|---|---|---|---|---|---|
| re-enable 00–05 | −1,303 (−1.98) | −5,445 (−2.92) | 2/3 / 3/3 | −473k / −1,784k | keep 00–05 off (confirmed) |
| cut 19–23 | +321 (+0.51) | +2,266 (+1.29) | 3/3 / 3/3 | −75k / +122k | not significant; SHADOW at 180 |
| cut 06–10 | −797 (−1.16) | −664 (−0.34) | 3/3 / 2/3 | −332k / −556k | no |
| cut 11–16 | −2,636 (−2.81) | −5,636 (−2.15) | 3/3 / 3/3 | −893k / −2,124k | keep (core hours) |
| cut 17–19 | −276 (−0.58) | +393 (+0.30) | 2/3 / 2/3 | −177k / −224k | no |
| wind days (best of 12: W1 level, half) | −318 (−0.53) | +915 (+0.53) | 3/3 / 2/3 | −247k / −252k | no |
| wind days: any flip | −3.3k..−4.2k (t −1.4..−1.9) | −9.7k..−11.9k | 3/3 neg | all ≪ 0 | no (clearly harmful) |
| low-confidence C1b (mean\|Ŝ\| bottom ⅓): half | +457 (+0.97) | **+2,719 (+2.27)** | 2/3 / 2/3 | −23k / **+332k** | SHADOW (180 only) |
| low-confidence C1 (\|mean Ŝ\| bottom ⅓): half | +312 (+0.81) | **+2,394 (+2.44)** | 2/3 / 2/3 | −64k / +240k | SHADOW (180 only) |
| C3 sign(mean Ŝ) ≠ sign(mean Ŝ_v2): half (27 days) | +324 (+1.57) | +1,043 (+2.03) | 3/3 / 3/3 | −28k / −19k | weak; SHADOW |

No candidate meets the primary R2 bar (t ≥ 2 and the same sign in ≥ 3/4 blocks; with three blocks I read that as 3/3) at **both** caps. C1/C1b half-size passes t ≥ 2 only at 180 MW. There it fails the block rule (2/3), and the miss is in the **most recent** block, Feb–Apr. The only result that is robust at both caps is the one already deployed: keep 00–05 off.

## Data and engine (provenance)

- **REPLAY** = re-clear on the captured live curves (`data/orders_decode/curves`), with our logged orders stripped first. This is the same strip/anchor code as `sf_r6_180/check.py` (`sf_r5_nh/prep.strip, anchor`), cleared with `bot._v2_backtest.clear_book`. Book = `strategy_v2rs.ladder(Ŝ, d, cap, 10)` with WEAK_S = 13 (H13). PnL per hour = n·(realised − K·(n − net_act) − p_clear), K = 0.0195 primary, with 0.0087 and 0.028 as robustness checks (`allk.md`).
- Ŝ = `s_final` from `research/sf_r5_nh/out/shat_full.parquet` (recomputed live Ŝ). That file ends at **2026-04-25**, so R2 here is 253 days in three blocks: Aug–Oct (07-31..10-31), Nov–Jan, Feb–Apr. **There is no May–Jun block.** Curves exist to 06-06, but there is no recomputed Ŝ for that period. I did not invert Ŝ for May–Jun.
- d (ladder anchor): taken from the logged book anchor for 5,573 hours. For the 456 hours without a logged 10-order book (mostly 00–05 after nonight, plus 6 days without a log), d = D̂ (`runs/live/v2rd_dhat.jsonl`) + that day's median anchor offset.
- Baseline = live book (H13 + 00–05 off) rebuilt for every day, including the days before H13/nonight were live. **Check:** REPLAY baseline at 60 MW is +3,418 €/d (NW t 1.83). FILLS on the same hours 06–23 give +2,967 €/d. Per-hour REPLAY matches FILLS closely (hour 14 is +632 vs +715; hour 00 is −286 vs −347). See the per-hour table.
- **180 MW** = the same re-clear at cap 180, on 60-MW-era curves with the crowd frozen and only our own impact through the curve and K. It is a REPLAY mechanically but a PROXY for the 180 MW game, because it ignores crowd scale-up. Treat every 180 number as optimistic about the crowd being static.
- Ex-ante features: wind and load from the gate-time `outlook` in round data (`/tmp/sfrefit_nh/rd_*.json`). The vintage audit in C9 §5 says these equal the gate-time outlook. Ŝ components come from the parquet. All day thresholds are the tercile of the **pre-R2** days 2025-01-01..07-30. That makes each threshold one fixed parameter, not fitted on R2.
- NW t uses Bartlett lag floor(4(n/100)^(2/9)) = 4, plain (no HLN correction). "share Δ>0" is computed over days where Δ ≠ 0.
- Tier A/B: I did not re-run history. The only history number in the repo for these rules is the night block: 550-day history t −4.1 against a night cut (C9 §7.2). It is a different game with no crowd. All verdicts below are the **R2-only** primary verdict.

## (1) Hour blocks

| variant | Δ 60 €/d (t) | blocks 60 | Δ 180 €/d (t) | blocks 180 | ex5 60 / 180 | share Δ>0 60 / 180 |
|---|---|---|---|---|---|---|
| re-enable 00–05 | −1,303 (−1.98) | −2,321 / +190 / −1,723 | −5,445 (−2.92) | −8,135 / −1,592 / −6,455 | −473k / −1,784k | 0.43 / 0.42 |
| cut 19–23 | +321 (+0.51) | +77 / +437 / +481 | +2,266 (+1.29) | +1,665 / +2,353 / +2,874 | −75k / +122k | 0.54 / 0.55 |
| cut 20–23 | +290 (+0.56) | +125 / +330 / +440 | +1,894 (+1.28) | +1,316 / +1,910 / +2,552 | −59k / +98k | 0.53 / 0.55 |
| cut 06–10 | −797 (−1.16) | −76 / −921 / −1,503 | −664 (−0.34) | +773 / −653 / −2,353 | −332k / −556k | 0.52 / 0.56 |
| cut 11–16 | −2,636 (−2.81) | −3,163 / −2,383 / −2,293 | −5,636 (−2.15) | −7,344 / −4,646 / −4,709 | −893k / −2,124k | 0.41 / 0.44 |
| cut 17–19 | −276 (−0.58) | −838 / +161 / −92 | +393 (+0.30) | −937 / +1,377 / +885 | −177k / −224k | 0.47 / 0.49 |
| cut 17–23 | +14 (+0.02) | −712 / +491 / +348 | +2,287 (+1.01) | +379 / +3,287 / +3,437 | −199k / −28k | 0.52 / 0.55 |

K robustness: re-enabling 00–05 at 180 gives t −2.40 / −2.92 / −3.34 at K 0.0087 / 0.0195 / 0.028. Cutting 19–23 at 180 gives t +0.90 / +1.29 / +1.59, with ex5 −44k / +122k / +252k.

**Per-hour keep/cut table** (REPLAY, K 0.0195: €/d value of trading hour h with the Ŝ book vs not trading it; FILLS = logged €/d on the days that hour was actually traded):

| hour UTC | 60 €/d | t | blocks 60 | 180 €/d | t | blocks 180 | FILLS €/d (days) |
|---|---|---|---|---|---|---|---|
| 00 | −286 | −2.28 | −421 / −51 / −383 | −1,081 | −3.07 | −1,512 / −464 / −1,244 | −347 (171) |
| 01 | −161 | −1.24 | −521 / +320 / −260 | −779 | −2.21 | −1,801 / +391 / −848 | −240 (174) |
| 02 | −278 | −2.00 | −497 / +38 / −365 | −1,085 | −2.77 | −1,684 / −264 / −1,269 | −515 (170) |
| 03 | −165 | −1.23 | −312 / −145 / −15 | −757 | −2.03 | −1,065 / −799 / −352 | −338 (164) |
| 04 | −134 | −1.06 | −135 / −46 / −227 | −757 | −2.11 | −655 / −474 / −1,181 | −248 (164) |
| 05 | −278 | −2.07 | −436 / +73 / −473 | −985 | −2.54 | −1,418 / +18 / −1,561 | −358 (171) |
| 06 | +148 | +0.92 | −20 / +516 / −51 | −44 | −0.10 | −445 / +1,059 / −764 | +117 (236) |
| 07 | +117 | +0.71 | −62 / +295 / +135 | +35 | +0.08 | −466 / +547 / +68 | +78 (233) |
| 08 | +67 | +0.38 | −74 / +181 / +110 | −62 | −0.12 | −287 / +103 / +25 | +61 (240) |
| 09 | +127 | +0.61 | −82 / −3 / +512 | +56 | +0.10 | −421 / −304 / +1,001 | +94 (238) |
| 10 | +337 | +1.43 | +314 / −67 / +797 | +678 | +1.06 | +846 / −753 / +2,024 | +263 (222) |
| 11 | +414 | +1.75 | +891 / −30 / +335 | +938 | +1.41 | +2,212 / −407 / +901 | +416 (216) |
| 12 | +272 | +1.11 | +349 / +426 / +17 | +589 | +0.88 | +1,015 / +710 / −39 | +294 (224) |
| 13 | +604 | +2.63 | +498 / +768 / +552 | +1,257 | +1.98 | +895 / +1,596 / +1,314 | +561 (230) |
| 14 | +632 | +3.31 | +447 / +642 / +839 | +1,428 | +2.62 | +911 / +1,479 / +1,977 | +715 (232) |
| 15 | +436 | +2.42 | +363 / +493 / +460 | +1,040 | +2.18 | +1,144 / +1,109 / +844 | +492 (241) |
| 16 | +277 | +1.61 | +614 / +84 / +91 | +384 | +0.83 | +1,167 / +159 / −288 | +291 (235) |
| 17 | +171 | +0.98 | +495 / −32 / +13 | +94 | +0.19 | +942 / −371 / −393 | +155 (230) |
| 18 | +135 | +0.75 | +294 / −22 / +120 | −115 | −0.23 | +344 / −563 / −170 | +142 (222) |
| 19 | −30 | −0.16 | +49 / −107 / −41 | −372 | −0.73 | −349 / −443 / −323 | −61 (229) |
| 20 | −65 | −0.42 | −16 / −127 / −56 | −488 | −1.15 | −341 / −700 / −433 | −69 (226) |
| 21 | −5 | −0.04 | −108 / +64 / +40 | −401 | −1.01 | −502 / −385 / −300 | −43 (236) |
| 22 | −132 | −0.81 | −30 / −248 / −125 | −589 | −1.27 | −196 / −917 / −693 | −134 (231) |
| 23 | −88 | −0.56 | +29 / −19 / −300 | −416 | −0.95 | −277 / +92 / −1,125 | −108 (227) |

Reading the hour results:
- 00–05 is negative in every hour, at both caps, in REPLAY and in FILLS. Keep it off.
- 19–23 is weakly negative at 60 MW: about −320 €/d in total, t 0.5. C7's −145k is the right order of magnitude. On 253 days that is −81k, but it is not distinguishable from zero.
- At 180 MW every hour from 19 to 23 is negative in 14 of 15 hour×block cells. The per-hour t is only −0.7..−1.3, and the block cut is t 1.29. Under static-crowd 180 the evening goes negative because at 3× size the own-impact cost exceeds the thin evening edge.
- 13–15 UTC is the only cluster with t > 2 on its own, at both caps and with 3/3 blocks.

## (2) Wind days

Day flag (ex-ante, gate-time outlook for hours 06–23 of D, threshold = pre-R2 top tercile). Baseline €/d on flagged days vs other days is at 60 MW:

| definition | R2 days | baseline flagged / other 60 | 180 | half 60 (t) | abstain 60 (t) | flip 60 (t) | half 180 (t) | abstain 180 (t) | flip 180 (t) |
|---|---|---|---|---|---|---|---|---|---|
| W1 wind fc level ≥ 4,570 MW | 106 | +2,082 / +4,382 | +152 / +6,796 | −318 (−0.53) | −872 (−0.72) | −3,336 (−1.37) | +915 (+0.53) | −64 (−0.02) | −9,744 (−1.38) |
| W2 wind/load share ≥ 0.227 | 102 | +3,116 / +3,622 | +3,343 / +4,465 | −530 (−1.05) | −1,256 (−1.23) | −3,984 (−1.92) | +208 (+0.15) | −1,348 (−0.46) | −11,607 (−1.94) |
| W3 \|wind fc − prior 14-day mean\| ≥ 1,650 MW | 106 | +3,104 / +3,645 | +1,964 / +5,490 | −532 (−0.87) | −1,301 (−1.04) | −4,147 (−1.69) | +701 (+0.42) | −823 (−0.24) | −11,336 (−1.61) |
| W4 wind forecaster spread (sd/mean) ≥ 0.279 | 83 | +5,499 / +2,402 | +9,644 / +1,263 | −822 (−1.54) | −1,804 (−1.64) | −4,153 (−1.93) | −784 (−0.60) | −3,164 (−1.09) | −11,911 (−1.97) |

Per-block signs and ex5 for every row are in `/tmp/r2v_R2V2/out.md`.

- **The premise holds only weakly ex-ante.** High-wind-forecast days earn less (W1: +2.1k vs +4.4k €/d at 60 MW), but they still earn money on average. So abstaining or halving them loses at 60 MW, with all 12 variants negative.
- **The sign flip is clearly harmful:** −3.3k..−4.2k €/d at 60 MW, 3/3 blocks negative. On wind days, Ŝ still points the right way on average.
- My reading of the "92% of the gap on wind days" finding: it is ex-post. It describes the days where wind *realised* far from the forecast. None of the gate-time proxies I tried (level, share, anomaly, forecaster disagreement) separates those days well enough to act on.
- At 180 MW, W1/W3 half is positive (+0.7..0.9k, t ≈ 0.5) and the Feb–Apr block is negative. That is consistent with the general "smaller size helps at 180 under static crowd" effect (uniform half at 180: +251 €/d, t 0.10). It is not a wind effect.

## (3) Low-confidence days

| definition | R2 days | half 60 (t) | abstain 60 (t) | half 180 (t) | abstain 180 (t) | blocks half 180 | ex5 half 60 / 180 |
|---|---|---|---|---|---|---|---|
| C1 \|day-mean Ŝ\| ≤ 8.43 | 96 | +312 (+0.81) | +496 (+0.62) | **+2,394 (+2.44)** | +3,419 (+1.62) | +5,793 / +1,331 / −427 | −64k / +240k |
| C1b day-mean \|Ŝ\| ≤ 12.2 | 96 | +457 (+0.97) | +853 (+0.88) | **+2,719 (+2.27)** | +4,227 (+1.64) | +6,891 / +1,657 / −1,004 | −23k / +332k |
| C2 hour sign agreement Ŝ vs Ŝ_v2 ≤ 0.833 | 78 | −288 (−0.70) | −707 (−0.85) | −1 (−0.00) | −809 (−0.35) | +727 / −1,445 / +705 | −222k / −408k |
| C3 sign(mean Ŝ) ≠ sign(mean Ŝ_v2) | 27 | +324 (+1.57) | +603 (+1.46) | +1,043 (+2.03) | +2,034 (+1.81) | +1,099 / +1,396 / +599 | −28k / −19k |

**Control** (`control.py`): is the effect just "half size helps at 180"? No.
- Uniform half size everywhere: −1,455 (t −1.58) at 60 MW and +251 (t +0.10) at 180 MW.
- Half size on the *complement* of C1b: −1,911 (t −2.21) at 60 MW and −2,468 (t −1.01) at 180 MW.
- So the gain sits specifically on the low-|Ŝ| days. This is consistent with C7: |Ŝ| < 3 hours lost money, and high-conviction hours carry the PnL.

K robustness for C1b half at 180: t +1.77 / +2.27 / +2.65 at K 0.0087 / 0.0195 / 0.028. For C1 half at 180: t +1.79 / +2.44 / +2.94.

Weaknesses:
1. The gain is concentrated in Aug–Oct (+5.8k..6.9k €/d), and it turns **negative in the latest block, Feb–Apr**. That is the regime-reversal pattern C9 warns about.
2. At 60 MW it is t < 1 with ex5 < 0.
3. The 180 MW numbers are static-crowd REPLAY, so they are a proxy for the 180 MW game.

## Variant count

- Hour blocks: 7 (incl. 20–23 and 17–23 as neighbours).
- Wind: 4 definitions × 3 actions = 12.
- Confidence: 4 definitions × 2 actions = 8.
- Total: 27 rules, each × 2 caps × 3 K. The per-hour table (24 rows) is descriptive and not counted. Controls: 5.
- Bonferroni one-sided α 0.05 over 27 rules gives a required t ≈ 2.9. The best result (C1 half at 180, t 2.44 at K 0.0195, 2.94 at K 0.028) does not clear it robustly across K.

## Nearest working variants (search for fixes, not kills)

- **Evening:** if anything is done, cut 20–23 at 180 only (+1,894 €/d, t 1.28, 3/3 blocks, ex5 +98k). It is not deployable on this evidence. Shadow it on the first 180 MW days with the `sf_r6_180` kit; the per-hour cells are 14/15 negative.
- **Low confidence:** C1b half at 180 is the strongest candidate. A pre-registered shadow check at N = 10/30 on real 180 MW days would settle it. It is not in the `sf_r6_180` pre-registration, so it must not trigger on its own (`sf-no-recent-window-flips`).
- **Wind:** none. The flip direction is decisively wrong. A useful wind rule would need an ex-ante predictor of large *realised* wind error, which these features are not.

## Verdicts

re-enable 00–05: NOTHING (keep off; confirmed at both caps). cut 19–23: SHADOW (180 MW only, t 1.29). cut 06–10 / 11–16 / 17–19: NOTHING. wind-day half/abstain/flip: NOTHING. low-confidence half (C1b mean|Ŝ| bottom ⅓, 180 MW): SHADOW. C3 component-disagreement half: SHADOW (weak, 27 days).
