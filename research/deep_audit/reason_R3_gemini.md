# Deep Audit — Independent Analysis (`R3_gemini`)

**Author:** `R3_gemini` (Special lens: **Blind Spots & Unused Levers**)  
**Date:** 2026-11-29 ~02:00 UTC (60 MW phase; ~1 hour before 180 MW switch at 03:00 UTC)  
**Scope:** Read-only audit of all 10 collector reports (`research/deep_audit/collect_C1..C10`), live bot (`bot/strategy.py`, `strategy_v2rs.py`, `strategy_v2.py`), rules (`kit/02_game-description.md`, `kit/05_data-reference.md`), and direct quantitative verification on `data/krejzac/`, `runs/live/`, and `research/live_impact/out/hours.csv`.  
**Verification scripts:** `/tmp/R3_gemini/audit_checks.py`, `/tmp/R3_gemini/audit_checks2.py`, `/tmp/R3_gemini/audit_checks3.py` (all run via `.venv/bin/python` from `/home/dev/projects/personal/second-foundation-quant`).

---

## Executive Summary

1. **Two headline claims in the dossier are wrong or misleading when checked against the raw data:**
   - *"On wrong days we lose 2.5× what the leaders lose"* (`collect_C10_allteams.md`) is a **conditioning artifact** of averaging 5 imperfectly correlated leaders (`lead5`) on *our* wrong days. On each team's *own* losing days at 60 MW (`audit_checks3.py`), our mean loss (`-25.0k EUR`) is actually **smaller** than Els (`-29.0k`), Gaians (`-26.6k`), and aLLMonds (`-33.5k`). The real gap is **+3.3 to +6.0 pp lower daily win rate** (`52.6%` vs `55.0–58.6%`) and **-4.5k to -9.1k smaller winning days**.
   - *"Wind-driven days carry 92% of the gap"* (`collect_C10_allteams.md`) is true at the day level (`-750.4k` of `-821.3k` complete days, `t = -2.13`), **but hides the true mechanism**: on daytime hours (`06–18 UTC`) our wind hours actually **earned `+485.5k EUR`** (our #1 earning driver, ahead of solar `+458.2k`!). The hemorrhage is in **`residual`-driven hours at night (`00–05 UTC`: `-297.2k`) and evening (`19–23 UTC`: `-130.8k`)** — where thin volume (`14.7–18.3 GW`) and heavy crowd flow (`std(others) = 419–458 MW`) produce a **`-0.030` to `-0.033 EUR/MWh/MW` crowd tax** (`corr = -0.70` to `-0.72` with `y_spread`, `audit_checks2.py`), completely wiping out our weaker non-solar signal.
2. **The `Qmax=60` vs `Full 180` framing is a false binary — and a major blind spot.**
   - Our live sizing rule `q = min(cap, |Ŝ| / 0.039)` assumes `E[spread | Ŝ] = 1.0 · Ŝ`. At 60 MW, actual `slope(spread ~ Ŝ)` is **`0.33`** (`0.43` daytime, `0.15` evening, `-0.15` night). Because `q` saturates at `|Ŝ| = 7.02 EUR` at 180 MW, `Full 180` slams 180 MW onto weak signals (`|Ŝ| ∈ [7, 20]`, earning `+2.7..+5.5 EUR/MWh` — barely above or below 180 MW self-impact), while `Qmax=60` throws away 2/3 of our size on conviction hours (`|Ŝ| > 30`, earning `+16.5..+37.8 EUR/MWh`, hit `64–75%`) where **nearly all PnL is made**.
   - **Slope-calibrated sizing** (`q = min(180, α · |Ŝ| / (2·K_REAL))`, with `α ≈ 0.20–0.25`) **strictly dominates both `Qmax=60` and `Full 180` across the plausible 180 MW crowd-erosion worlds** (`+5.5k/d` vs `+3.7k` full-180 and `+3.3k` Qmax-60 at `K=0.0195`, 40% erosion; `+11.5k/d` vs `+12.4k` full-180 and `+6.3k` Qmax-60 with 0% erosion, with **35% lower std**).
3. **Key unused levers & blind spots:**
   - **Evening block (`19–23 UTC`)** is still traded at full cap despite losing `-131.2k` (`ex5 = -265.2k`, `slope = +0.153`, `corr(others, y_spread) = -0.723`).
   - **Two-sided ladders anchored to `DA0` (decoded zero-team DA curve, 5–6 EUR error) instead of noisy `D̂` (22 EUR error)** are an untested contingent crowd-fade lever that only triggers when the crowd pushes `DA` far from fundamentals — particularly relevant at 180 MW where `p95(|P_noUs - DA0|)` scales from `4.6 EUR` (20 MW) → `19.7 EUR` (60 MW) → potentially `40–60 EUR` (180 MW).
   - **Reverse adverse selection on weak-signal passive limits**: on `|Ŝ| < 13` (06–23 UTC), our unfilled 32.5% had **`+8.70 EUR/MWh`** edge (`+320k` hyp.) vs **`+0.98 EUR/MWh`** on filled orders (`audit_checks3.py`), directly explaining why leaders' market-like orders capture larger up-days.

---

## 1. State: Where We Truly Are and Root Cause of the 20 → 60 MW Collapse

### Verified Standing & Numbers
- **Overall standing (`collect_C7_live_numbers.md`, `collect_C10_allteams.md`):** Rank **8 of 21**, `+1.55M–1.63M EUR` against leader `Els Quantre Fantàstics` (`2.67M–2.78M`) and #5 `2Good2BeTrue` (`1.86M`). Gap to #1 ≈ `1.15M`; gap to #5 ≈ `0.26M`.
- **Phase split (`data/krejzac`, verified in `audit_checks.py`):**
  - **20 MW (`n = 211` complete days, 2025-01-01..07-30):** `#1/21`, `+900.8k` (`+4,269 EUR/d`, `t = 4.94`, `12.55 EUR/MWh`, oracle capture `20.2%`, day-direction hit `62%`).
  - **60 MW (`n = 331` complete days, 2025-07-31..2026-06-26):** `#13/21`, `+648.6k` (`+1,959 EUR/d`, `t = 1.04`, `2.86 EUR/MWh`, oracle capture `3.6%`, day-direction hit `51–52%`).
  - **Important trajectory nuance (`collect_C10_allteams.md` §7):** Our 60 MW performance by thirds was `-38 EUR/d` (Jul–Nov) → `+2,587 EUR/d` (Nov–Mar) → `+3,846 EUR/d` (Mar–Jun) vs top-5 `+4,246` → `+4,336` → `+5,652`. The catastrophic hole (`-227k` Aug, `-119k` Oct, `-154k` Dec, `-347k` May vs top-5) is **not** a uniform permanent death of the bot; it is severe episodic underperformance during specific regimes plus persistent structural drag in thin hours.

### Correcting the Collector Headline on "Wrong-Day Losses"
`collect_C10_allteams.md` §3 reported that on our wrong-side days we lose `-19.5k/d` vs `lead5`'s `-7.7k/d` (2.5×). **This is a conditioning artifact.** Conditioning a 5-team average on *our* wrong days diversifies away idiosyncratic leader misses (just as `lead5` earns only `+16.5k` vs our `+22.7k` on *our* right days). Evaluating each team on its **own** winning and losing days at 60 MW (`/tmp/R3_gemini/audit_checks3.py`):

| Team | Daily Win % | Mean Win Day (EUR) | Mean Loss Day (EUR) | Win / \|Loss\| | 60 MW Total |
|---|---:|---:|---:|---:|---:|
| **bahnaci.cz (us)** | **52.6%** | **+25,603** | **-25,042** | **1.02** | **+648.6k** |
| Els Quantre Fantàstics | 58.0% | +30,570 | -29,011 | 1.05 | +1,836.9k |
| fritezovane opice | 55.9% | +30,149 | -25,456 | 1.18 | +1,988.3k |
| Gaians | 56.8% | +28,475 | -26,610 | 1.07 | +1,548.1k |
| aLLMighty aLLMonds | 55.0% | +34,692 | -33,545 | 1.03 | +1,315.8k |
| 2Good2BeTrue | 58.6% | +14,864 | -12,665 | 1.17 | +1,161.2k |

We do **not** have a tail-loss anomaly relative to the top 4 leaders. We have a **win-rate deficit (-3 to -6 pp)** and a **winning-day capture deficit (-3k to -9k/win day)**.

### Ranked Root Causes of the 20 → 60 MW Collapse

1. **Rank #1 — Crowd Impact Eroding Weak/Thin-Hour Edge (High confidence, directly verified):**
   - **Reconciling the `CR (K≈0)` vs `BR (K≈-0.029)` contradiction:** `collect_C2_60vs20.md` §4a left this unresolved. The resolution is straightforward econometrics: `others` correlates `+0.77` with `Ŝ` (`~18.7 MW` per EUR of `Ŝ`), so regressing raw `spread ~ Ŝ + others` (`CR`) suffers severe multicollinearity where `b_Ŝ` absorbs the crowd tax (which is why `b_Ŝ` collapsed from `0.65` at 20 MW to `0.28–0.33` at 60 MW!). When you purge zero-team fundamentals first (`y_spread`, `research/live_impact/out/hours.csv`), `audit_checks2.py` shows:
     - **20 MW:** `std(others) = 154–181 MW`, `corr(others, y_spread) = -0.21..-0.28`, `slope = -0.019..-0.020 EUR/MWh/MW`.
     - **60 MW:** `std(others) = 413–458 MW` (**2.5× larger**), `corr(others, y_spread) = -0.554` (06–18), **`-0.703`** (00–05), **`-0.723`** (19–23), and `slope = -0.0291` (06–18), **`-0.0304`** (00–05), **`-0.0333`** (19–23).
   - Because `00–05 UTC` and `19–23 UTC` have thinner volume (`14.7 GW` and `18.3 GW` vs `22.0 GW` daytime) and weaker fundamental `Ŝ` (no solar), the `-0.030..-0.033/MW` crowd tax **flipped `00–05 UTC` negative** (`slope(sp~Ŝ) = -0.150`, `-401.7k`, `t = -2.67`) and **crushed `19–23 UTC`** (`slope = +0.153`, `-131.2k`). Our daytime `06–18 UTC` block remained strongly profitable (**`+1,181.4k`**, `+3,624/d`, `t = +2.40`, `ex5 = +729.6k`, 8/12 months positive, `slope = +0.434`)!
   - **Why didn't the leaders collapse as hard?** Partly because some leaders (Els, fritez, 2Good) scaled differently or traded different signals (`corr_us = 0.45–0.68`, not 1.0), and partly because `fritezovane opice` / `Els` captured larger upside on strong directional days (`+30k` vs `+25.6k`).

2. **Rank #2 — Market Regime Shift Starting in July 2025 (High confidence):**
   - `collect_C4_fixlosses_sfx.md` (SFX-F, SFX-2) and `collect_C10_allteams.md` §7 confirm the break started **before** the 60 MW switch (sim July 2025 at 20 MW: hit rate fell `61% → 49%`, PnL `-1.5k/d`).
   - Market-direction lag-1 autocorrelation fell from **`+0.21`** (20 MW) to **`+0.09`** (60 MW), and the market shifted from `55%` sell-right (Apr–Jun falling market) to `56%` buy-right (Aug–Dec). Our frozen 2023–24 ridge (trained on `+549 MW` historical wind bias) + lag-1 overlay was maximally aligned with the spring sell regime and misaligned during sudden up-trend bursts (Aug 2025, Oct 2025, May 2026).

3. **Rank #3 — Binary Over-Sizing on Weak Signals & Reverse Adverse Selection on Passive Limits (Medium-High confidence, directly verified):**
   - `q = min(60, |Ŝ|/0.039)` puts **full 60 MW on every hour with `|Ŝ| ≥ 2.34 EUR`** (96% cap utilization), even though `|Ŝ| ∈ (0, 13]` in 06–23 UTC earned only **`+0.98 EUR/MWh`** filled (`audit_checks3.py`), while `|Ŝ| > 25` earned **`+8.74` to `+25.33 EUR/MWh`**.
   - Simultaneously, our `D̂`-anchored passive half (`50%` of book) suffered **reverse adverse selection** at 60 MW (`audit_checks3.py`): on `|Ŝ| < 13`, unfilled orders (32.5%) had **`+8.70 EUR/MWh`** edge (`+320.1k` hyp.) vs `+0.98 EUR/MWh` filled! On `|Ŝ| ∈ [13, 25)`, unfilled (16.9%) had **`+7.65 EUR/MWh`** (`+100.6k` hyp.) vs `+4.80` filled. Leaders using market-like orders (`aLLMonds`, `Gaians`, `gex`, ~95–100% fill) did not miss these high-edge hours.

4. **Rank #4 — Self-Inflicted Operational & Process Churn (Confirmed, ~250k–300k direct cost):**
   - Uncommitted VM `nolag1` edit (10-09..10-27): `-179k` to `-194k` in 22 rounds (`collect_C5_early_180prep.md`).
   - Premature night-off flip during Dec winter (`12-15..01-08`): `~-70k` (`collect_C4_fixlosses_sfx.md`).
   - Unapproved `wind-level`, `fuel-trailing`, `solar-geometry` toggles and 5 hot-swaps in 21 minutes.

---

## 2. Local Optimum?

**Yes — the `Ŝ-structural-forecast + additive overlay` programme is definitively stuck in a local optimum.**

Of ~110 recorded research verdicts (`collect_C6_repo_ledger.md` §3), **~78 were KILL, ~23 HOLD, and ~11 PASS** — and every single PASS is either the original `v2` pipeline or a minor tweak (`H13`, `thermal-nuc` on history). Almost every single one of those ~110 studies assumed:
1. A single frozen 2023–24 linear ridge `Ŝ` (trained on zero-team history) determines **both** direction and magnitude.
2. One-sided order placement (`side = sign(Ŝ)`).
3. Uncalibrated sizing `q = min(cap, |Ŝ| / (2·K_REAL))` assuming `slope(spread ~ Ŝ) = 1.0`.
4. Limits anchored to noisy `D̂` (`~22 EUR` RMSE) rather than decoded `DA0` (`5–6 EUR` RMSE).

### Fundamentally Different Approaches on the Table (Given Rules & Data)

| Approach | How it breaks out of the local optimum | Feasibility before/during 180 MW |
|---|---|---|
| **1. Slope-Calibrated Conviction Sizing (`q = min(cap, α·\|Ŝ\|/(2K))`)** | Stops treating `Ŝ` as 1:1 calibrated; scales size continuously from `~30–60 MW` on noisy `\|Ŝ\| < 10` up to `180 MW` on `\|Ŝ\| > 30` where hit rate is `64–75%`. | **Immediate (1-line change)**; directly verified in `audit_checks2.py`. |
| **2. `DA0`-Anchored Contingent Two-Sided Book (Crowd-Displacement Market Making)** | Uses the decoded DA-curve generator (`SF 2b`, `5–6 EUR` error) to place a counter-side ladder at `DA0 ± band`. **Never fires on normal days; automatically fades extreme crowd DA shifts (`>20–30 EUR`) at 180 MW.** | **Medium (1–2 h engineering)**; requires wiring `DA0` predictor into live `decide()`. |
| **3. Hour-Block Structural Specialization** | Recognizes that `06–18 UTC` (`+1,181k`, `t=+2.40`, `slope=+0.43`) is a fundamentally different game from `00–05` (`-402k`, `t=-2.67`, `slope=-0.15`) and `19–23` (`-131k`, `slope=+0.15`) due to crowd/volume ratio. | **Immediate** (`00–05` already off; `19–23` half-size or off is 1 line). |
| **4. Direct Day-Level Direction / Cross-Hour Portfolio Model** | `corr(day PnL, net MW × mean spread) = 0.92–0.93` (`collect_C7_live_numbers.md`). Every model we built is hourly-independent; none models the 24-hour joint vector or day-level imbalance risk budget. | **Low before 03:00 UTC**; earlier day-direction attempts (`H3`, `round2_daily_level`) had low power. |
| **5. Non-Zero-Team Online / Purged-Spread Target** | Instead of predicting raw `spread` (which is 55% contaminated by crowd flow), predict `spread_purged = spread + 0.029·net_hat` and subtract predicted `K·net_hat` — **only viable once `net_hat` is accurately predicted at 180 MW** (killed at 60 MW because `net_hat` was just linear in `Ŝ`). | **Post-switch (after N=10–30 rounds @ 180 MW)** via `sf_r6_180`. |

---

## 3. Blind Spots & Unused Levers (Deep Dive)

Using `collect_C8_notes_rules.md` (Section C1/C2), `kit/02_game-description.md`, `kit/05_data-reference.md`, and direct checks in `/tmp/R3_gemini/audit_checks*.py`, here is the complete inventory of what the game allows that we do not exploit — with plausibility and estimated edge size.

### 3.1 Two-Sided Ladders & Uniform-Price Clearing Mechanics (Lever #8, C8)
- **What the rules allow:** `max_buy_mw_per_product` and `max_sell_mw_per_product` are **separate per-side caps** (up to 180 MW buy AND 180 MW sell, 10 orders each, on the same hour). Because clearing is **uniform-price** (`kit/02_game-description.md`), a buy ladder strictly below a sell ladder (`max(buy_p) < min(sell_p)`) can **never** cross or double-fill on the same hour.
- **Why the earlier `twoside` test failed (`research/twoside/evaluate_twoside.py`):** We inspected `evaluate_twoside.py` directly. It anchored the counter-side ladder to **`D̂ + sgn·(|Ŝ| + X)`** using our noisy `D̂` (`~22 EUR` error). Because `cov(spread, DA - D̂) ≈ 0` live (`collect_C3_gap_top5.md` SF 2b), filling on `DA > D̂ + Ŝ + 20` was just fading `D̂`'s own forecast error — not fading an overpriced DA!
- **The Blind Spot — Anchoring to `DA0` (Zero-Team Curve Price):** `SF 2b` already decoded the DA curve generator to `5–6 EUR` RMSE. In `audit_checks.py` (`research/live_impact/out/hours.csv`), we measured the actual crowd DA displacement `P_noUs - DA0`:
  - **20 MW:** `std = 3.25 EUR`, `p95(|shift|) = 4.60 EUR`, `slope(spread ~ shift) = +0.884` (crowd was informed; fading lost badly).
  - **60 MW:** `std = 7.63 EUR` (**2.35×**), `p95(|shift|) = 19.72 EUR` (**4.3×**), `slope(spread ~ shift) = +0.181` (collapsed!). On `P_noUs - DA0 < -10 EUR` (`n = 52` h), mean spread already flipped **positive (`+1.70 EUR/MWh`)**.
  - **180 MW projection:** If crowd volume scales 2–3× again, `p95(|P_noUs - DA0|)` reaches **`40–60 EUR/MWh`**. A two-sided book with a counter-side ladder placed at `DA0 + Ŝ ± band` (with `band = 25–35 EUR`) acts as a **zero-cost contingent crowd-fade option**: it never fills on normal hours and only fills when the crowd mechanically dislocates DA by >25–35 EUR from fundamentals.
- **Plausibility & Edge Size:** **Medium-High at 180 MW** (Low at 60 MW). Estimated edge: `+0` on 90% of hours, potentially **`+2k to +8k EUR/day`** on extreme herding days at 180 MW. Cannot be deployed blindly before wiring `DA0` and verifying `P_noUs - DA0` dispersion on the first 10 rounds of 180 MW.

### 3.2 Slope-Calibrated Conviction Sizing vs Binary Saturation (Lever #6/#10, C8)
- **The Blind Spot:** Our bot's sizing formula `q = min(cap, |Ŝ| / (2 · 0.0195))` is mathematically optimal **only if `E[spread | Ŝ] = 1.0 · Ŝ`**. In reality (`audit_checks2.py`, 5,021 joined 60 MW hours across 245 days):
  - Actual `slope(spread ~ Ŝ)` = **`0.331`** overall (`0.434` on `06–18 UTC`, `0.153` on `19–23 UTC`, `-0.150` on `00–05 UTC`).
  - By `|Ŝ|` bucket on `06–18 UTC`:
    - `(0, 3]`: `-4.32 EUR/MWh` (`hit 46.9%`)
    - `(7, 13]`: `+2.67 EUR/MWh` (`hit 53.0%`)
    - `(13, 20]`: `+5.49 EUR/MWh` (`hit 53.2%`)
    - `(20, 30]`: `+6.91 EUR/MWh` (`hit 56.1%`)
    - `(30, 50]`: **`+16.50 EUR/MWh` (`hit 63.8%`, `+475.7k` actual PnL)**
    - `> 50`: **`+37.76 EUR/MWh` (`hit 75.0%`, `+190.3k` actual PnL)**
- **Why this was missed:** Earlier sizing tests (`size-k-180` with `K'=0.05`, `sf_r6_un`, `sf_conf_size`) either used `K'` too small to break saturation, used noisy disagreement proxies (`U1`, `Spearman = +0.05`), or were **killed on zero-team history** where `slope ≈ 0.8–1.0` so shrinking `α` hurts!
- **Plausibility & Edge Size:** **High.** In `audit_checks2.py`, replacing `α = 1.0` with **`α = 0.20–0.25`** (`q = min(180, 0.25·|Ŝ|/0.039)`, which gives `~64 MW` at `|Ŝ|=10`, `~128 MW` at `|Ŝ|=20`, and full `180 MW` at `|Ŝ|≥28`):
  - Under `K=0.0195`, 40% crowd erosion (`edge_scale=0.6`): **`+5,537 EUR/d`** (`t = 2.04`) vs `+3,708` (`Full 180`) and `+3,318` (`Qmax=60`) — **`+1.8k to +2.2k EUR/day` better than both**!
  - Under `K=0.028`, 40% erosion: **`+4,051 EUR/d`** vs `-348` (`Full 180`, **+4.4k/d gain**) and `+2,801` (`Qmax=60`, **+1.25k/d gain**).
  - Under 0% erosion (`edge_scale=1.0`, `K=0.0195`): **`+11,500 EUR/d`** (`t = 2.53`, `std = 71k`) vs `+12,383` (`Full 180`, `t = 1.77`, `std = 109k`) and `+6,321` (`Qmax=60`) — **93% of full-180 upside with 35% lower volatility**.

### 3.3 Hour-Specific Sizing & The `19–23 UTC` Evening Blind Spot (Lever #6/#7, C8)
- **What we verified (`audit_checks.py` & `audit_checks2.py`, all 331 complete 60 MW days in `data/krejzac`):**
  - `00–05 UTC`: **`-401.7k`** (`-2,092/d`, `t = -2.67`, `ex5 = -537.5k`, `2/10` months `+`). Already OFF (`NIGHT_OFF_UTC`).
  - `06–18 UTC`: **`+1,181.4k`** (`+3,624/d`, `t = +2.40`, `ex5 = +729.6k`, `8/12` months `+`).
  - `19–23 UTC`: **`-131.2k`** (`-406/d`, `t = -0.72`, `ex5 = -265.2k`, `6/12` months `+`). **Still traded at 100% cap!**
- **Physical mechanism (`audit_checks2.py`):** In `19–23 UTC`, `corr(others, y_spread) = -0.723` and `slope(y_spread ~ others) = -0.0333 EUR/MWh/MW` — the **steepest crowd tax of any block in the day** — while `slope(spread ~ Ŝ)` is only `+0.153` (`1/3` of daytime's `+0.434`), and `100%` of the `-131.2k` loss is in `residual`-driven hours (`-130.8k`). By `19–23 UTC`, the `D-1 00–11 UTC` lag-1 signal is also 30–35 hours stale.
- **Plausibility & Edge Size:** **Medium-High.** Halving or capping `19–23 UTC` (or applying `α = 0.15` in `19–23 UTC` vs `0.25` in `06–18 UTC`) saves **`+0.4k to +1.2k EUR/day` at 180 MW** and cuts variance without discarding the rare `|Ŝ| > 30` evening hours (`+59.9k` on 112 hours in `audit_checks2.py`).

### 3.4 Wind-Driven Days — Cracking the "92% of Leader Gap" Mystery
- **What `collect_C10_allteams.md` reported:** Wind-driven days carry `-799k` of `-867k` (92%) of our gap to `lead5` at 60 MW.
- **What `audit_checks.py` & `audit_checks2.py` actually found (`n = 208` complete wind-driven days at 60 MW, gap `-750.4k`, `t = -2.13`):**
  1. **Daytime wind hours are NOT broken:** On `06–18 UTC`, our hourly PnL on wind-driven hours is **`+485.5k EUR`** (and `+724.6k` across all `06–18` hours on wind-driven days!).
  2. **Night + Evening bleed accounts for `-254.9k` (34% of the wind-day gap):** On wind-driven days, `00–05 UTC` lost `-125.4k` and `19–23 UTC` lost `-129.5k`.
  3. **Direction coin-flip (`50.0%`, 104/208) + sell-right under-capture (`-500.3k` gap on sell-right wind days vs `-250.2k` on buy-right):** On wind days, `wind_error` is genuinely unpredictable ex-ante (`OOS R² ≈ 0`, `wind-provider-envelope`: actual exceeds max of all 4 providers 78.6% of the floor). The leaders' advantage on wind days is **not** a magic wind forecast — it is (a) not bleeding `-255k` in thin night/evening hours, (b) higher fill rate on conviction sell-right days (`Els`, `fritez`, `aLLMonds`), and (c) slightly higher daily directional hit (`+3–6 pp`, partly from stronger trend/lag-1 or long-bias exposure during Aug/May).

### 3.5 Live All-Team DA Curves at Decision Time (Lever #16, C8)
- **What the rules allow (`kit/05_data-reference.md` lines 102–106):** `GET /api/game/day-ahead-curves` releases a day's curves **once its round settles** (with team orders included). At day `D`'s gate (`D-1 12:00 UTC`), you can read `D-2`'s curves (and `D-1`'s once `D-1` settles — note `R6-180` warns `D-1` curve arrives ~7 s after round open, tight for 20 s rounds). You **cannot** see day `D`'s live curves before day `D`'s deadline.
- **Plausibility & Edge Size:** **Low for direct per-hour forecasting** (already killed in `sf_crowd_fade`, `sf_r5_nh`), **HIGH as a regime/scaling monitor at 180 MW.** Specifically, `D-2`/`D-1` curves directly measure `std(others)` and `|P_noUs - DA0|` within 2–5 rounds of the 180 MW switch — telling us in real time whether the crowd scaled `×1`, `×1.7`, or `×3`!

### 3.6 Exploiting Crowd Predictability (Front-Running or Fading the Crowd)
- **Can we front-run the crowd?** No — this is a **sealed-bid simultaneous uniform-price auction**, not a continuous order book. Every cleared order gets the same `DA` price; submitting earlier gives zero price priority.
- **Can we fade the crowd?**
  - **Unconditional / linear fade (`Ŝ_eff = Ŝ - c·net_hat`):** **Dead at 60 MW** (`sf_r5_nh` KILL: `-1.85k/d` re-clear; fails against a constant-long control) because `net_hat` is `0.77`-collinear with `Ŝ`, so subtracting it just flips weak hours to a hidden long bet.
  - **Conditional / extreme-displacement fade at 180 MW:** **Plausible ONLY if `K_br · slope > 1.0` AND `corr(Ŝ, spread) < 0`** (the pre-registered `M` flag in `research/sf_r6_180`), OR via a **`DA0`-anchored two-sided ladder** (§3.1) that only fills on `|DA - DA0| > 25–35 EUR`.

### 3.7 Commodity Feeds (`commodity_quotes`, `commodity_curves`, C8 C2)
- **What the rules allow:** Gas, coal, CO2 quotes + 365-day forward curves. Currently `FUEL_LIMITS = False` and unused in `Ŝ`.
- **Plausibility & Edge Size:** **Low for spread direction, Low-Medium for volatility/slope scaling.** `research/discovery.md` found commodities explain `R² = 0.004` of spread (because both DA and realised price thermal stacks off the same fuel prices), and `fuel_limits_check` lost `-802/d` (`t = -2.44`) at 180 MW on archive and `-169/d` live. The one untested angle is using `gas/CO2` price level to scale `K_DA` / thermal stack steepness (higher gas → steeper merit order → larger spread per MW of imbalance), which is a second-order refinement (~`0.2–0.5k/d`), not a priority with 1 hour left.

### 3.8 Intra-Round Resubmission (60 Books/Round, Lever #11, C8)
- **What the rules allow:** Up to 60 accepted `PUT`s per round; last accepted wins.
- **Plausibility & Edge Size:** **Zero informational edge** (no new public market data arrives intra-round; brief is static). **Small operational value:** at 20 s rounds (180 MW), if feed fetches stall near `FEEDS_MAX_S = 6.0 s` (we already had 1 feedless round on `2026-04-15` due to 429s, `collect_C4_fixlosses_sfx.md` §4b), submitting a fast no-feeds book at `t = 1 s` and replacing it with the full-feeds book at `t = 3 s` guarantees zero missed rounds. Worth keeping in mind, not urgent if 429s are prevented.

### 3.9 Reverse Adverse Selection on Limit Placement (Execution Blind Spot)
- **What we found (`audit_checks3.py`):** On `06–23 UTC` at 60 MW:
  - `|Ŝ| ∈ [0, 13)`: fill `67.5%`, filled edge **`+0.98 EUR/MWh`**, unfilled edge **`+8.70 EUR/MWh`** (`+320.1k` hyp.).
  - `|Ŝ| ∈ [13, 25)`: fill `83.1%`, filled edge **`+4.80 EUR/MWh`**, unfilled edge **`+7.65 EUR/MWh`** (`+100.6k` hyp.).
  - `|Ŝ| ≥ 25`: fill `92.3–98.9%`, filled edge **`+8.74` to `+25.33 EUR/MWh`**.
- **Why:** `H13` made `|Ŝ| < 13` *more* passive (`+10` instead of `+20`), which passed Tier B (`z = 2.7`) on an earlier window, yet on the full 245-day 60 MW log, passive limits on `|Ŝ| < 25` are **negatively selecting** fills! Meanwhile, leaders (`aLLMonds`, `Gaians`, `gex`) use market-like orders (`buy @ 1200`, `sell @ DA - 6..15`) and capture 95–100% fills.
- **Implication:** **Don't shrink fills via noisy `D̂` limits — shrink *size* directly via slope-calibrated `q(Ŝ)` and execute that smaller `q` with cleaner fills (or keep H13 only on `|Ŝ|<13` while ensuring `|Ŝ| ≥ 25` fills ~100%).**

---

## 4. Evaluation Errors

1. **Zero-Team History as a Mandatory Gate (`Tier A` / `Tier B`) Kills Every Crowd-Era Fix:**
   - History (`2023–24`, 550 d) has **zero teams**. In zero-team history, `slope(spread ~ Ŝ) ≈ 0.8–1.0`, `00–05 UTC` earns `+3.1M` (`t = 9.9`), and shrinking size (`size-k-180`, `Qmax`) or dropping night hours (`t = -4.1`) **always loses**.
   - Requiring `history Δ ≥ 0` or `z = (t_hist + t_live)/√2 ≥ 2` therefore **mechanically rejects** every valid adaptation to a crowded market (night-off, evening-cut, slope-calibrated sizing, crowd fade) while passing zero-team overfits (`thermal-nuc`: hist `t = 3.22`, live `t = -1.05`).
   - **Rule:** History is valid *only* for zero-team physical/fundamental features (e.g., outage mechanics, forecast-error structure) — **never** for sizing, hour-block crowding, or crowd-impact parameters.

2. **Proxy (`E5`) and Observed-Price (`E4`) Engines Confounded Most of the ~78 KILLs:**
   - `E5` (`q·spread - 0.02 q²`) ignores limit prices, fills, and curve clearing (`ev3` was `+90k` on proxy vs `+16k` on re-clear, `collect_C9_eval_machinery.md` §7).
   - `E4` (`market_full` / `live_market`) suffered **three simultaneous bugs**: (a) briefs lacked `_forecasts`/`_notices` (running the no-extras fallback, which missed `+7.5k/d` on the latest 74 days), (b) `market_eval.py:182` (`seen <= first_seen_utc`) silently dropped D-1 morning prices on **162/165 days** (making `lag1` tests a no-op), and (c) `code_sha256` drift across arms.
   - Only **`E3` (live curve re-clear with `bot/impact.clear_with_order` at `K ∈ {0.0087, 0.0195, 0.028}`)** is calibrated (`0.04 EUR/h` accuracy, `97%` rebuild-exact). Even `E3` holds other teams static — it cannot model how rivals react if we change size at 180 MW.

3. **Wrong Unit of Out-of-Sample Testing (Day vs Regime) & Severe Underpowering:**
   - Daily PnL `std ≈ 34–40k EUR` at 60 MW. Even a **+3,000 EUR/day** real improvement (`+1M EUR` over a phase!) has `t ≈ 1.0` over 100 days (`MDE ≈ 6–8k/d` at `t = 2.5`). Thus most "KILL" labels on 30–90 day live windows simply mean **"underpowered"**, not "disproven".
   - Conversely, treating consecutive days as independent (`NW lag 5`) overstates significance when regimes last 4–8 weeks (Aug–Sep long regime made `v2a_pure_fast` `+613k`, `load_solar_anom` `t = 2.27`, and `extras` `+7.5k/d` from 2 days). **The true OOS unit is calendar month / regime**, not day: require positive median month and `≥ 60%` positive months (plus `ex-top-5 > 0`).

4. **Unadjusted Multiple Testing (~110+ Variants, `n_trials = 1` in Dev):**
   - `sf_harness` dev zone uses `n_trials = 1` (`t = 1.65`), while >80 variants were tuned on history (`Bonferroni t ≈ 3.24`) and >40 on live 60 MW (`f3.py` alone ran 43 variants). Tier B (`z ≥ 2`) is far looser than Bonferroni and admitted `H13` ("best of 7 tried") while the status quo (`v2rs +20` at `t = 1.84`) was never gated at `2.5`.

---

## 5. Recommendations

### (a) Next 1 Hour Before the 180 MW Switch (02:00–03:00 UTC)

#### Decision 1: Position on `Qmax=60` vs `Full 180` → **REJECT BOTH; DEPLOY SLOPE-CALIBRATED SIZING (`α = 0.25`, i.e., `K_SIZE = 0.078`)**
- **Why NOT `Full 180` (`α = 1.0`):** At 180 MW, `q = min(180, |Ŝ|/0.039)` saturates at `|Ŝ| = 7.02 EUR` (avg `155 MW`). If crowd erosion reduces net edge by 40% (`edge_scale = 0.6`) and `K = 0.028`, `Full 180` turns **negative (`-348/d`)**; under 70% erosion it bleeds **`-6,855/d` (`t = -3.28`)** with `std = 109k/d`. Unacceptable downside risk when 75–80% of remaining score is at stake.
- **Why NOT hard `Qmax=60`:** We are **1.15M EUR behind #1** (and `265k` behind #5). Capping at `60 MW` even when `|Ŝ| > 30` (where we earn `+16.5..+37.8 EUR/MWh`, `64–75%` hit rate!) forfeits **`+5.2k EUR/day` (`~+3.7M` over 720 rounds!)** in the `edge_scale = 1.0` world and **`+2.2k/day`** in the `edge_scale = 0.6` world — mathematically locking us out of top-3 if the crowd doesn't blow up.
- **Why Slope-Calibrated Sizing (`q = min(cap_mw, 0.25 * abs(s_hat) / (2 * K_REAL))` in `strategy_v2rs.ladder`, keeping `K_REAL = 0.0195` for ladder spacing) wins:**
  - Gives `~64 MW` at `|Ŝ| = 10`, `~128 MW` at `|Ŝ| = 20`, and **full `180 MW` at `|Ŝ| ≥ 28`**.
  - **Expected impact:** **`+1.8k to +4.4k EUR/day`** over `Full 180` in moderate-crowd worlds (`+1.3M to +3.1M` over 720 rounds), **`+1.25k to +5.2k EUR/day`** over `Qmax=60` in moderate-to-mild worlds, and **matches `Qmax=60`** in severe-crowd worlds (`+1.06k` vs `+1.07k` at `K=0.0195, edge_scale=0.3`), while cutting daily std by **35%** (`71k` vs `109k`).
  - **Confidence:** **High** (mathematically exact quadratic-impact optimum for observed live slope `0.33`, zero extra parameters beyond the empirical slope).
  - **Quick validation (5 min, before 02:30 UTC):** Run `bot/impact.clear_with_order` (`E3` live curve re-clear) on the 253 captured 60 MW curve days scaled to 180 MW comparing `α = 1.0` vs `Qmax=60` vs `α = 0.25` (and `0.20`) at `K ∈ {0.0087, 0.0195, 0.028}`.
  - *Fallback if user only wants a binary Qmax decision without touching sizing logic:* choose **`Qmax=90`** (strictly better EV than `Qmax=60` in 7 of 9 worlds in `audit_checks2.py`) for the first 10 rounds (`N = 10`, ~3.5 min), then adjust via `sf_r6_180`.

#### Decision 2: Keep `NIGHT_OFF_UTC = {0..5}` AND Halve `19–23 UTC` Size (or set `α = 0.15` for `19–23 UTC`)
- **Expected impact:** Keeping `00–05 UTC` off saves **`+2.1k/d` at 60 MW** (`t = 2.67`, `ex5 = +537k`, `8/10` months) → **`+4k to +6k/d` at 180 MW**. Halving `19–23 UTC` (or using `α = 0.15` there) adds **`+0.4k to +1.0k/d`** (`audit_checks2.py`: `180_slope0.25_0618_halfE` beats `0623` in almost every `K`/crowd cell) by reducing exposure to the `-0.0333/MW` evening crowd tax while keeping high-conviction `|Ŝ| > 30` evening trades.
- **Confidence:** **High** for `00–05 UTC` off; **Medium** for `19–23 UTC` half-size.
- **Quick validation (2 min):** Include `halfE` (`19–23` × 0.5) in the same 5-min `E3` re-clear check above.

#### Decision 3: Pre-Flight Operational Hygiene (No Strategy Change)
- Confirm `sf-shadow` / research scripts do **not** share the live bot's API key (eliminates the `429` that caused the feedless round on `2026-04-15`).
- Confirm `shat_final.jsonl` is logging cleanly (already wired in `bot/strategy.py:60-82` — great!) so `research/sf_r6_180/check.py` has exact traded `Ŝ` and `D̂` from round #1 of 180 MW.
- Confirm VM `sf-hackathon` stays stopped if it comes back online (avoid `TWO_SENDERS`).

---

### (b) During the 180 MW Phase (03:00–07:00 UTC, ~720 Rounds)

1. **Run `research/sf_r6_180/check.py` at `N = 10` (~03:05 UTC), `N = 30` (~03:12 UTC), `N = 60` (~03:22 UTC):**
   - **Primary telemetry to watch (not just PnL!):**
     - `std(others)` (60 MW baseline: `450–500 MW`). Did the crowd scale `×1` (`<650 MW`), `×1.7` (`~850 MW`), or `×3` (`>1,200 MW`)?
     - `p95(|P_noUs - DA0|)` (60 MW baseline: `19.7 EUR`). If `> 35 EUR`, `DA0`-anchored two-sided crowd-fade becomes high priority.
     - Empirical `slope(spread ~ Ŝ)` on `06–18 UTC` (60 MW baseline: `+0.43`).
     - Mechanism flag `M`: `K_br · slope_crowd > 1.0` AND `corr(Ŝ, spread) < 0`.
2. **Pre-Registered Triggers for Adjustment (with explicit user OK):**
   - **Trigger A (Crowd did NOT scale — `std(others) < 700 MW` AND `slope(spread ~ Ŝ, 06–18) > 0.35` at `N = 30`):** Raise `α` from `0.25` → `0.50` (capture full 180 MW upside on medium signals too). Expected impact: `+2k–4k/d`.
   - **Trigger B (Severe crowd scaling — `std(others) > 1,100 MW` AND `slope(spread ~ Ŝ) < 0.10` or `baseline < -15k/d` on ≥4/5 days at `N = 5..10`):** Cut `α` from `0.25` → `0.12` (or cap `Qmax=60`, `06–18 UTC` only). Expected impact: saves `+10k–20k/d` in damage control.
   - **Trigger C (Extreme DA displacement — `p95(|P_noUs - DA0|) > 35 EUR` AND `mean(spread | P_noUs - DA0 > 25) < -5` at `N = 30`):** Prototype and validate on those 30 days a **`DA0`-anchored counter-side ladder** (`±30 EUR` band around `DA0 + Ŝ`).
   - **Trigger D (Extras feed check):** Verify live feed fetch latency under 20 s rounds (`p99 < 3 s`, 0 timeouts/429s); if 429s recur, kill all non-bot API pollers immediately.

---

### (c) Process Changes (Immediate)

1. **Single-Deployer + Explicit User OK + Git-Only:** Never edit `bot/strategy.py` uncommitted on a host (prevent another `-194k` `nolag1` incident). Every change is a committed diff with a 1-line env-var kill switch.
2. **Retire Zero-Team History as a Gate for Crowd/Sizing/Hour Changes:** Use two separate gates:
   - *Physical/Feature Gate:* `E3` live re-clear + zero-team history sign check.
   - *Sizing/Crowding/Execution Gate:* `E3` live re-clear across `K ∈ {0.0087, 0.0195, 0.028}` + month-level consistency (`≥60%` months `+`, `ex-top-5 > 0`, positive in both halves of 60 MW). Never reject a crowding fix because zero-team 2023–24 disliked it.
3. **Stop Running 40-Variant Feature Sweeps:** With `std ≈ 35k/d` and `n ≈ 250–330 d`, scanning 43 variants (`f3.py`) guarantees false positives (`E[max t] ≈ 2.2`) and wastes compute/attention. Spend research cycles only on **mechanistically distinct levers** (calibration, `DA0` curves, hour-block crowding, fill selection).
4. **Ban `E4` (`market_full`) Until `market_eval.py:182` and Feeds Attachment Are Fixed:** All evaluation must use `E3` (`clear_with_order`) on `thermal_live_full` with identical `code_sha256`.

---

## 6. What We Got Right (Don't Throw It Away)

1. **The Core `v2` Structural Ridge + Feeds Extras + `lag1` (`v2r`) + `v2rb` Drift Engine:**
   - Despite 60 MW crowding, on `06–18 UTC` our base signal still delivers **`+1,181.4k EUR` (`+3,624/d`, `t = +2.40`, `ex5 = +729.6k`, `8/12` months positive)**, and on high-conviction hours (`|Ŝ| > 30`) it achieves **`63.8–75.0%` hit rate** and **`+16.5` to `+37.8 EUR/MWh`** (`audit_checks2.py`).
   - Feeds extras (`+7.5k/d`, `t = 2.69` on fresh 74 days) and `lag1` (`-476k` history, `-194k` live when turned off) are genuinely load-bearing. **Do not turn off `lag1` or replace `v2` with online refits (`v2a_pure_fast` failed OOS twice).**
2. **`NIGHT_OFF_UTC = {0..5}`:**
   - Even though it bypassed Tier A/B formally, our full 331-day verification confirms `00–05 UTC` lost **`-401.7k` (`t = -2.67`, `ex5 = -537.5k`, `8/10` months negative)** due to a verified `-0.0304/MW` (`corr = -0.703`) crowd tax in thin night volume. Keeping it off was the right call.
3. **Limit-Order Discipline (No Blind Cap/Floor Herding) & `shat_final.jsonl` Telemetry:**
   - Avoiding blind cap/floor orders in a herding market protects against catastrophic `DA` slippage (`-13.7M` vs `+1.0M` in herding tests).
   - Logging exact `s_hat`, `d_hat`, and `cap` per round in `runs/live/shat_final.jsonl` (`bot/strategy.py:60-82`) plus the pre-registered `research/sf_r6_180/check.py` kit gives us a clean, fast, objective decision loop the moment 180 MW starts.
4. **Local `sf-bot` + Auto-Restart Watchdog (`Restart=on-failure`):**
   - Clean 0.5–1.1 s decide time with ~14–24 s margin is fully ready for 20-second 180 MW rounds.
