# Round 3 N3: R2 Re-Clear Verification of Leftover Ideas (LIVE QMAX=60 Baseline)

Agent N3. Read-only audit: nothing in `bot/` was modified, no service was touched, nothing was committed, and nothing was written to note-mcp.

- **Scripts:** `research/deep_audit/r3_N3/{common.py, test_c1_wknd_lag1.py, test_c2_buyside.py, test_c3_b3_eve.py, test_c4_crowd_tax.py}`
- **Scratch CSVs:** `/tmp/r3_N3/{c1_cap60.csv, c1_cap180.csv, c2_buyside.csv, c3_b3_eve.csv, c4_crowd_tax.csv}`
- **Engine & Data (REPLAY unless marked):** Live-curve re-clear (`bot._v2_backtest.clear_book`) on `research/sf_r5_nh/out/hours_base.pkl` + `shat_full.parquet` + `hours.parquet` + `/tmp/r2v_R2V2/outlook.pkl`.
  - Window: **253 R2 days** (`2025-07-31..2026-04-25`), **4,484 hours** (`06–23 UTC`, `NIGHT_OFF_UTC = 0..5`). Data ends `2026-04-25` (no May–Jun block).
  - **Baseline (LIVE config):** `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60` (`WEAK_S=13`, `QMAX_MW=60`).
    - Reproduction check (REPLAY, `γ=0`): **+3,460 €/d** (`t=+1.86`, total `+875k`, blocks `+3,951 / +2,884 / +3,506`) at `K=0.0195`; `+3,474 / +3,448 €/d` at `K=0.0087 / 0.028` — exact match to R2V4.
    - Uncapped 180 MW reference (`QMAX=180`, `γ=0`): `+4,117 €/d` (`t=+0.78`) at `K=0.0195`; `+6,685 / +2,095 €/d` at `K=0.0087 / 0.028` — exact match to R2V4.
  - **180 MW cap vs 60 MW cap:** Because the LIVE baseline clamps `cap_mw = min(cap, 60)`, any candidate that keeps `QMAX=60` has identical `γ=0` fills under a 60 MW cap and a 180 MW cap. To evaluate the 180 MW cap regime properly, every candidate is reported (a) at **60 MW cap (`γ=0`)**, (b) at **180 MW cap vs LIVE `QMAX=60` baseline** under crowd-scaling sensitivity `×2 (γ=0.31)` and `×3 (γ=0.42)` (PROXY assumption from R2V3/R2V6: realised price shifted by `−γ·Ŝ_base`), and (c) at **uncapped `QMAX=180`** where relevant.
  - **Blocks:** A = Aug–Oct 2025 (91 d), B = Nov 2025–Jan 2026 (84 d), C = Feb–Apr 2026 (78 d). `NW t` = Newey-West HAC t (bandwidth `L = floor(4*(n/100)^(2/9)) = 4`).
  - **Total variants tested:** 46 across 4 candidates (`C1: 18`, `C2: 12` [+3 Q180 ref], `C3: 6` [×2 caps], `C4: 10`).

---

## Headline Summary (REPLAY, paired daily Δ vs LIVE QMAX=60 baseline, K=0.0195)

| # | Candidate (representative variant) | Cap / Regime | Δ €/d (γ=0) | NW t | Total | ex-top-5 | Blocks A/B/C (€/d) | Same | 180 MW crowd ×2 (g.31) | 180 MW crowd ×3 (g.42) | Variants | R2 Bar (t≥2, 3/3) |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| 1a | **C1: Weekend wind days — lag1 OFF** (`wknd_wind_p33`) | Q60 (60 & 180) | +467 | +1.11 | +118k | −96k | +172 / +1,707 / **−523** | 2/3 | +528 (+1.23) | +549 (+1.27) | 18 | FAIL |
| 1b | **C1: Weekend wind days — lag1 FLIP** (`wknd_wind_p33`) | Q60 (60 & 180) | +627 | +0.81 | +159k | −229k | +477 / +2,752 / **−1,489** | 2/3 | +803 (+1.01) | +866 (+1.07) | (in 18) | FAIL |
| 1c | **C1 nearest working: ALL weekends — lag1 HALF** (`wknd_all`) | Q60 (60 & 180) | **+518** | **+2.38** | +131k | **+28k** | +367 / +819 / +370 | **3/3** | **+544 (+2.48)** | **+553 (+2.51)** | (in 18) | PASS (caveat: 18 vars, sensitive knob) |
| 1d | **C1 nearest working: ALL weekends — lag1 OFF** (`wknd_all`) | Q60 (60 & 180) | **+925** | **+2.01** | +234k | +7k | +621 / +1,601 / +552 | **3/3** | **+1,003 (+2.14)** | **+1,030 (+2.18)** | (in 18) | PASS (thin ex5, 18 vars) |
| 2a | **C2: Buy-side full-fill (mkt 1200)** | Q60 (60 & 180) | +391 | +0.87 | +99k | −50k | **−435** / +446 / +1,294 | 2/3 | +21 (+0.05) | −110 (−0.25) | 12 | FAIL |
| 2b | **C2: Asym buy sizing (buy Q90 / sell Q60)** | 180 cap vs Q60 | +922 | +1.14 | +233k | +48k | +1,866 / +820 / **−71** | 2/3 | −457 (−0.60) | −947 (−1.26) | (in 12) | FAIL |
| 3a | **C3: b3_s (`s/2` on agree) + cut 19–23** | Q60 (60 & 180) | +378 | +0.51 | +96k | −84k | +206 / +282 / +683 | 3/3 | **+1,768 (+2.39)** | **+2,261 (+3.06)** | 6 | FAIL at γ=0; strong ×2/×3 hedge |
| 3b | **C3: b3_sq (`s/2` & `cap/2`) + cut 19–23** | 180 cap vs Q60 | +3,118 | +1.46 | +789k | +251k | +2,951 / +2,901 / +3,545 | 3/3 | +898 (+0.43) | +111 (+0.05) | (in 6) | FAIL (t<2) |
| 4 | **C4 (own): `4A3` Q120 disagree / Q40 agree + cut 19–23** | 180 cap vs Q60 | +1,364 | +0.93 | +345k | **+24k** | +648 / +1,798 / +1,733 | **3/3** | **+1,867 (+1.30)** | **+2,046 (+1.43)** | 10 | FAIL (t<2); dominates Q60 in all γ |

---

## Candidate 1: Weekend `lag1` Handling on Weekend Wind Days

### Background & Diagnostic
- R4 claimed (RELAY) that 62 weekend wind days accounted for `−471k` (`t=−2.35`) of our gap to Top-5, blaming Friday→Saturday `lag-1` spillover.
- In `shat_full.parquet`, `s_final == s_v2r + drift + thermal` to `0.0` error, so `lag1 = s_v2r - s_v2` is exact. Wind thresholds (`p33`, `p50`, `p67` of day-mean `wind_fc` and `wind_share = wind_fc / load_fc`) are computed ex-ante on pre-R2 (`2025-01-01..2025-07-30`, zero look-ahead).
- **Signal diagnostic (REPLAY, R2 253 days):**
  - `weekday` (180 d): `mean_lag1 = +0.22`, `mean_spread = +4.86`, `r = +0.02`, `hit = 52%` (`AO +0.10 / NJ −0.12 / FA +0.05`).
  - `wknd_wind_p33` (46 d, 18.2%): `r = −0.07`, `hit = 48%` — **NOT consistent across blocks**: `AO r=−0.08`, `NJ r=−0.17`, **`FA r=+0.18 (hit 53%)`**.
  - `wknd_all` (73 d, 28.9%): `r = −0.09`, `hit = 46%` — **negative in ALL 3 blocks**: `AO r=−0.07 (48%)`, `NJ r=−0.16 (47%)`, `FA r=−0.03 (44%)`.

### Results at LIVE QMAX=60 (60 MW cap & 180 MW cap with QMAX=60; K=0.0195; 18 variants)

| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |
|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|
| wknd_wind_p33: lag1 OFF | +467 | +1.11 | +118k | −96k | 0.08 (0.49 on 43d) | +172 / +1,707 / −523 | 2/3 | +1.12/+1.10 | +528 (+1.23) | +549 (+1.27) |
| wknd_wind_p33: lag1 FLIP | +627 | +0.81 | +159k | −229k | 0.08 (0.45 on 44d) | +477 / +2,752 / −1,489 | 2/3 | +0.84/+0.79 | +803 (+1.01) | +866 (+1.07) |
| wknd_wind_p50: lag1 OFF | +430 | +1.17 | +109k | −79k | 0.07 (0.50 on 36d) | −32 / +1,574 / −264 | 1/3 | +1.18/+1.16 | +483 (+1.28) | +502 (+1.32) |
| wknd_wind_p50: lag1 FLIP | +584 | +0.84 | +148k | −194k | 0.06 (0.43 on 37d) | +57 / +2,592 / −964 | 2/3 | +0.87/+0.82 | +738 (+1.02) | +793 (+1.08) |
| wknd_wind_p67: lag1 OFF | +292 | +0.85 | +74k | −73k | 0.06 (0.52 on 27d) | +15 / +1,024 / −173 | 2/3 | +0.86/+0.85 | +322 (+0.92) | +332 (+0.94) |
| wknd_wind_p67: lag1 FLIP | +425 | +0.64 | +107k | −178k | 0.05 (0.43 on 28d) | +158 / +1,706 / −644 | 2/3 | +0.66/+0.63 | +524 (+0.77) | +559 (+0.81) |
| wknd_wshare_p50: lag1 OFF | +554 | +1.35 | +140k | −74k | 0.08 (0.53 on 40d) | +172 / +1,729 / −264 | 2/3 | +1.36/+1.34 | +614 (+1.47) | +636 (+1.51) |
| wknd_wshare_p50: lag1 FLIP | +802 | +1.07 | +203k | −184k | 0.08 (0.46 on 41d) | +477 / +2,794 / −964 | 2/3 | +1.09/+1.04 | +976 (+1.25) | +1,038 (+1.32) |
| **wknd_all: lag1 OFF** | **+925** | **+2.01** | +234k | +7k | 0.14 (0.53 on 66d) | +621 / +1,601 / +552 | **3/3** | +2.02/+2.00 | +1,003 (+2.14) | +1,030 (+2.18) |
| wknd_all: lag1 FLIP | +1,280 | +1.54 | +324k | −87k | 0.13 (0.48 on 69d) | +963 / +2,703 / +118 | 3/3 | +1.57/+1.52 | +1,527 (+1.78) | +1,615 (+1.86) |
| sat_all: lag1 OFF | +320 | +0.92 | +81k | −59k | 0.07 (0.56 on 32d) | +121 / +986 / −166 | 2/3 | +0.93/+0.91 | +364 (+1.03) | +380 (+1.07) |
| sat_all: lag1 FLIP | +332 | +0.56 | +84k | −153k | 0.07 (0.49 on 35d) | −3 / +1,586 / −629 | 1/3 | +0.58/+0.54 | +485 (+0.80) | +539 (+0.89) |
| sat_wind_p50: lag1 OFF | +332 | +1.06 | +84k | −34k | 0.04 (0.61 on 18d) | +6 / +940 / +57 | 3/3 | +1.06/+1.05 | +360 (+1.13) | +371 (+1.15) |
| sat_wind_p50: lag1 FLIP | +447 | +0.85 | +113k | −88k | 0.04 (0.53 on 19d) | +7 / +1,431 / −100 | 2/3 | +0.87/+0.84 | +532 (+0.99) | +562 (+1.03) |
| wknd_wind_p33: lag1 HALF | +252 | +1.29 | +64k | −31k | 0.08 (0.50 on 40d) | +62 / +850 / −168 | 2/3 | +1.30/+1.29 | +271 (+1.38) | +278 (+1.40) |
| **wknd_all: lag1 HALF** | **+518** | **+2.38** | +131k | **+28k** | 0.14 (0.56 on 63d) | +367 / +819 / +370 | **3/3** | +2.39/+2.38 | **+544 (+2.48)** | **+553 (+2.51)** |
| sat_all: lag1 HALF | +235 | +1.28 | +59k | −17k | 0.07 (0.60 on 30d) | +166 / +550 / −25 | 2/3 | +1.29/+1.28 | +250 (+1.36) | +255 (+1.39) |
| ctrl_all_days: lag1 OFF | +682 | +0.93 | +172k | −127k | 0.44 (0.48 on 234d) | −285 / +2,511 / −160 | 1/3 | +0.97/+0.89 | +1,003 (+1.35) | +1,117 (+1.50) |

- **Uncapped QMAX=180 reference (Δ vs Q180 baseline):** `wknd_wind_p33: lag1 OFF` = `+980 €/d (t=+0.90, ex5 −321k, 2/3)`; `wknd_all: lag1 OFF` = `+2,067 €/d (t=+1.74, ex5 −65k, 3/3)`; `wknd_all: lag1 HALF` = `+1,146 €/d (t=+1.94, ex5 −13k, 3/3; g.31 +1,233 t=+2.06)`.
- **Saturday vs Sunday decomposition (LIVE Q60):** Contrary to R4's Saturday story, **Sunday** contributes twice as much and is 3/3 consistent (`lag1 OFF Sun: +605 €/d, t=+1.74, +500/+614/+718`; `lag1 OFF Sat: +320 €/d, t=+0.92, +121/+986/−166`).
- **Assessment & Tier:**
  - **Weekend wind days (`lag1 OFF` / `FLIP`):** **NOTHING.** Fails blocks (`2/3`, negative in Feb–Apr), strongly negative `ex-top-5` (`−73k` to `−229k`), and `t ≤ 1.35`. Flipping `lag1` is strictly noisier and worse ex-top-5 than turning it off.
  - **All-weekend `lag1 HALF` (and `OFF`):** Nearest working variant. Passes the R2-only primary bar (`t=+2.38`, 3/3 blocks, `ex-top-5 = +28k`, holds at all K and improves under crowd ×2/×3). **However**, because (i) 18 variants were tested (Bonferroni-adjusted significance is borderline), (ii) `lag1` is a core signal knob where 2023–24 zero-crowd history had `+0.44..+0.46` weekend autocorrelation (RELAY, R4 — fails Tier A/B), and (iii) `wknd_all: lag1 OFF` has thin `ex-top-5 = +7k`, this does **not** clear the high bar for immediate deployment. Verdict: **SHADOW** (`wknd_all: lag1 HALF`), **NOTHING** for weekend-wind / flip.

---

## Candidate 2: Buy-Side Full-Fill / Asymmetric Buy Sizing

### Background & Diagnostic
- R4 claimed (RELAY) that unfilled buys had `+6.92 EUR/MWh` edge vs filled `+3.90 EUR/MWh`, and making buys full-fill added `+222k..+252k` (`t=+1.33..+1.50`) on 300 logged Phase-60 days while full-fill sells added nothing.
- **Diagnostic on LIVE QMAX=60 H13 baseline (REPLAY, 06–23 UTC, 253 days):**
  - `BUY (s>0)`: `n=2,480 h`, `mean_fill = 80.1%`, `full_fill = 71.3%`, `mean(DA − d) = +1.9 EUR`, **`edge(filled) = +7.12 EUR/MWh` vs `edge(part/unfill) = +3.87 EUR/MWh`**. On the actual live H13 book (with `nonight`), unfilled buys are *lower* edge than filled buys — the opposite of R4's raw-log claim (which mixed pre-H13 / night / older configs).
  - `SELL (s<0)`: `n=2,004 h`, `mean_fill = 78.6%`, `full_fill = 69.4%`, `mean(DA − d) = −1.0 EUR`, `edge(filled) = +0.47` vs `edge(part/unfill) = +5.83 EUR/MWh`.

### Results vs LIVE QMAX=60 Baseline (K=0.0195; 12 variants + 3 Q180 ref)

| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |
|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|
| buy full-fill (mkt 1200) @Q60 | +391 | +0.87 | +99k | −50k | 0.42 (0.53 on 198d) | −435 / +446 / +1,294 | 2/3 | +1.01/+0.75 | +21 (+0.05) | −110 (−0.25) |
| buy full-fill \|s\|>=13 @Q60 | −154 | −0.73 | −39k | −104k | 0.17 (0.45 on 96d) | −80 / −105 / −294 | 3/3 | −0.63/−0.81 | −364 (−1.72) | −439 (−2.05) |
| buy OFF=40 (frac 0.5) @Q60 | +174 | +1.18 | +44k | −4k | 0.24 (0.52 on 117d) | −202 / +179 / +607 | 2/3 | +1.23/+1.15 | +94 (+0.65) | +66 (+0.46) |
| buy FRAC=1.0 (all +20/10) @Q60 | +24 | +0.12 | +6k | −62k | 0.31 (0.51 on 153d) | −12 / +22 / +67 | 2/3 | +0.25/+0.01 | −157 (−0.80) | −221 (−1.13) |
| buy FRAC=0.75 (+20/10) @Q60 | −1 | −0.01 | −0k | −35k | 0.38 (0.52 on 182d) | −36 / +34 / +2 | 1/3 | +0.10/−0.09 | −97 (−0.97) | −130 (−1.32) |
| ctrl: sell full-fill @Q60 | +519 | +1.08 | +131k | −27k | 0.37 (0.50 on 185d) | −666 / +950 / +1,437 | 2/3 | +1.19/+0.99 | +240 (+0.51) | +140 (+0.30) |
| ctrl: both full-fill @Q60 | +910 | +1.48 | +230k | +39k | 0.49 (0.50 on 244d) | −1,100 / +1,397 / +2,731 | 2/3 | +1.67/+1.32 | +260 (+0.43) | +30 (+0.05) |
| asym size: buy q*1.25 (cap 60) | +15 | +0.59 | +4k | −5k | 0.21 (0.52 on 102d) | −12 / −1 / +62 | 1/3 | +0.66/+0.53 | +13 (+0.53) | +13 (+0.51) |
| asym size: sell cap 40 / buy 60 | −88 | −0.19 | −22k | −161k | 0.38 (0.50 on 193d) | +370 / +44 / −764 | 1/3 | −0.29/−0.10 | +555 (+1.24) | +783 (+1.78) |
| 180-cap asym: buy Q90 / sell Q60 | +922 | +1.14 | +233k | +48k | 0.45 (0.53 on 217d) | +1,866 / +820 / −71 | 2/3 | +1.38/+0.95 | −457 (−0.60) | −947 (−1.26) |
| 180-cap asym: buy Q120 / sell Q60 | +1,508 | +0.96 | +382k | +18k | 0.45 (0.53 on 217d) | +3,326 / +1,198 / −279 | 2/3 | +1.28/+0.71 | −1,230 (−0.83) | −2,201 (−1.50) |
| 180-cap asym: buy Q90 mkt / sell Q60 | +1,288 | +1.08 | +326k | +9k | 0.47 (0.52 on 225d) | +949 / +1,281 / +1,692 | 3/3 | +1.37/+0.85 | −657 (−0.57) | −1,347 (−1.19) |

- **Uncapped QMAX=180 reference (Δ vs Q180 baseline):** `buy full-fill @Q180` = **`−552 €/d (t=−0.45, ex5 −536k; g.31 −1,723, g.42 −2,138)`**; `buy FRAC=1.0 @Q180` = **`−440 €/d (t=−0.86, 3/3 neg)`**; `ctrl: sell full-fill @Q180` = `+437 €/d (t=+0.36)`.
- **Assessment:** Cleanly **REFUTED**. Re-clearing `buy full-fill @Q60` yields less than half of R4's claim (`+99k, t=+0.87`, negative `ex-top-5 = −50k`, loses in Aug–Oct), is beaten by the `sell full-fill` control (`+131k, t=+1.08`), collapses to `0` / negative under 180 MW crowd scaling (`g.31 +21, g.42 −110`), and is outright harmful at uncapped 180 MW (`−552 €/d`). Asymmetric buy sizing (`Q90/Q120`) fails blocks (`−71 / −279` in Feb–Apr) and blows up under ×2/×3 crowd (`−457` to `−2,201 €/d`). Verdict: **NOTHING**.

---

## Candidate 3: `b3` (Half Size When Lag-1 Crowd Agrees) + Evening `19–23` Cut

### Setup
- `agree` = `sign(crowd_dm1) == sign(s_final)` (58.3% of hours, gate-legal D-1 decoded crowd day-mean). `eve` = hours `19–23 UTC` (27.8% of hours).
- We test **both** R2V5's exact `b3_s` (`s -> s/2` on agree, which moves limits and crosses `WEAK_S=13` but rarely shrinks `q` below 60 MW) and literal half-size `b3_q` (`q -> q/2` on agree), plus `b3_sq` (`s/2` and `cap/2`), standalone and combined with `cut 19–23`.

### Results at LIVE QMAX=60 (60 MW cap & 180 MW cap with QMAX=60; K=0.0195; 6 variants)

| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) |
|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|
| cut 19-23 alone | +305 | +0.48 | +77k | −79k | 0.53 (0.54 on 249d) | +77 / +391 / +480 | 3/3 | +0.48/+0.49 | **+1,420 (+2.27)** | **+1,816 (+2.91)** |
| b3_s (R2V5: s/2 on agree) alone | +190 | +0.55 | +48k | −34k | 0.45 (0.53 on 213d) | +403 / +33 / +111 | 3/3 | +0.49/+0.59 | +610 (+1.81) | +759 (+2.27) |
| b3_q (literal q/2 on agree) alone | −280 | −0.34 | −71k | −281k | 0.44 (0.50 on 224d) | −426 / +136 / −556 | 2/3 | −0.44/−0.27 | +1,204 (+1.52) | +1,731 (+2.19) |
| **b3_s + cut 19-23** | +378 | +0.51 | +96k | −84k | 0.51 (0.52 on 252d) | +206 / +282 / +683 | **3/3** | +0.49/+0.52 | **+1,768 (+2.39)** | **+2,261 (+3.06)** |
| b3_q + cut 19-23 | −292 | −0.27 | −74k | −344k | 0.50 (0.50 on 253d) | −784 / +1 / −33 | 2/3 | −0.32/−0.23 | +1,939 (+1.84) | +2,731 (+2.60) |
| b3_sq (s/2 & cap/2) + cut 19-23 | −299 | −0.26 | −76k | −359k | 0.49 (0.49 on 253d) | −831 / −13 / +15 | 2/3 | −0.31/−0.22 | +2,062 (+1.85) | +2,900 (+2.61) |

### Results at Cap 180 MW Directly vs LIVE QMAX=60 Baseline (K=0.0195)

| variant (at cap 180 vs LIVE Q60) | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | g.31 €/d (t) | g.42 €/d (t) |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|
| cut 19-23 alone | +2,884 | +1.13 | +730k | +151k | 0.51 (0.51 on 253d) | +3,906 / +1,505 / +3,177 | 3/3 | −2,997 (−1.19) | −5,084 (−2.03) |
| b3_s (R2V5: s/2 on agree) alone | +2,494 | +0.83 | +631k | −64k | 0.51 (0.51 on 253d) | +4,461 / +479 / +2,368 | 3/3 | −5,035 (−1.74) | −7,706 (−2.67) |
| b3_q (literal q/2 on agree) alone | +2,290 | +0.93 | +579k | −80k | 0.51 (0.51 on 253d) | +3,243 / +2,451 / +1,003 | 3/3 | −2,504 (−1.04) | −4,205 (−1.76) |
| b3_s + cut 19-23 | +3,764 | +1.56 | +952k | +405k | 0.50 (0.50 on 253d) | +4,647 / +1,815 / +4,833 | 3/3 | −1,088 (−0.46) | −2,810 (−1.18) |
| b3_q + cut 19-23 | +3,025 | +1.44 | +765k | +228k | 0.52 (0.52 on 253d) | +3,016 / +2,815 / +3,260 | 3/3 | +396 (+0.19) | −536 (−0.26) |
| **b3_sq (s/2 & cap/2) + cut 19-23** | **+3,118** | +1.46 | +789k | **+251k** | 0.55 (0.55 on 253d) | +2,951 / +2,901 / +3,545 | **3/3** | **+898 (+0.43)** | **+111 (+0.05)** |

- *(Vs uncapped Q180 baseline: `b3_s + cut 19-23` = `+3,108 €/d, t=+1.41, ex5 +235k, 3/3 blocks`; `g.31 +7,362 t=+3.34`; `g.42 +8,872 t=+4.01`.)*
- **Assessment:** At LIVE `QMAX=60` (`γ=0`), `b3_s + cut 19–23` is **weak/insignificant** (`+378 €/d, t=+0.51, ex-top-5 −84k`, though 3/3 blocks positive), and literal `b3_q` is negative (`−292 €/d`). However, if the crowd scales ×2–×3 under the 180 MW cap, `b3_s + cut 19–23` at `QMAX=60` becomes a **strong defensive hedge** (`+1,768 €/d, t=+2.39` at ×2; `+2,261 €/d, t=+3.06` at ×3). Meanwhile, `b3_sq + cut 19–23` at cap 180 beats LIVE `QMAX=60` at ×1 (`+3,118/d, t=+1.46, ex5 +251k, 3/3`) while remaining non-negative at ×2/×3. Neither clears `t ≥ 2` at `γ=0`. Verdict: **SHADOW**.

---

## Candidate 4 (Own Idea): Targeting the Crowd Tax at 180 MW

### Hypothesis
At 180 MW, uniform cap-lifting fails because crowded hours (`sign(crowd_dm1) == sign(Ŝ)`) and thin/low-edge hours pay the full crowd tax `−γ·Ŝ`. We test two gate-legal families (10 variants total) directly against LIVE `QMAX=60` (`mean |MW| = 46.3`):
- **4A (Crowd-Gated Cap Lift):** Keep crowded-agree hours small (`Q_agree = 40..60 MW`) and lift the cap (`Q_disagree = 120..180 MW`) **only** when D-1 decoded crowd disagrees with `Ŝ` (and optionally cut `19–23 UTC`).
- **4B (Edge-Floor Sizing):** `q = min(cap, max(0, |Ŝ| − T) / (2·K_eff))` — zero exposure on weak `|Ŝ| ≤ T` hours where crowd impact eats edge, scaling up to 180 MW only on high-conviction hours.

### Results vs LIVE QMAX=60 Baseline (K=0.0195; 8 variants at 180 cap + 2 at 60 cap)

| variant | Δ €/d | NW t | total | ex-top-5 | pos (on Δ≠0) | Aug-Oct / Nov-Jan / Feb-Apr | same | t(K.0087/.028) | g.31 €/d (t) | g.42 €/d (t) | g.62 €/d (t) | mean \|MW\| |
|---|---:|---:|---:|---:|---|---:|---:|---|---:|---:|---:|---:|
| 4A1: Q120 disagree / Q60 agree | +1,424 | +1.10 | +360k | +15k | 0.38 (0.51 on 187d) | +1,636 / +1,846 / +720 | 3/3 | +1.37/+0.88 | −293 (−0.23) | −902 (−0.72) | −2,010 (−1.61) | 62.9 |
| 4A2: Q180 disagree / Q60 agree | +2,027 | +0.81 | +513k | −148k | 0.37 (0.50 on 187d) | +2,584 / +2,868 / +472 | 3/3 | +1.21/+0.50 | −1,336 (−0.55) | −2,530 (−1.04) | −4,700 (−1.94) | 77.4 |
| **4A3: Q120 disagree / Q40 agree + cut 19-23** | **+1,364** | +0.93 | +345k | **+24k** | 0.49 (0.49 on 253d) | +648 / +1,798 / +1,733 | **3/3** | +1.08/+0.81 | **+1,867 (+1.30)** | **+2,046 (+1.43)** | **+2,370 (+1.66)** | **40.4** |
| 4A4: Q180 disagree (\|s\|>=13) / Q60 agree | +1,559 | +0.80 | +394k | −193k | 0.26 (0.48 on 137d) | +2,258 / +3,219 / −1,043 | 2/3 | +1.13/+0.54 | −1,285 (−0.68) | −2,294 (−1.21) | −4,128 (−2.16) | 66.2 |
| 4B1: floor T=8, Keff=0.08, cap 180 | +1,858 | +0.92 | +470k | −80k | 0.53 (0.53 on 253d) | +3,509 / +467 / +1,430 | 3/3 | +1.21/+0.69 | −1,826 (−0.93) | −3,133 (−1.58) | −5,509 (−2.70) | 50.8 |
| 4B2: floor T=10, Keff=0.08, cap 180 | +1,698 | +0.90 | +430k | −91k | 0.53 (0.53 on 253d) | +3,102 / +447 / +1,406 | 3/3 | +1.16/+0.69 | −1,289 (−0.69) | −2,349 (−1.25) | −4,277 (−2.20) | 44.6 |
| 4B3: floor T=8, Keff=0.10, cap 180 + cut 19-23 | +1,498 | +1.08 | +379k | −14k | 0.53 (0.53 on 253d) | +1,916 / +751 / +1,815 | 3/3 | +1.31/+0.90 | +378 (+0.27) | −20 (−0.01) | −743 (−0.48) | 33.3 |
| 4B4: floor T=13, Keff=0.05, cap 180 | +1,637 | +0.74 | +414k | −155k | 0.54 (0.54 on 253d) | +3,801 / +111 / +755 | 3/3 | +1.07/+0.48 | −2,199 (−1.00) | −3,561 (−1.61) | −6,035 (−2.65) | 49.1 |
| *60-cap* 4A_60: Q60 disagree / Q40 agree | −185 | −0.35 | −47k | −186k | 0.44 (0.50 on 222d) | −309 / +109 / −356 | 2/3 | −0.48/−0.25 | +802 (+1.56) | +1,152 (+2.25) | +1,788 (+3.49) | 37.4 |
| *60-cap* 4B_60: floor T=8, Keff=0.08, cap 60 | −500 | −0.77 | −127k | −309k | 0.47 (0.49 on 242d) | +62 / −404 / −1,261 | 2/3 | −0.83/−0.72 | +217 (+0.33) | +472 (+0.72) | +935 (+1.42) | 28.4 |

- **Why `4A3` stands out:** By reallocating MW *out* of `19–23 UTC` and crowded-agree hours (`Q=40`) and *into* uncrowded daytime disagree hours (`Q=120`), `4A3` runs **smaller** average exposure than LIVE `QMAX=60` (`40.4` vs `46.3 MW`) yet beats LIVE `QMAX=60` in **every** crowd world monotonically: **`+1,364/d` (×1) → `+1,867/d` (×2, level still positive `+0.58k/d` vs BASE `−1.29k/d`) → `+2,046/d` (×3) → `+2,370/d` (×3 lin)**, with 3/3 blocks positive (`+648 / +1,798 / +1,733`) and `ex-top-5 = +24k`. Tail risk is slightly wider than Q60 (`p5 = −51.5k` vs `−45.8k`, worst day `−154.6k` vs `−122.2k`).
- **Assessment:** Does not pass the `t ≥ 2` R2 bar (`t = +0.93` at `γ=0`, `+1.30..+1.66` at ×2–×3), and 60-cap versions (`4A_60`, `4B_60`) lose at `γ=0`. As a 180 MW cap architecture, `4A3` is a strong candidate to shadow alongside R2V6's `β=0.10`. Verdict: **SHADOW** (`4A3`), **NOTHING** for 4B / 60-cap versions.

---

VERDICT: C1_wknd_wind_lag1 NOTHING (nearest: wknd_all_lag1_half SHADOW) | C2_buyside_fullfill_asym NOTHING | C3_b3_plus_cut19_23 SHADOW | C4_crowd_gated_cap_4A3 SHADOW
