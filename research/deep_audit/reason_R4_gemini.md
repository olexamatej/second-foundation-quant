# Deep Audit — Reasoner R4 (`R4_gemini`)

**Timestamp:** 2026-11-29 ~02:00 UTC (1 hour before 180 MW switch at 03:00 UTC)  
**Special Lens:** What the Top-5 leaders do that we don't — verified directly on `data/krejzac/` (542–566 days), `data/history/`, and merged live logs (`runs/live/pnl.jsonl` + `research/live60_diag/data/vm/pnl.jsonl` + `runs/live/v2rb_shat.jsonl`).  
**Scratch scripts (reproducible via `.venv/bin/python` from repo root):**
- `/tmp/R4_gemini/leaders_anatomy.py`
- `/tmp/R4_gemini/deep_dive_why.py`
- `/tmp/R4_gemini/counterfactuals.py`
- `/tmp/R4_gemini/leader_edge_check.py`

---

## Executive Summary

1. **Where we are:** Rank **8/21** (~1.55–1.63M EUR) vs leader `Els Quantre Fantàstics` (~2.67–2.78M EUR, gap ~1.15M EUR). We were **#1 at 20 MW** (+4,269 EUR/d, `t=4.94`, 20.2% oracle capture) and **#13 at 60 MW** (+1,959 EUR/d, `t=1.04`, 3.6% oracle capture). However, our 60 MW trajectory is **not flat-lined**: by sub-period we went from **−789 EUR/d** (Aug–Oct 25) → **+1,400 EUR/d** (Nov–Feb 26) → **+4,695 EUR/d** (Mar–Jun 26). We are back to making money, but the top 2 (`fritezovane opice` +9,860/d, `Els` +8,493/d in Mar–Jun) are making **2× as much**.
2. **What the leaders actually do differently (debunking 3 collector myths):**
   - **Myth 1 ("Leaders lose only −7.7k on wrong days vs our −19.5k" — C10):** **Conditioning artifact.** That table conditioned on *our* wrong-side days; reversing the conditioning shows `Els` loses −29.0k, `aLLMonds` −33.5k, and `Gaians` −26.6k on *their* losing days (vs our −25.0k). Four of the Top-5 are **larger and more active** than us (`|implied_avg_mw|` 31–45 MW vs our 29 MW; 0–1.5% abstain days). Only `2Good2BeTrue` is a low-variance/selective archetype (18.3 MW avg, 32.6% days `<5k`, Sharpe 0.17).
   - **Myth 2 ("All Top-5 just got lucky on 6 August trend days"):** Over the full 355 Phase-60 days (`leader_edge_check.py`), **`fritezovane opice` (+1,275k, `t=+1.98`, ex-top-5 `+646k`)**, **`Els` (+961k, `t=+1.64`, ex-top-5 `+439k`)**, and **`Gaians` (+919k, `t=+1.73`, ex-top-5 `+463k`)** have a real, persistent edge over us. Conversely, `aLLMonds` (`t=+0.56`, ex5 `−202k`), `2Good2BeTrue` (`t=+0.49`, ex5 `−223k`), and `gex` (`t=+0.17`, ex5 `−394k`) are **statistically indistinguishable from us** once top-5 days are removed.
   - **What Top-3 actually capture that we don't:**
     1. **Better directional hit rate (+6–11 pp):** 55.6–60.1% on `implied_avg_mw` days vs our **49.3%**; **2× our wind-component capture slope** (`17.2–18.2` vs `9.3`) and **2–3× our solar-component capture slope** (`18.5–25.5` vs `8.5`), plus strong **06–09 UTC morning-ramp capture** (`+32 to +84`, `t=1.3..3.6`) where our slope is **`−0.4` (`t=0.0`)**.
     2. **Weekend + Wind asymmetry (the single biggest dollar leak):** **More than half (−495k of −921k)** of our entire 331-day Phase-60 gap to Top-5 happens on just **94 weekend days** (`gap = −5,271 EUR/d`, `t=−1.98`). On **62 weekend wind days** (18.7% of Phase 60), Top-5 earn **+9,260 EUR/d** (net short **−15.4 MW**) while we earn **+1,668 EUR/d** (net −3.4 MW; **−471k gap, `t=−2.35`**). On Saturdays (`fb = −12,925 EUR/d`, `t=−1.95`), our `lag-1` overlay reacts to positive Fridays (`+10,837 EUR/d`) and pushes us **+5.7 MW LONG** into a sell-off.
     3. **Asymmetric buy-side execution:** Leaders buy with market-like limits (`1200 EUR`) and sell with tight limits just below DA. Because `DA − D̂` shifted strongly positive at 60 MW (+15 to +26 EUR), our symmetric `D̂`-anchored ladder **starves our highest-edge buys** (unfilled buys have **+6.92 EUR/MWh** edge vs filled **+3.90 EUR/MWh**). Making our buys full-fill on 300 logged Phase-60 days adds **+222k–+252k EUR** (`t=+1.33..+1.50`) even after self-impact `K=0.0087..0.02`, whereas full-fill sells add nothing (`+4.5k..+26k`, `t≤0.19`).
3. **180 MW decision (03:00 UTC):** **Do NOT cap blindly at Qmax=60 for all 720 rounds, and do NOT run naked 180 MW across all hours.** Recommend: **(a) Drop `19–23 UTC` alongside `00–05 UTC`** (trading `06–18 UTC` lifted Phase-60 PnL by **+369.5k**, `t=+1.54`, ex5 `+142k`, Sharpe `0.104 → 0.173`, and avoids thin zero-solar night liquidity where crowd impact destroys edge); **(b) Start 180 MW at `Qmax = 90–100 MW` (or raise `K_REAL` from `0.0195` to `0.045` so `q = min(180, |Ŝ|/0.09)` hits 180 MW only on `|Ŝ| ≥ 16 EUR/MWh`, where our edge is real!)** for the first 10–15 settled 180 MW rounds (5–7 wall minutes), then unlock full 180 MW if `K_br · slope < 1.0` and baseline > 0.

---

## 1. State: Where We Truly Are and Root Cause of the 20→60 MW Collapse

### Verified Baseline Numbers
| Metric | Phase 20 (n=211 d) | Phase 60 (n=331 d, krejzac) | Phase 60 Logged (n=300 d) |
|---|---|---|---|
| Our PnL / day | **+4,269 EUR** (`t=4.94`) | **+1,959 EUR** (`t=1.04`) | +2,757 EUR (`t=1.30`, n=279 in C7) |
| Rank in phase | **#1 / 21** | **#13 / 21** | — |
| Top-5 mean / day | +3,524 EUR | +4,743 EUR | — |
| Field median / day | +2,815 EUR | +2,999 EUR | — |
| Oracle capture | **20.2%** | **3.6%** (Top-5: 7.9%) | — |
| Day-level side hit | **62%** | **51%** (`49.3%` on `implied_avg_mw` days) | 52% |
| EUR / filled MWh | **+12.55** | — | **+2.86** |
| Daily PnL std | 12,548 EUR | 34,163 EUR | 35,354 EUR |

### Ranked Root Causes of the 20→60 MW Collapse

1. **Rank #1 (Primary, ~50% of collapse): Crowd-driven edge compression in thin/low-signal hours + 3× crowd scaling (`K_crowd ≈ −0.029`).**
   - **Evidence:** The crowd's aggregate position correlates `0.69–0.81` with our `Ŝ`, scaled **×3.36** from 20→60 MW (`sd` 150 → 480 MW/h), and the regression slope of realised spread on `Ŝ` halved (`0.65 → 0.28` in CR; `0.426 → 0.207` in `sf180_search`). Yet `Ŝ` still predicts the *crowd-purged* fundamentals spread (`corr 0.24–0.30` vs `0.03–0.08` raw, reproduced independently by `sf_r4_br`, `sf_r5_nh`, and `sf_r6_180`).
   - **Decisive hour-block proof (`counterfactuals.py`):** In Phase 20, **every single hour block earned +7 to +18 EUR/MWh**: `00–05 UTC` earned `+146.9k` (`t=+3.03`) and `19–23 UTC` earned `+214.1k` (`t=+4.52`). In Phase 60, **`00–05 UTC` flipped to −243.8k** (losing in Aug–Oct `−98k` and Nov–Feb `−179k`) and **`19–23 UTC` flipped to −125.7k** (losing in **all 3 sub-periods**: `−50.1k`, `−7.4k`, `−68.2k`), while **daytime `06–18 UTC` earned +1,148k** (`10–15 UTC` positive in all 3 sub-periods: `+127k / +245k / +544k`). Why? At night/late evening, solar = 0 and load is flat, so DA curves are thin and crowd imbalance eats >100% of the small fundamental edge.
   - **Reconciling CR (`K≈0`) vs BR (`K≈−0.029`):** Both are mathematically consistent because `crowd_net ≈ 18.7·Ŝ` creates near-exact collinearity; in `spread ~ Ŝ + net`, `b_Ŝ` drops from `0.7` to `0.3` and absorbs the crowd tax. Dismissing crowd tax because CR gave `K≈0` was a collinearity error.

2. **Rank #2 (Major, ~25% of collapse): Regime shift in July 2025 (end of persistent falling market + `lag-1` autocorrelation collapse).**
   - **Evidence:** Our accuracy dropped **before** the 60 MW switch: July 2025 (20 MW) was **−46.4k** (hit rate fell `63% → 48%` by July 15–25, C3/SFX-F). Market day-to-day `lag-1` autocorrelation of `sign(full_buy)` fell from **`+0.21` (Phase 20) to `+0.09` (Phase 60)** (`+0.44..+0.46` on weekends in 2023–24 history → `+0.08..+0.17` live). In Phase 20, 55% of days were sell-right (spring solar ramp) and `lag-1` + structural short bias printed money; in Phase 60, 56% of days were buy-right and day direction became nearly memoryless.
   - **Note:** This explains why the *entire field* lost per-MW edge (oracle capture fell from ~17–20% to ~3–10% for *every* team, C10). It does **not** explain why our rank fell from #1 to #13.

3. **Rank #3 (Significant, ~15% of our *relative* gap): Self-inflicted config churn + `D̂` buy-fill starvation + binary sizing saturation.**
   - **Config churn:** Our worst Phase-60 hole was **Aug–Oct 2025 (−789 EUR/d)**, during which we ran `fuel-trailing` (off 08-29), `wind-level` (off 09-21), and an **uncommitted VM `nolag1` edit** (10-09..10-27, −141k to −194k), followed by the Dec–Jan `nonight`/`night20` flip-flop (−70k). Once the config stabilized in Mar–Jun 2026 (`h13-nonight`), we earned **+4,695 EUR/d**.
   - **Buy-fill starvation:** `DA − D̂` shifted from `−5 EUR` (Phase 20) to `+15..+26 EUR` (Phase 60), breaking our passive limit filter: at 20 MW, filled MW beat unfilled by `+12.97 EUR/MWh` (`t=3.63`); at 60 MW, **unfilled MW beat filled by `+1.82 EUR/MWh`** (`+4.63` vs `+2.86`), driven by **unfilled buys (+6.92 EUR/MWh, +242k gross)**.
   - **Binary sizing:** `q = min(60, |Ŝ|/0.039)` saturates at `|Ŝ| = 2.34 EUR/MWh`, so 92% of traded hours sit at full 60 MW regardless of conviction, even though `|Ŝ| < 3` lost −77k and `|Ŝ| > 15` generated **99% (+698k of +707k)** of joined Phase-60 PnL (C7).

4. **Rank #4 (Minor, <10%): Own price impact.**
   - Measured own DA impact is `0.0077–0.0087 EUR/MWh/MW` (~0.47k/d at 60 MW), dwarfed by the 3–6k/d directional gap. However, at **180 MW** own impact triples (`~1.5–3.5 EUR/MWh`, ~3.9k–11.5k/d) and becomes first-order.

---

## 2. Special Lens: What the Top-5 Leaders Do That We Don't

### 2.1 Per-Leader Anatomy (Phase 60, n=331 days, `/tmp/R4_gemini/leaders_anatomy.py`)

The Top-5 are **not** one homogeneous strategy. They split into **three distinct archetypes**:

| Team | P60 Mean/d | Std/d | Sharpe | Win% | AvgWin / AvgLoss (W/L) | Zero% / `<5k`% | `\|MW\|` (Hit%) | Scale 60/20 | P60 Paired vs Us (355 d) | Archetype |
|---|---|---|---|---|---|---|---|---|---|---|
| **fritezovane opice** | **+6,007** | 36.5k | 0.16 | 55.9% | +30.1k / −25.5k (**1.18**) | 1.5% / 15.1% | 33.7 (55.6%) | **2.08×** | **+1,275k (`t=+1.98`, ex5 +646k)** | **Best asymmetric alpha** (skew +0.44, worst day only −85k, Mar–Jun +9.9k/d) |
| **Els Quantre Fantàstics** | **+5,549** | 40.7k | 0.14 | 58.0% | +30.6k / −29.0k (1.05) | 0.0% / 13.9% | 35.1 (**59.1%**) | 1.40× | **+961k (`t=+1.64`, ex5 +439k)** | **High-hit-rate fundamental + lag1** (highest `corr_us=0.68`, `Beta_Mom=0.38`) |
| **Gaians** | **+4,677** | 36.6k | 0.13 | 56.8% | +28.5k / −26.6k (1.07) | 0.0% / 11.8% | 31.4 (**60.1%**) | 1.41× | **+919k (`t=+1.73`, ex5 +463k)** | **Highest direction accuracy** (only leader strongly profitable on `one_sided_buy` +7.6k/d) |
| **aLLMighty aLLMonds** | +3,975 | **46.3k** | 0.09 | 55.0% | +34.7k / −33.5k (1.03) | 0.0% / 15.1% | **43.7** (55.1%) | 0.96× | +432k (`t=+0.56`, ex5 −202k) | **High-beta full-cap market-order trader** (max DD −571k, skew −0.29) |
| **2Good2BeTrue** | +3,508 | **20.9k** | **0.17** | **58.6%** | +14.9k / −12.7k (**1.17**) | 0.3% / **32.6%** | **18.3** (54.5%) | 1.05× | +284k (`t=+0.49`, ex5 −223k) | **Half-size / selective / no-lag1** (`Beta_Mom=0.03`, max DD −177k, skew +0.96) |
| *bahnaci.cz (US)* | *+1,959* | *34.2k* | *0.06* | *52.6%* | *+25.6k / −25.0k (1.02)* | *1.5% / 16.0%* | *29.2 (49.3%)* | *0.46×* | *baseline* | *Full-cap saturated `Ŝ` + `lag-1`, starved buy limits* |

**Key takeaway #1 (Are they smaller / more selective?):**
- **No, except `2Good2BeTrue`.** C10's headline ("we lose −19.5k on wrong days vs −7.7k for Top-5") is a **conditioning artifact** of conditioning on *our* wrong-side days (`leaders_anatomy.py §2b`). When conditioned on each leader's *own* losing days, `Els` loses −29.0k, `Gaians` −26.6k, `fritezovane` −25.5k, and `aLLMonds` −33.5k (we lose −25.0k on our losing days, and only −10.7k to −16.7k on *theirs*).
- **Only `fritezovane opice` (W/L 1.18, worst day −85k vs our −135k) and `2Good2BeTrue` (W/L 1.17, half size) exhibit genuine loss-truncation asymmetry.** The rest win purely by **higher directional accuracy (55–60% vs our 49.3%)** and **higher fill/exposure on winning days**.

### 2.2 Where Exactly They Win and We Lose (Drivers, Regimes, Weekends, Hours)

1. **Wind-dominated days carry 92% of the gap (−799k of −867k), specifically WIND SURPLUS (`c_wind < 0`):**
   - On `wind` days (n=213): `us = +2,176/d` vs `Els +7,146`, `fritezovane +6,407`, `Gaians +6,069`, `aLLMonds +5,020`, `2Good +4,983`.
   - Split by sign (`deep_dive_why.py §B`): **−616k (`t=−2.19`)** of the wind gap is on **wind-surplus / sell-right days (`c_wind < 0`, n=142)** where Top-5 average **−13.5 MW net short** vs our **−7.5 MW**! Only −183k (`t=−0.84`) is on wind-shortfall days (`c_wind > 0`, n=71).
   - **Fundamental capture regression (`PnL ~ |comp|`, `leaders_anatomy.py §8`):**
     - `|wind|`: Top-3 slopes are **`+17.2 to +18.2` (`t=3.8..4.1`)** vs our **`+9.3` (`t=2.3`)** — **half as much wind capture!**
     - `|solar|`: Top-3 slopes are **`+18.5 to +25.5` (`t=2.4..3.4`)** vs our **`+8.5` (`t=1.2`)** — **one-third as much solar capture!** (Note: `nosolar` turned off our solar-geometry term, and C4's krejzac check confirmed May–Jun 2026 losses concentrated in solar hours.)

2. **The Weekend + Wind Smoking Gun (54% of the entire Phase-60 gap in 28% of days):**
   - **Weekdays (n=237):** `us = +1,954/d` vs `lead5 = +3,751/d` (`gap = −1,798/d`, `t=−1.10`, total −426k).
   - **Weekends (n=94):** `us = +1,974/d` vs `lead5 = +7,245/d` (`gap = −5,271/d`, `t=−1.98`, total **−495k**). **Every single Top-5 team** earns +5.9k to +9.7k/d on weekends (`Gaians +9.7k`, `Els +8.0k`, `aLLMonds +6.4k`, `fritezovane +6.3k`, `2Good +5.9k`).
   - **Weekend Wind days (n=62):** `us = +1,668/d` (`us_mw = −3.4 MW`) vs `lead5 = +9,260/d` (`l5_mw = −15.4 MW`), **gap = −471k (`t=−2.35`)**!
   - **Mechanism (`deep_dive_why.py §A`, `counterfactuals.py §1b`):** In Phase 60, **Fridays** averaged `FB = +10,837 EUR/d` while **Saturdays** averaged `FB = −12,925 EUR/d` (`t=−1.95`) and **Sundays** `−4,409 EUR/d`. Our `lag-1` overlay mechanically carried Friday's positive morning spread into Saturday, making us **+5.7 MW LONG on Saturdays** (and `+3.1 MW` on all weekends) while Top-5 were **−6.8 MW SHORT** (`−11.0 MW` on Sundays). Importantly, **2023–24 zero-team history has NO weekend negative bias** (`Wknd = −0.14 EUR/MWh`, `Sat = +0.06`, `t=+0.02`, `counterfactuals.py §1`), which is why history-gated weekend features failed Tier A — yet live weekends were sell-biased in **both** Phase 20 (`FB = −3,265`, 36.7% positive, `l5_mw = −9.3 MW` vs `us_mw = +0.4 MW`) and Phase 60!

3. **Hour-Block Capture Difference (`leaders_anatomy.py §7`):**
   - **`06–09 UTC` (morning ramp):** `fritezovane +84.0 (t=3.6)`, `Els +52.7 (t=2.0)`, `2Good +30.3 (t=2.2)`, `aLLMonds +43.7`, `Gaians +32.4` vs **us `−0.4 (t=0.0)`**. We capture **zero** of the morning ramp!
   - **`16–19 UTC` (evening peak):** **We are #1 (`+56.7, t=2.6`)** — keep this!
   - **`20–23 UTC` (late evening):** **We bleed worst (`−48.3, t=−2.2`)** vs `fritezovane −20.4`, `Gaians −19.5`, `2Good +5.3`.

4. **Temporal Adaptation (Sub-Period Evolution):**
   - `fritezovane opice` (2.9k → 4.1k → 3.7k → **9.9k/d**) and `Els` (4.0k → 3.6k → 4.2k → **8.5k/d**) accelerated dramatically in Mar–Jun 2026 while `gex` collapsed (7.4k → 2.7k → **−0.8k/d**). This strongly suggests `fritezovane` and `Els` either **retrained/adapted their wind+solar model on 2025–26 live data** or **stopped bleeding in night/late-evening hours**, whereas static rules (`gex`, `Mixstars`) decayed.

### 2.3 Inferred Model/Rule Differences & Counterfactual Tests on Our Logs

| Inferred Leader Difference | Counterfactual Tested on Our Logged Phase 60 (`n=248–300 d`) | Phase 60 Δ (t-stat, ex-top-5) | Phase 20 Δ (t-stat) | Verdict |
|---|---|---|---|---|
| **Avoid thin night + late-evening hours** (`00–05` & `19–23 UTC`) | Trade only `06–18 UTC` (`counterfactuals.py §2`) | **+369.5k (+1,232/d, `t=+1.54`, ex5 `+142k`)**, Sharpe `0.104 → 0.173` | −361.0k (`t=−4.62`) | **Strongest actionable lever** (crowd-regime specific: `19–23` lost in all 3 P60 sub-periods) |
| **Drop `19–23 UTC` alone** (incremental to live `nonight`) | Drop `19–23 UTC` (`counterfactuals.py §2`) | **+125.7k (+419/d, `t=+0.72`, ex5 `−39k`)**, Sharpe `0.104 → 0.133` | −214.1k (`t=−4.52`) | Positive in all 3 P60 sub-periods (`−50k / −7k / −68k`); **strong candidate for 180 MW** |
| **Market-like BUY orders (fix `D̂` buy starvation)** | Full-fill our BUY orders (`leader_edge_check.py §2`, `K=0.0087..0.02`) | **+222k to +252k (+737..+836/d, `t=+1.33..+1.50`, ex5 `+3k..+31k`)** | (20 MW buys already 82% filled, unfilled buys −8.9 EUR/MWh) | **Real asymmetry** — worth testing wider buy offset (`+30..+40 EUR` or asymmetric `D̂` bias) |
| **Market-like SELL orders** | Full-fill our SELL orders (`K=0.02..0.028`) | +4.5k to +26.3k (`t=+0.03..+0.19`, ex5 `−126k..−147k`) | — | **KILL** (confirms why leaders use tight sell limits!) |
| **`2Good2BeTrue`-style proportional `\|Ŝ\|` sizing** | `q ~ min(1, \|Ŝ\|/S)` (`S=10..40`, `K=0.02`) | `S=10`: +29.7k (`t=+0.32`, ex5 −60k); `S≥20`: −4k to −157k; Sharpe `0.125 → 0.173` | −26k to −85k (`t=−1.5..-1.8`) | Raises Sharpe to 0.17 but **hurts total EUR at 60 MW**; becomes **free/positive at 180 MW** where impact is 3× larger |
| **Drop `\|Ŝ\| < 3` deadband** | Skip `\|Ŝ\| < 3` (`n=248 d`) | +61.4k (+248/d, `t=+0.84`, ex5 −10.8k) | −24.7k (`t=−1.73`) | Weak alone; subsumed by higher `K_REAL` at 180 MW |
| **Cut weekends** | Half / drop weekends | −240k / −523k (`t=−1.51 / −1.64`) | −95k / −194k (`t=−1.85`) | **KILL** — we still make +2k/d on weekends; the gap is **direction** (short vs long), not trading weekends |

---

## 3. Is the `Ŝ`-Structural-Forecast + Overlay-Tweaking Programme a Local Optimum?

**Yes — unequivocally.** After ~112 tested hypotheses (~78 KILL, ~23 HOLD, ~11 PASS; C6), **zero** post-v2 forecast overlays have delivered a durable OOS gain at 60 MW. Every single effort stayed trapped inside one rigid architecture:
1. A **2023–24 frozen ridge** trained on a **zero-team** market where `spread = fundamentals_surprise`.
2. **Additive scalar tweaks** (`+lag1`, `+drift`, `+thermal`, `+tilt`) fed into the same saturating `q = min(cap, |Ŝ|/0.039)` binary switch.
3. **Zero game-theoretic / equilibrium adjustment** even though 21 teams now move the spread by `−K·crowd_net` (`K ≈ 0.029`, `t=−40` in BR).

### Fundamentally Different Approaches on the Table (Given Rules & Data)

1. **Equilibrium / Residual-Spread Target (`y_live = spread_realised` vs `y_zero_team`):**
   - Our v2 ridge predicts the *zero-team* spread `E[S_0 | X]`. In a 21-team auction, the actual payoff is `S_live = S_0 − K·Q_crowd(X)`. If `Q_crowd(X)` is linear in public consensus features (wind bias, lag-1), then the optimal live predictor is `E[S_live | X]` — which **automatically downweights crowded features** (like night wind/lag-1) and **upweights uncrowded features** (like midday solar/load, nuclear outages, or live curve slope).
   - *Why earlier online refits (`v2a_pure_fast`) failed:* they refit the full ridge on 30–60 noisy days (`sd ≈ 55 EUR/MWh`, massive variance). The right way is **regularized shrinkage toward zero on crowded components** (like `sf_uncrowded` V1, which got `+452k, t=2.12` on 07-31+!) or **per-hour-block shrinkage** (`00–05` and `19–23` → 0), not unconstrained 60-day refits.
2. **Two-Sided Band / Liquidity-Provision Book (completely untested at 60/180 MW):**
   - The rules explicitly allow **both buy and sell ladders on the same product** (separate per-side caps and 10 orders/side, C8 §B4/C1). A buy limit at `D̂ − δ` and sell limit at `D̂ + δ` can **never both fill** on a single uniform DA price; it acts as a **herding insurance / mean-reversion capture** when the crowd pushes DA far away from fundamentals! At **180 MW**, if 10 teams herd one side and shift DA by 15–35 EUR/MWh (C3/SFX-9), a passive counter-side ladder placed 25–40 EUR outside `D̂` fills **only** on extreme crowd-overshoot hours.
3. **Asymmetric Execution (Market-like Buys, Limit Sells) + Non-Saturated Sizing:**
   - Replace symmetric `D̂ + sgn·(|Ŝ| − 2Kq)` with **regime-aware limit asymmetry** (wider buy offset when `DA − D̂ > 0`, as leaders do with buy@1200 / sell@DA−10) and **convex conviction sizing** (`q ∝ |Ŝ|` up to `|Ŝ| = 15–20`, rather than saturating at `|Ŝ| = 2.34` at 60 MW or `7.0` at 180 MW).
4. **Day-Level / Cross-Hour Portfolio Book:**
   - Currently each of the 24 hours is sized independently, so a mild daily bias (`Ŝ = +4` across 18 hours) produces a **1,080 MW (or 3,240 MW at 180 MW!)** one-sided daily bet (`corr(day PnL, net_MW × mean_spread) = 0.93`, C7). Treating the 24 hours as a **mean-variance / risk-budgeted daily vector** (e.g., capping net daily MW or requiring higher `|Ŝ|` on hours aligned with an already-saturated daily net position) directly attacks our −135k single-day wipeouts.

---

## 4. Blind Spots: What We Are Not Looking At

1. **Unused Data Feeds in Live Decisions (C8 §C2):**
   - **`get_day_ahead_curves` (post-settlement, contains all teams' orders):** Completely unused in live `bot/`. At 180 MW, this is our **only direct sensor** of whether the crowd actually scaled 3× (`sd(net)` jumping from 500 MW → 1.5 GW) or stayed flat!
   - **`realised_fundamentals` (settled solar/wind/demand/thermal actuals):** Unused live. Tracking the trailing 7–14 day bias of `(wind_actual − wind_forecast)` and `(solar_actual − solar_forecast)` by hour block would have caught the Feb 2025 wind-prior shift (`+549 MW → −234 MW`) and May 2026 solar-hour bleed directly, without waiting for noisy price spreads!
   - **`own_results` (live fill rate & per-hour PnL) & `day_ahead_volume_mw`:** Unused live. Our bot didn't even notice when `DA − D̂` jumped to `+26 EUR` and starved our buy fills!
   - **`commodity_quotes` / `commodity_curves` (gas/coal/CO2):** Unused live (`FUEL_LIMITS=False`). While commodity levels don't directly explain spread (`R²=0.004`), fuel prices determine the **thermal merit-order slope (`K_DA`)**, which governs optimal sizing at 180 MW!
   - **15-minute `forecasts` intra-hour ramp shape:** Aggregated away to hourly means; ignores intra-hour ramping spikes that drive 15-min settlement prices (`realised = mean of 4 × 15-min`).

2. **Unused Order Levers (C8 §C1):**
   - **Two-sided books** (buy ladder + sell ladder on the same hour).
   - **Non-uniform tranche weights** (e.g., 70% aggressive / 30% passive on buys, 30% aggressive / 70% passive on sells).
   - **Day-of-week / weekend interaction with `lag-1`:** Never tested *turning off or attenuating `lag-1` on Saturdays* (when Friday→Saturday crosses the weekday/weekend load regime) — we only tested dropping weekends entirely!

3. **Game-Theoretic Blind Spot (Contest Objective vs EV):**
   - We are **1.15M EUR behind #1** and **265k EUR behind #5** with **720 rounds at 180 MW** (~75–80% of remaining score) left.
   - Because `corr(us, Els/Gaians) = 0.68`, **playing a smaller version of the exact same `Ŝ` signal (e.g. Qmax=60 permanently) mathematically guarantees we cannot catch #1 if the market stays positive** — it is a minimax-regret *defensive* move (protects top-8/top-5 if 180 MW blows up), NOT a win-maximizing move. Conversely, if the crowd *does* scale 3× and turns `Ŝ`-following negative at 180 MW, Qmax=60 + night/evening off *could* win the whole hackathon by avoiding a −10M crowd wipeout! That asymmetry is why **fast 10-round live sensing at 03:00 UTC** beats committing blindly to either 60 or 180.

---

## 5. Evaluation Errors: What We Are Evaluating Wrongly

1. **The Zero-Team History Gate Is Structurally Invalid for Live Crowd Effects:**
   - Tier A (`t_hist ≥ 2` on 550-day 2023–24 history) and Tier B (`(t_hist + t_live)/√2 ≥ 2`) both require positive performance in a **zero-team world**.
   - **Result:** Every genuine live-only phenomenon — night-block crowd destruction (`hist t=+9.9` vs `live t=−2.4`), `19–23 UTC` bleed (`P20 t=+4.5` vs `P60 −126k`), `sf_uncrowded` V1 (`hist t=+0.26` vs `live 60 MW +452k, t=+2.12`), weekend short skew (`hist 0` vs `live Sat −13k`), and `DA − D̂` buy-fill starvation — is **guaranteed to fail Tier A/B**. Meanwhile, the lead repeatedly overrode Tier A/B anyway (`nonight`, `wind-level`, `thermal-nuc`), giving us the worst of both worlds: rigid gates that kill real crowd fixes, and ad-hoc overrides on noisy short windows.

2. **Unit of Out-of-Sample Testing Is "Regime" (Month/Season), Not "Day":**
   - Across 542 days, we saw at least **4 distinct multi-week regimes** (Spring 25 sell-trend, Aug–Oct 25 buy-trend + shape inversion, Nov–Feb 26 winter chop, Mar–Jun 26 high-vol recovery).
   - Day-level Newey-West `t` (bandwidth 5 days) assumes 5-day dependence, massively **overstating significance** when an edge works in 1 regime (e.g. `v2a_pure_fast` `+613k` in Aug–Sep → `−754k` OOS; `extras` `−41/d` over 377 d → `+7,486/d` in 74 d, 41% from 2 days; `nonight` `+2.5k/d` Jul–Nov → `−70k` in Dec). Every test should report **per-sub-period signs (Aug–Oct / Nov–Feb / Mar–Jun)** and **ex-top-5 days** as mandatory gates.

3. **Severe Underpowering & Asymmetric Status-Quo Bias:**
   - At 60 MW, daily PnL `sd ≈ 35k EUR`. Detecting a huge `+3,000 EUR/d` (+1M/year!) improvement at `t ≥ 2.5` requires `n ≈ (2.5 × 35 / 3)² ≈ 850` days! Even on all 331 Phase-60 days, our MDE for a whole-book change is ~5k/d.
   - Thus, most of the ~78 "KILL" verdicts are actually **"unpowered / indistinguishable from zero"**, while the status quo (`v2rs +20` passed at `t=1.84`, `thermal-nuc` live `t=−1.05`, `nonight` `hist t=−4.1`) was never held to the same bar.

4. **Engine & Panel Contamination (C9):**
   - Five incompatible evaluators (E1–E5) are mixed in discussions. Proxy E5 (`q·spread − 0.02q²`) overstated `ev3` by **5.6×** (`+90k` vs `+16k` re-clear).
   - Harness E4 (`market_full` / `live_market`) suffered **three silent bugs**: (i) missing `_forecasts`/`_notices` extras (running fallback v2 instead of production!), (ii) `seen <= first_seen_utc` dropping D−1 morning settlements on **162/165 days** (silently disabling `lag-1`!), and (iii) unpinned `code_sha256` across arms.
   - **Static-crowd limitation:** Even our best engine (E3 curve re-clear) freezes other teams' orders, so it **cannot** test 180 MW equilibrium scaling.

5. **Multiple Testing Without Global Accounting:**
   - ~128 research dirs, ~50 `strategy_*.py` files, and `dev` harness using `n_trials=1` (`t=1.65`). Even Tier B (`z ≥ 2.0`) is well below the repo's own Bonferroni threshold (`t = 3.18–3.24` for N=65–80).

6. **Missing Telemetry:**
   - `s_final` (the actual traded `Ŝ` after drift/thermal/overlays) and `cap_mw` are **still not logged** in `bot.jsonl` (C2 §4c), forcing offline scripts to invert `Ŝ` from limit prices!

---

## 6. Recommendations

### (a) Next 1 Hour Before the 180 MW Switch (02:00–03:00 UTC)

#### Decision 1: Position on `Qmax = 60` vs Full `180 MW` — **RECOMMEND: Soft-Capped Proportional Launch (`Qmax = 100 MW` OR `K_REAL = 0.045` on 180 MW) for First 15 Rounds, NOT Blind 60 or Blind 180**
- **Expected Value & Risk Reasoning:**
  - *Why NOT blind full 180 MW (default):* At 180 MW, `q = min(180, |Ŝ|/0.039)` still saturates at `|Ŝ| = 7.0 EUR/MWh` (~70% of hours full 180 MW!). Own impact alone triples to `~3.5 EUR/MWh` (`K=0.0195`), which **exceeds our entire 60 MW realized edge (`+2.86 EUR/MWh`, C7)**! If the crowd scales even `×1.68` (half of its `×3.36` jump at 20→60 MW), `sf180_search` projects full 180 MW loses **−7k to −13k EUR/day** (worst-case −23k to −29k/d → **−5M to −15M wipeout**).
  - *Why NOT permanent Qmax = 60 MW:* We are 1.15M behind #1. If the crowd *doesn't* scale (or adapts away from `Ŝ` like `fritezovane`/`2Good`), capping at 60 MW permanently caps our upside at ~+3–4k/d while leaders make +15–25k/d, reducing `P(Top-3)` to ~0.
  - *Why `K_REAL = 0.045` (or `Qmax = 100 MW` with `K_REAL = 0.035`) for Rounds 1–15 is strictly superior:*
    - Raising `K_REAL` in `q = min(180, |Ŝ|/(2·K_REAL))` from `0.0195` to `0.045` means:
      - At `|Ŝ| = 5 EUR` (noise bucket, ~0–2 EUR/MWh edge): we trade **55 MW** (not 128 MW!) → saves massive impact & crowd-tax losses.
      - At `|Ŝ| = 10 EUR`: we trade **111 MW** (not 180 MW).
      - At `|Ŝ| ≥ 16.2 EUR` (where our 60 MW edge is **+4.9 to +22.2 EUR/MWh**, C7!): we trade the **FULL 180 MW**!
    - **Cost of testing for 15 rounds (5 wall minutes):** Only **2.1% of the 720-round phase**, while eliminating >60% of tail blowup risk if crowd scales ×3, AND preserving 100% of our high-conviction `|Ŝ| > 16` upside!
  - **Expected impact:** `+3k to +12k EUR/d` vs blind 180 MW in crowd×1.7–×2.4 worlds; `−0.5k to +1k EUR/d` in crowd×1 world. **Confidence:** High (mechanically sound; aligns size with the only `|Ŝ|` buckets that actually make money).
  - **Quick validation (5 min):** Run `bot/_v2_backtest.py` / `sf_r6_180/check.py` re-clear on the 253 live 60 MW days scaled to 180 MW comparing `K_REAL=0.0195` vs `0.045` vs `Qmax=60` across `K_self ∈ {0.0087, 0.02, 0.028}`.

#### Decision 2: Drop `19–23 UTC` (Extend `NIGHT_OFF_UTC` to `{0,1,2,3,4,5,19,20,21,22,23}`, Trading `06–18 UTC` Only)
- **Evidence:** On our 300 logged Phase-60 days (`counterfactuals.py §4`), `19–23 UTC` lost **−125.7k EUR** and was **negative in all 3 sub-periods** (`Aug–Oct −50.1k`, `Nov–Feb −7.4k`, `Mar–Jun −68.2k`), with our worst `|spread|` slope (`−48.3, t=−2.2`). Combined `06–18 UTC` trading lifts Phase-60 Sharpe from `0.104 → 0.173` and PnL by `+369.5k` (`ex5 +142k`). At 180 MW, zero-solar late-evening hours face the exact same thin-book crowd tax as `00–05 UTC`.
- **Expected impact:** `+1.2k to +3.5k EUR/d` at 180 MW (and major drawdown protection). **Confidence:** Medium-High (3/3 Phase-60 sub-periods agree; note: fails zero-team history, which is expected for a crowd-liquidity effect).
- **Quick validation (3 min):** Re-clear `19–23 UTC` off on `sf_r6_180` 253-day live curve panel at all 3 `K_self` values; verify `ex-top-5 > 0` and 3/3 sub-periods positive.

#### Decision 3: Pre-Flight Operational Checks (Zero Strategy Risk, Do Immediately)
- **Log `s_final` and `cap_mw` in `bot.jsonl`** (2-line logging patch, zero order impact) so `sf_r6_180/check.py` has exact traded `Ŝ` from Round 1 of 180 MW.
- **Keep `sf-bot` single-writer guard:** Verify VM `10.77.42.1` stays stopped if WireGuard recovers (prevent `TWO_SENDERS` overwrite during 20 s rounds).
- **Stop `sf-shadow` or space its API polling** so `sf-bot` never hits HTTP 429 during 20 s rounds (sim 2026-04-15 ran without feeds due to 429, C4 §4b).
- **Do NOT deploy** Lukas's `extras` (`3886f7b`), `tilt3`, `v2a_pure_fast`, or weekend-short hacks before 03:00 UTC: `extras` is already in live feeds (`run.py` fetches feeds), `tilt3` is a regime bet, and weekend-short has zero history support (`Sat +0.06`).

---

### (b) During the 180 MW Phase (03:00–07:00 UTC, 720 Rounds)

Run `research/sf_r6_180/check.py --from <D0> --to <D1> --cap 180 --fetch` at pre-registered checkpoints:

| Checkpoint (Wall UTC) | What to Measure | Action Trigger (Requires User OK) |
|---|---|---|
| **N = 5 rounds (~03:03 UTC)** | Baseline PnL/d, fill rate, feed latency (<2 s on 20 s rounds), `sd(crowd_net)` | **Emergency only:** if baseline `< −25k EUR/d` AND `≥4/5` days negative → drop to `Qmax = 60 MW` immediately. |
| **N = 15 rounds (~03:07 UTC)** | `crowd_net` scaling (`sd(net)` vs 495 MW at 60 MW), `tax_share = K_br · slope`, `corr(Ŝ, spread)`, buy vs sell fill rate & unfilled buy edge | **Branch A (Crowd did NOT scale: `sd(net) < 800 MW` AND `tax_share < 0.8` AND baseline `> 0`):** Lower `K_REAL` back from `0.045 → 0.025` (unlocking more 180 MW volume).<br>**Branch B (Crowd scaled 2–3×: `sd(net) > 1,000 MW` AND `tax_share > 1.0`):** Tighten to `Qmax = 60 MW` (or `K_REAL = 0.065`) so we only trade extreme `|Ŝ| > 20` hours.<br>**Branch C (Buy fill rate `< 0.65` with unfilled buy edge `> +5 EUR/MWh`):** Widen aggressive buy offset from `+20 → +40 EUR` (keeping sells unchanged). |
| **N = 45 rounds (~03:18 UTC)** | All `sf_r6_180` pre-registered variants (V1–V6) + **test two-sided passive counter-crowd ladder** on the first 45 settled 180 MW curves | Deploy a direction/book change **only if** paired `t ≥ 2.7` across all 3 `K_self`, `ex-top-5 > 0`, and `≥ 65%` of days positive. |
| **Every 60 rounds (20 min)** | Leaderboard gap (until freeze), per-hour-block PnL (`06–09`, `10–15`, `16–18`), `lag-1` Saturday/weekend drift | If `06–09` or `16–18` turns persistently negative (`t < −2.0` over 60 d), halve size in that block. |

---

### (c) Process Changes (Immediate, for the Remaining 5 Hours)

1. **Single-Deployer, Zero Unapproved Hot-Swaps:** Enforce `sf-no-live-without-ok` strictly. Every deploy requires a git commit, explicit user "yes", and **no reverting a live change on <30 rounds** unless an emergency loss trigger fires (ends the 6-swaps/hour churn that cost −70k on `nonight` and −180k on `nolag1`).
2. **Fix the Evaluation Hierarchy (Separate Crowd-Sensitive from Structural Tests):**
   - **Structural / zero-team forecast changes:** Must pass **both** 550-day history re-clear (`t ≥ 2.0`) AND live curve re-clear (`Δ ≥ 0`, `ex-top-5 > 0`, positive in `≥2/3` Phase-60 sub-periods).
   - **Crowd / liquidity / execution changes (hour blocks, `K_REAL`, buy offset, crowd fade):** **Do NOT gate on zero-team history** (where crowd = 0). Gate on **live curve re-clear (`bot/impact.clear_with_order`)** across all 3 `K_self` values, `ex-top-5 > 0`, and **consistency across all 3 Phase-60 sub-periods** (Aug–Oct, Nov–Feb, Mar–Jun).
   - **Ban E5 proxy and E4 `market_full` for deploy decisions** until `market_eval.py:182` (`seen <= first_seen_utc`) and missing-extras fallback are fixed.
3. **Reserve the Game API Key for `sf-bot`:** All research scripts must read from local caches (`data/krejzac/`, `research/live_impact/cache/`, `runs/live/`) and never hit the live game API directly during 20 s rounds.

---

## 7. What We Got Right (Do Not Throw Away)

1. **Core `v2` structural ridge + live feeds (`get_forecasts` 17/9/1 h revisions + `get_outage_notices`):** Still has **0.24–0.30 correlation with the fundamentals spread** after purging crowd flow, and **10–18 UTC** earned **+1,148k EUR** at 60 MW (+22.2 EUR/MWh on `|Ŝ| > 40`, +4.9 EUR/MWh on `|Ŝ| = 25–40`). On `16–19 UTC` we are **#1 in the entire field** (`+56.7, t=2.6`). Keep this core intact.
2. **Limit-order ladder (`v2rs` + `H13`):** Protects us from catastrophic taker herding (−13.7M vs +1.0M in herding sim); `H13` passed Tier B (`z ≈ 2.7`) and saved +25.6k on weak signals in its first 14 live days.
3. **Dropping `00–05 UTC` (`nonight`):** Saved ~244k over 300 logged Phase-60 days (`+813/d, t=+1.67`, `ex5 +100k`), and after stabilization in Mar–Jun 2026 our bot returned to **+4,695 EUR/d** (3rd-best pace among non-top-2 teams).
4. **Operational reliability:** Local `sf-bot` has 0.5–1.1 s decide latency (ample margin for 20 s rounds), `Restart=on-failure` systemd drop-in, `warm_strategy`, and clean fallback guards.
5. **Pre-registered `sf_r6_180` check kit:** Having an automated, curve-re-cleared, 3-K diagnostic ready for `N = 5 / 15 / 45` at 03:00 UTC is a huge edge over guessing in the dark.
