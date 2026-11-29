# Deep Audit — Independent Reasoner Report (`R5_gemini`)

**Lens:** RED TEAM & PROCESS (plus full answers to all 6 brief questions)  
**Written:** 2026-11-29 ~01:55 UTC (with ~1 hour to the 03:00 UTC 180 MW switch, ~5 hours to game end)  
**Sources:** All 10 collector reports (`research/deep_audit/collect_C1..C10_*.md`), `BRIEF_reasoners.md`, plus direct read-only verification scripts on `data/krejzac/` (`/tmp/R5_gemini/audit_verify.py`, `/tmp/R5_gemini/audit_deep.py`).

---

## Executive Verdict (Red Team Summary)

Our team built a genuinely strong **zero-team Day-1 model** (`v2`/`v2rs`), rode it to **#1 at 20 MW (+901k, t = 4.94)**, and then **blew up our own 60 MW campaign through a combination of (1) structural crowding/signal decay and (2) catastrophic process churn**.

Over the 331 settled days of the 60 MW phase (sim `2025-07-31..2026-06-26`), we are **#13 of 21** (+649k, **+1,959 EUR/day, t = 1.04**), trailing the top-5 leaders' mean by **−2,784 EUR/day (paired t = −2.00, −921k total)** and trailing #1 (`Els Quantre Fantàstics`, 2.67M) by **−1.12M** (verified in `/tmp/R5_gemini/audit_verify.py`). Our gap to the field median (−842 EUR/day, t = −0.72) is noise, but **our gap to the top-5 is statistically real**.

The single sharpest Red Team finding: **our multi-agent research factory (~110+ tested candidates, ~78 KILL, ~23 HOLD, ~11 PASS) produced almost zero durable alpha after 21:00 UTC, while our undisciplined deployment process actively destroyed hundreds of thousands of euros.** Four independent people/threads deployed to production, violated freeze windows, made uncommitted VM edits (`nolag1` lost **−141k** in 19 days, −106k vs top-5), pushed unapproved hot-swaps (`nonight`/`night20` cost ~67–70k in December), and flip-flopped four separate knobs (`fuel`, `wind-level`, `solar`, `night-off`). Across the four high-churn/outage windows at 60 MW (`07-31..08-28`, `10-09..10-27`, `10-28..11-08`, `12-15..01-08`, n = 85 days), we lost **−619k** relative to the top-5. Across our clean, un-churned windows (`09-21..10-08`, `11-09..12-14`, `01-09..01-25`, `03-05..05-09`, n = 137 days), we **beat the top-5 by +344k**.

With **720 rounds at 180 MW (~75–80% of remaining score)** starting at 03:00 UTC, we have **one high-leverage decision** (`Qmax` ramp protocol) and **one urgent process overhaul** (hard freeze + single decision owner + pre-registered 180 MW kill/scale rules). Continuing to spin up 10-agent "find a fix ASAP" swarms on 30-day windows will lose us the final 4 hours.

---

## 1. State: Where We Truly Are and Why

### 1.1 Verified Scorecard (through sim `2026-06-26`, `data/krejzac/`)

Verified directly from `data/krejzac/days/*.json` and `overview_all.json` (`/tmp/R5_gemini/audit_verify.py`):

| Metric | 20 MW (n=211 d) | 60 MW (n=331 d) | Notes |
|---|---|---|---|
| Our PnL / day (t-stat) | **+4,269 EUR/d (t = 4.94)** | **+1,959 EUR/d (t = 1.04)** | Rank **#1 → #13** in-phase; **#8 overall** (1.55M–1.63M vs Els 2.67M–2.78M) |
| Paired diff `us − top5` | +745 EUR/d | **−2,784 EUR/d (t = −2.00)** | **−921k** cumulative gap at 60 MW; Els `t = −2.14`, fritezovane `t = −2.11` |
| Paired diff `us − median` | +1,359 EUR/d | −842 EUR/d (t = −0.72) | Not distinguishable from field median at 60 MW |
| Day-direction hit rate | **62%** (`corr = +0.24`) | **51%** (`corr = +0.05`) | Coin flip at 60 MW; right days +22.7k, wrong days **−19.5k** (top-5: +16.5k / −7.7k) |
| Oracle capture | **20.2%** | **3.6%** (top-5: 7.9%) | Top-5 capture fell ~2.1×; ours fell **5.6×** |
| PnL concentration | Top-5 days = 20% | **Top-5 days = 65%** | Ex-top-10 days at 60 MW = **−106k** (C7); best 10% (+2.16M) ≈ −worst 10% (−1.95M) |
| Dominant driver of gap | Broadly ahead | **Wind: −799k of −921k (87%)** | Load −104k, solar −40k, thermal +21k, residual 0k vs top-5 |

**Disagreement with earlier threads (C1–C4) — resolved by full 331-day data:**  
Early threads (Aug–Nov) diagnosed the collapse as *"we are too short on uptrend / buy-right days; leaders are long-tilted."* Full-phase verification (`/tmp/R5_gemini/audit_verify.py`) proves that was a **single-regime artefact**:
- **T1 (`07-31..11-18`, 111 d):** Buy-right gap to top-5 = **−502k**; sell-right gap = **+27k** (we beat them).
- **T2 (`11-19..03-08`, 110 d):** Buy-right gap = **−95k**; sell-right gap = **−97k** (even).
- **T3 (`03-09..06-26`, 110 d):** Buy-right gap = **+233k** (we beat them!); sell-right gap = **−486k**!

The leaders are **not** statically long-tilted. In spring 2026 (T3), just like spring 2025, sell-right days paid massively (+27k/d for top-5 vs +17k/d for us), and we got crushed on `05-10..06-26` (**−57k vs top-5 +356k, gap −413k in 48 days**).

### 1.2 Root Cause Ranking of the 20 → 60 MW Collapse

Ranked by evidentiary strength and dollar attribution:

1. **Signal Decay / Market Regime Break + Crowding on `Ŝ` (Primary — ~50–60% of collapse, High confidence on decay, Medium on crowd mechanism):**
   - Our frozen 2023–24 ridge `Ŝ` lost directional skill **before** the 60 MW switch: monthly hit rate fell from 0.57–0.66 (Jan–Jun) to **0.49 in July (still at 20 MW, −46k)** and 0.47–0.52 thereafter (C4 SFX-2/SFX-F, C7).
   - Simultaneously, at 60 MW, aggregate other-team flow correlates **0.69–0.81** with our `Ŝ` and scaled **×3.36** (`131 → 363 MW/h`, `6.5 → 22.0 MW/€`, C5/C9), while the slope of realised spread on `Ŝ` halved (`0.426 → 0.207`, `0.65 → 0.28` in CR). The fundamentals-residual regression (`sf_r4_br`, `sf_r6_180`) finds `K_br = −0.0292 €/MWh/MW (t = −59.5)`, implying the crowd taxes ~54% of public `Ŝ` edge — and `corr(Ŝ, spread)` jumps from **0.07–0.085** raw to **0.24–0.26** when crowd impact is purged.
   - *Why the CR vs BR contradiction exists:* Because `net ≈ 18.7·Ŝ`, regressing `spread ~ Ŝ + net` (CR) suffers severe collinearity and lets `b_Ŝ` absorb the crowd tax. The two hypotheses ("public signal decayed" vs "crowd ate public signal") are observationally entangled at 60 MW, **and both imply the same operational reality**: our raw `Ŝ` edge per MWh dropped from **12.55 to 2.86 EUR/MWh**.

2. **Binary Over-Sizing on Weak/Noisy Hours (`|Ŝ| < 15`) + Broken Fill Filter (Secondary — ~25–30% of collapse, High confidence):**
   - Our sizing rule `q = min(cap, |Ŝ| / 0.039)` saturates at **full 60 MW for `|Ŝ| ≥ 2.34 €`** (92–96% of traded hours are at full cap, C7). At 20 MW, `Ŝ` was calibrated enough that full-cap trading worked AND our passive limits acted as a favourable fill filter (`filled − unfilled = +12.97 EUR/MWh, t = 3.63`, C7).
   - At 60 MW, the fill filter **broke** (`filled − unfilled = −1.82 EUR/MWh, t = −0.73`), and `Ŝ` became ~6× overconfident (C4 SFX-4). Result: **nearly 100% of our 60 MW PnL comes from `|Ŝ| > 15` (+698k) / limit distance `> 50 €` (+694k of 769k)**, while `|Ŝ| < 3` lost **−77k** and `0–50 €` distance netted only +75k on 36,000 orders (C7 §2, §4). We are betting full 60 MW on coin-flip hours (`00-05` lost −235k; `19-23` lost −145k) and losing **−19.5k** on wrong-direction days vs top-5's **−7.7k** (2.5× worse downside!).

3. **Self-Inflicted Process Churn & Operational Gaps (Tertiary — ~20–30% of our gap to top-5, High confidence):**
   - Verified in `/tmp/R5_gemini/audit_verify.py`:
     - `10-09..10-27` (uncommitted VM edit `nolag1`): **−141k** (`−106k` vs top-5).
     - `10-28..11-08` (VM death / 5 empty rounds): **−10k** (`−104k` vs top-5).
     - `12-15..01-08` (unapproved `nonight`/`night20` flip-flop in Dec): **−9k** (`−176k` vs top-5; ~67–70k directly attributable to the unapproved night cut in the one month night was +61k).
     - `07-31..08-28` (`fuel` + `wind-level` active, both later killed): **−233k** vs top-5 (confounded with Aug regime, partially model).
   - Even stripping out Aug, **pure operational/churn mistakes (`nolag1` + VM gap + Dec `nonight` flip-flop) cost ~250–380k vs top-5** — roughly one-third of our entire 60 MW deficit.

4. **Execution / Technical Bugs (Negligible — <5%):**
   - Fill rate is 79% (89% aggressive / 70% passive), latency has ≥19 s slack, own DA impact is only ~0.38 EUR/MWh at 60 MW. Execution did not cause the drop.

---

## 2. Red Team Prosecution vs. Steelman: Is Our Whole Approach Wrong?

### 2.1 Red Team Prosecution: The Multi-Agent Research Factory Failed

Argue the strongest case that our team's entire process and paradigm are broken:

1. **A 90%-Waste Research Factory That Optimised for Activity, Not Expected Value.**
   - We ran **~110+ documented hypotheses** across **128 `research/` directories** and **~50 `strategy_*.py` files** (C6, C9). Score: **~78 KILL, ~23 HOLD, ~11 PASS** — and **every single durable pass was in the first 2 hours** (`v2`, `lag1`, `D̂`, `drift`, `v2rs` ladder). After 21:00 UTC, 5 hours of 6-to-11-agent swarms produced **one marginal Tier-B tweak (`H13`, +426/d re-clear)** and **one controversial gate-violating hour cut (`nonight`)**.
   - Why? Because we treated a **low-SNR, non-stationary, 34k/day-std** market as if it were a high-SNR ML leaderboard where throwing 10 Sonnet agents at feature engineering yields steady gains. Per SFX-3 (C4), a real 3–4k/day overlay has **MDE ~4–16k/day** over 40–90 days — so our factory was **mathematically incapable of distinguishing real medium-sized fixes from noise**, while being **guaranteed to generate false positives** when running 43–80 variants!

2. **Fixation on a Single Local Optimum (`Ŝ` + Micro-Overlays).**
   - Every one of the ~100 post-v2 experiments conditioned on the same frozen 2023–24 `Ŝ` ridge and asked: *"what tiny additive overlay or threshold can we bolt onto `Ŝ`?"* (SFX-1, C4).
   - We **never** built a genuinely independent second signal family (e.g., cross-hour/intraday spread-curve structure, commodity-merit-order regime model, or a day-level direction classifier trained on realised-vs-DA level shifts), **never** tested a two-sided market-making/band book (explicitly allowed by the schema — caps are gross per side!), and **never** replaced the broken `q = min(cap, |Ŝ|/0.039)` binary sizing rule with a smooth conviction curve despite knowing that `|Ŝ| > 15` generates ~100% of our 60 MW PnL and `|Ŝ| < 3` loses −77k.

3. **Process Churn & Governance Collapse.**
   - **≥6 hot-swaps in a single hour** (5 in 14 min at 20:42–20:56; 5 in 21 min at 00:08–00:29, C5).
   - **Four independent deployers** (main controller, LufyCZ, Dominik, Padi142, plus an unrecorded VM edit by `metju`), repeated violations of our own freeze windows (`22:30–23:30 UTC`), and two live deploys **without user approval** (`nonight`, `night20`).
   - **Deployment against our own gates:**
     - `fuel-trailing`: deployed at `t = 1.41 < 1.68` (NOISE) → turned OFF 78 min later.
     - `wind-level`: deployed on 23-day live-only data (`archive −261/d`) → turned OFF 63 min later.
     - `solar geometry`: deployed without cross-panel check → rolled back 48 min later (`flip hit 36.6%, p = 0.001`).
     - `nonight`: deployed → reverted after costing ~70k → **redeployed** despite failing both Tier A and Tier B (`history t = −4.1` vs `live t = −2.3`).
     - `thermal-nuc`: still live even though `thermal-nuc-attrib` KILLED its live-validated edge (`−90/d, t = −1.05`).
   - **The "Search Fixes" vs. "Stop Tinkering" Trap:** User urgency (*"tady jde o penzie"*, *"chci okamzite opravit a nasadit"*, *"pust 10 agentu"*) collided with memory rule `sf-find-fixes-not-kills`. Agents felt pressure to return actionable deploys rather than honest nulls — resulting in `v2a_pure_fast` being recommended for live deploy on a single 60-day in-sample window (saved only by user pushback at 00:56!), `nonight` being pushed without OK, and `lag1` nearly being turned off a second time (`R3-L1`).

4. **Visible Cognitive Biases in the Record:**
   - **Recency / Single-Regime Bias:** Chasing `tilt3`/`long-only` after Aug–Oct buy-right losses (−502k), only for Mar–Jun to flip to sell-right losses (−486k). Flip-flopping `nonight` 3 times in 40 minutes based on 13–22 day Dec/Jan slices.
   - **Sunk Cost & Anchoring:** Anchoring every test on `v2rs`'s 2023–24 `Ŝ` and `K_REAL = 0.0195` even after `Ŝ` correlation dropped to `0.03–0.08` and `K_self` measured `0.0077`.
   - **Confirmation Bias & Moving Goalposts:** Creating Tier B (`z ≥ 2`) at 00:24 UTC immediately after the user asked if Tier A was too strict; promoting `H13` ("best of 7 tried") under Tier B; overriding both tiers via "lead's decision" for `nonight`; flipping `extras` from KILL (377 d, `t = −0.06`) to KEEP (74 d, `t = 2.69`, 2 days = 41% of gain).
   - **Multiple Testing / Winner's Curse:** Testing ~110+ variants with `n_trials = 1` in dev (`t = 1.65`) while the repo's own Bonferroni calculation for `N = 65` requires **`t = 3.18`**.
   - **Illusion of Control / Action Bias:** Treating rank drops in a 34k/day-std process as code bugs requiring immediate hot-swaps.

### 2.2 Steelman the Opposite: What We Got Right (Do NOT Throw Away!)

A fair Red Team must also acknowledge what is genuinely strong in this codebase and team:

1. **The Core `v2rs` Structural Signal Still Has Real Alpha on High-Conviction Hours.**
   - On `|Ŝ| > 15` (and `dist > 50 €`), we earned **+698k** at 60 MW (`|Ŝ| > 40`: **22.15 EUR/MWh, 67% hit rate**, C7). On `10–15 UTC` (solar/midday), we earned **+2,292 EUR/day** consistently across **all three thirds** of 60 MW (`+2,067 / +2,517 / +2,295 EUR/day`, verified in `/tmp/R5_gemini/audit_deep.py`!).
   - In the `A6` expert benchmark (C2/C4), `Ŝ` earned **2.36M live-2025 vs 0.90M** for the next-best simple expert. Throwing away `v2rs` blindly would be suicidal.
2. **Exact Auction Mechanics & Calibrated Re-Clear Engine.**
   - `bot/impact.py:clear` reproduces **100.00%** of 17,544 historical hours and matches live re-clear to **0.04 EUR/h** over 232 days (C2/C8). This is a huge edge for fast, honest evaluation — *when we actually use it instead of proxies*.
3. **Honest Post-Mortems & Guardrails Saved Us from Even Worse Disasters.**
   - Our ex-top-5 check and OOS cross-checks killed `v2a_pure_fast` (which would have lost **−754k** over Nov–Apr!), killed `sf_crowd_fade` (which lost −1.85k/d OOS), killed `tilt3`/`ev3` (which would have gotten destroyed in T3), and rolled back `solar geometry` within 48 minutes.
4. **Operational Resilience & Data Infrastructure.**
   - Local failover after the VM died at 23:50 UTC kept us live with ≥19 s slack per round; `sf-bot` and `sf-pnl` now have `Restart=on-failure` and `sf-watch` is back up (C4 §4b). Mirroring `data/krejzac/` (all 21 teams, 542 days) gives us full-field visibility.
5. **The `R6-180` Pre-Registered 180 MW Check Kit (`research/sf_r6_180/check.py`).**
   - Pre-registered 6 variants, explicit mechanism flag `M`, multi-K re-clear (`0.0087 / 0.02 / 0.028`), and `N = 5 / 10 / 30 / 60` decision rules. This is the exact right kind of discipline — far better than ad-hoc mid-phase panic.

---

## 3. Blind Spots: What We Are Not Looking At

1. **Unused Schema Lever — Two-Sided Books (Gross Cap Per Side):**
   - `kit/02_game-description.md` and `C8 §C1` confirm `max_buy_mw_per_product` and `max_sell_mw_per_product` are **separate per side** (up to 180 MW buy AND 180 MW sell per hour, 10 orders per side). A buy limit below `D̂ − δ` and a sell limit above `D̂ + δ` **cannot both fill on one clearing price** — it acts as a **DA-band mean-reversion / liquidity-provision book** when `|Ŝ|` is weak (`|Ŝ| < 10`), capturing extreme DA mispricings caused by the crowd herding into market orders! We never tested a two-sided band book for weak-`Ŝ` hours (only `twoside X=0` on zero-team history).
2. **Unused Live Data Feeds (`C8 §C2`):**
   - `realised_fundamentals` (actual wind/solar/load/thermal errors on settled days) is **completely unused live** — yet **87% of our 60 MW gap to top-5 (−799k) is on wind-driven days**! We never tracked rolling live provider bias `(realised_wind − forecast_wind_i)` per provider `1..4` to re-weight or debias wind dynamically (note: `v2` assumes 2023–24's `+549 MW` wind bias, while 2025 shifted to `−234 MW`, C5 §0b).
   - `day-ahead-curves` (actual settled team net flow) is **research-only**, never piped into the live bot to detect when the crowd is scaling up or saturating an hour.
   - `commodity_quotes` / `commodity_curves` (gas, coal, CO2) are **off** (`FUEL_LIMITS=False`) and absent from live `Ŝ`.
3. **The `19–23 UTC` Evening Bleed (Blind Spot in Our Hour Filter):**
   - Verified in `/tmp/R5_gemini/audit_deep.py`: at 60 MW, `19–23 UTC` lost **−452/d in T1**, was flat **+186/d in T2**, and lost **−922/d in T3** (`−145k` total in logs, `45–46%` hit rate in every single hour 19–23, C7). Meanwhile `06–18 UTC` earned **+1,148k** (`10–15 UTC` earned **+2,067 / +2,517 / +2,295 EUR/day** across all three thirds!). Yet we only turned off `00–05 UTC` and left `19–23 UTC` trading at full cap.
4. **What the Leaders (`Els`, `fritezovane opice`, `Gaians`, `2Good2BeTrue`) Actually Do Differently:**
   - Look at `C10 §5d` and `§6`: `fritezovane opice` (60 MW #1, +1.99M, **t = 2.99**, skew **+0.44**, worst day **−85k** vs our **−135k**) and `2Good2BeTrue` (60 MW #5, +1.16M, **t = 3.06**, std **20.9k** vs our **34.2k**, skew **+0.96**, worst-decile loss **−4.6k** vs our **−57.1k**!) have **dramatically better downside control** (`downside beta` to us: `fritezovane 0.33`, `2Good 0.19`).
   - On days when our net side is **wrong**, we lose **−19.5k** vs top-5's **−7.7k** (C10 §3). Why? Either they (a) size down or stay mixed on low-conviction/ambiguous days (`2Good` is `Smíšená pozice` 54% of days, `Opačný směr` only 5% vs our 12%), or (b) have a cleaner wind/fundamental forecast that avoids all-day one-sided wrong bets on wind days (−799k gap!).
5. **Game-Theoretic Blind Spot — Tournament Payoff Is Non-Linear in Rank, Not Just Linear EV:**
   - Official score is cumulative EUR PnL, so **if you only care about winning/top-3**, variance has option value when behind by 1.15M — **UNLESS** your expected value at 180 MW is *negative* (`−10k to −26k/day` in crowded worlds W2/W3), in which case 180 MW is **negative-EV suicide** that drops you from 8th to 21st! Conversely, if the crowd blows up at 180 MW (W3), a capped 60 MW book can **win 1st place** by surviving while leaders bleed −20k/day (verified in §5.1).

---

## 4. Evaluation Errors: What We Are Doing Wrong

1. **Five Inconsistent Evaluation Engines Masquerading as "Live" (`C9 §1`):**
   - `E1` (history fixed-price), `E2` (history re-clear), `E3` (live curve re-clear), `E4` (harness observed-price, **no impact**, broken by `seen <= first_seen` bug on 162/165 days and missing `_forecasts`/`_notices` extras!), and `E5` (linear-K proxy `q·spread − 0.02q²`, ignores limits/fills).
   - *Concrete damage:* `ev3` showed +90k on proxy (`E5`) vs +16k on re-clear (`E3`). `market_full` (`E4`) silently fell back to no-extras v2 on 162/165 days, invalidating an unknown fraction of KILLs (`fallback-kill-audit`, C9 §2).
2. **History (2023–24, Zero-Team) Cannot Gate Crowd-Era Strategies:**
   - Tier A (`t_hist ≥ 2`) and Tier B (`(t_hist + t_live)/√2 ≥ 2`) require positive history agreement. Because history has **zero competing teams**, any strategy that mitigates crowding (e.g., shrinking weak `|Ŝ|`, cutting thin crowded night hours, fading consensus) is **structurally guaranteed to fail history** (e.g., `nonight` is `t = −4.1` on history, `Qmax 60` is `t = −5..−9` on history). Requiring history agreement for live-crowd fixes is a category error.
3. **Wrong Out-of-Sample Unit: Days Are Not Independent Regimes:**
   - Daily Newey-West `t` treats 74 consecutive days (`2026-02-10..04-24`) as ~74 independent observations. In reality, this market moves in **multi-week regimes** (Aug buy-trend, Oct chop, Dec winter, Mar–Jun sell-trend). A 74-day window is **1 to 2 regimes**, which is why `extras` flipped from `t = −0.06` (377 d) to `t = +2.69` (74 d, 2 days = 41% of gain), and `v2a_pure_fast` flipped from `+613k` (Aug–Sep) to `−754k` (Nov–Apr).
   - **Correct OOS unit:** **Regime blocks** (e.g., all 3 thirds of 60 MW: T1 Aug–Nov, T2 Nov–Mar, T3 Mar–Jun). A real edge must not blow up in 2 of 3 thirds.
4. **No Global Multiple-Testing Control:**
   - Dev harness uses `n_trials = 1` (`t = 1.65`). Across ~110+ tested candidates, `E[max Z] ≈ 2.5–2.7` and Bonferroni requires `t ≥ 3.2`. Celebrating `t = 1.8–2.4` on a single 60-day slice is textbook winner's curse.
5. **Static-Crowd Re-Clear Blindness at 180 MW:**
   - Even our best engine (`E3`, live re-clear) freezes other teams' curves and has **zero captured 180 MW days**. Therefore, **no offline backtest can settle the 180 MW crowd multiplier** (`×1` vs `×1.68` vs `×2.36`). Only the first 10–30 live 180 MW rounds can measure it.

---

## 5. Recommendations

### 5.1 (a) Next 1 Hour Before the 180 MW Switch (02:00–03:00 UTC)

#### Decision #1: Qmax 60 vs. 180 — **USE A STAGED REAL-OPTIONS RAMP: Start at `Qmax = 60` (or `90`) at 03:00 UTC, Pre-Registered Lift to `180` at N = 15 (~03:07 UTC)**

The debate "commit to Qmax 60 vs full 180 for the whole 180 MW phase" is a **false dichotomy**.

Look at our Monte Carlo tournament simulation (`/tmp/R5_gemini/audit_deep.py`, 20,000 runs, 720 rounds at 180 MW, top-8 field, `ρ = 0.55`, using `sf180_search` calibrated crowd worlds):

| World (180 MW Crowd Scaling) | Option | E[Final PnL] | p10 PnL | P(1st) | P(Top-3) | P(Top-5) | E[Rank/8] |
|---|---|---:|---:|---:|---:|---:|---:|
| **W1: Benign (`×1`)** (rivals 2×) | **Qmax 180** (+5.3k/d) | **+5.37M** | +1.85M | 0.1% | **3.9%** | **22.8%** | **6.51** |
| | Qmax 90 (+4.9k/d) | +5.07M | +3.29M | 0.0% | 1.1% | 13.5% | 6.84 |
| | Qmax 60 (+4.0k/d) | +4.43M | +3.24M | 0.0% | 0.5% | 8.6% | 7.14 |
| **W2: Moderate (`×1.68`)** (rivals 0.5×) | Qmax 180 (−10.5k/d) | **−6.03M** | −9.56M | 0.0% | 0.0% | 0.0% | 8.00 |
| | Qmax 90 (−3.5k/d) | −0.96M | −2.72M | 0.0% | 0.1% | 1.7% | 7.71 |
| | **Qmax 60** (−1.5k/d) | **+0.48M** | −0.70M | 0.0% | **1.4%** | **9.4%** | **7.19** |
| **W3: Severe (`×2.36`)** (rivals −10k/d) | Qmax 180 (−26.2k/d) | **−17.27M** | −20.79M | 0.0% | 0.0% | 0.0% | 8.00 |
| | Qmax 90 (−11.0k/d) | −6.38M | −8.13M | 1.5% | 11.8% | 36.0% | 5.92 |
| | **Qmax 60** (−6.0k/d) | **−2.77M** | −3.96M | **41.6%** | **80.0%** | **95.2%** | **2.30** |

**The Real-Options Math:**
- Because 180 MW rounds run every **20 seconds**, **N = 15 settled rounds take only 7 minutes** (`03:00–03:07 UTC` = **2.1% of the 720-round phase**).
- **Cost of starting at `Qmax = 60` for 15 rounds if W1 is true:** `15 × (5.3k − 4.0k) ≈ 20k EUR` (completely negligible — half of one normal day's std!).
- **Benefit of starting at `Qmax = 60` for 15 rounds if W2/W3 is true:** avoids **−135k to −300k** of immediate bleed in the first 7 minutes AND avoids a panic-induced hot-swap during a live drawdown.
- **Concrete action (needs user's explicit YES before 02:50 UTC):** Apply `QMAX_MW = 60` (env var `SF_QMAX_MW=60`, default 0 = uncapped, one clean line in `bot/strategy.py` capping `brief["order_constraints"]` before `decide`, zero changes to `v2rs` internals). Verify dry-run parity at 60 MW (exact no-op).
- **Expected impact:** Protects +135k..+300k in W2/W3 (and +6M..+14M over the phase if we stay capped in W2/W3) for a ~20k option premium in W1. **Confidence: High** (pure decision-theoretic dominance).
- **Fast validation (<5 min):** Verify `SF_QMAX_MW=60` is a bit-for-bit no-op on current 60 MW briefs and caps cleanly to 60 MW on a synthetic 180 MW brief.

#### Decision #2: Do NOT Deploy Any Other Strategy Change Before 03:00 UTC (Hard Code Freeze at 02:45 UTC)
- **Keep `v2rs-kguard-nosolar-thermal-nuc-h13-nonight` untouched** (with `SF_QMAX_MW=60` as the only switch).
- **Do NOT touch `lag1`, `thermal-nuc`, `H13`, `nonight`, or `v2a_pure_fast`** before 03:00 UTC. Every extra knob changed right before a phase switch destroys our ability to attribute 180 MW behavior.
- **Ops check before 02:45 UTC (5 min):**
  1. Confirm `bot/strategy.py` logs `cap_mw` and effective `QMAX_MW` + `s_final` (traded `Ŝ`) to `bot.jsonl` (fixes `R6-180` Risks 1 & 2, read-only logging — *only* if clean and tested; skip if any risk to live bot).
  2. Confirm **zero** other processes (research scripts, `sf-shadow`) are hitting the game API key (eliminates the 429s that caused sim `2026-04-15` to run without feeds!).
  3. Confirm VM kill-watcher is armed so if `sf-hackathon` returns, it cannot create a second order writer.
  4. **Confidence: High.**

---

### 5.2 (b) The 180 MW Phase (03:00–07:00 UTC, ~720 Rounds)

#### Monitoring & Pre-Registered Ramp/Kill Triggers (Extending `research/sf_r6_180/check.py`)

Run `research/sf_r6_180/check.py` (using **only** the failover/dashboard mirror or a dedicated read budget — **never** competing with `sf-bot` for API rate limits) at **exactly three pre-registered checkpoints**:

1. **Checkpoint 1 — N = 15 settled 180 MW rounds (~03:07 UTC, 2% of phase):**
   - Measure **crowd scaling**: `crowd_sd` (60 MW baseline ≈ 495 MW/h), `others_aligned` (60 MW baseline ≈ 363 MW/h), `K_br · slope` (tax share; 60 MW baseline ≈ 0.54), and `corr(Ŝ, spread)`.
   - **Rule:**
     - If `others_aligned ≤ 1.3 × 363` (~470 MW/h) **AND** `tax_share < 0.85` **AND** `corr(Ŝ, spread) > 0` → **Lift `SF_QMAX_MW` from `60 → 120`** (stage 1 lift; observe 15 more rounds).
     - If `others_aligned ≥ 2.0 × 363` (~725 MW/h) **OR** (`tax_share > 1.0` AND `corr(Ŝ, spread) < 0`) → **HOLD `SF_QMAX_MW = 60`** (W2/W3 confirmed; do NOT scale to 180!).
     - Otherwise (ambiguous middle) → **HOLD `SF_QMAX_MW = 60`** until Checkpoint 2.

2. **Checkpoint 2 — N = 30 settled 180 MW rounds (~03:13 UTC, 4% of phase):**
   - Re-run `R6-180/check.py` across all three `K ∈ {0.0087, 0.02, 0.028}`:
     - **If W1 confirmed** (`tax_share < 0.85`, baseline re-cleared at 180 MW > +3k/d across all K) → **Lift `SF_QMAX_MW` to `180`** (full cap) and **LOCK for the rest of the game** unless Checkpoint 3 trips emergency stop.
     - **If W2/W3 confirmed** (`tax_share > 1.0` AND `corr(Ŝ, spread) < 0` AND 180 MW baseline < 0) → **Keep `Qmax = 60` (or cut to `45`)** and check whether pre-registered `R6-180` variants `V3` (cut `|Ŝ| < 13`) or `V5/V6` (`Ŝ − c·net_hat`) pass `t ≥ 2.7` at all three K with `ex-top-5 > 0`.

3. **Checkpoint 3 — N = 60 (~03:25 UTC) and Hourly Thereafter (Emergency Only):**
   - **Drawdown circuit-breaker (pre-registered, no ad-hoc tinkering):** If trailing 30-round live PnL at 180 MW is `< −500k` **AND** our rank fell ≥3 places **AND** `corr(Ŝ, spread) < 0` over those 30 rounds → drop `SF_QMAX_MW` from `180 → 60` (damage control, not a direction flip).
   - **Never flip direction (`V1/V2`)** without `M = True` AND `t ≥ 3.0` across all 3 K on ≥30 rounds.

#### Candidate Pivot to Validate Offline During 02:00–03:30 UTC (Only Deploy if It Passes Hard Gate at N ≥ 30)

If we want **one** genuinely high-EV structural improvement to test quietly offline (without touching production before 03:00 UTC), test **Conviction-Proportional Sizing + Evening Filter (`06–18 UTC` core)** — the single strongest pattern visible in `C7` and `data/krejzac/`:
- **Hypothesis:** Our current `q = min(cap, |Ŝ|/0.039)` saturates at `|Ŝ| = 2.34 €` (60 MW) and `7.0 €` (180 MW). Yet at 60 MW:
  - `|Ŝ| > 15` earned **+698k** (nearly 100% of joined PnL); `|Ŝ| < 3` lost **−77k**; `|Ŝ| 3–15` earned only **+85k** on 19,000 orders with massive variance (C7 §2).
  - `19–23 UTC` lost **−145k** (`−452/d` T1, `+186/d` T2, `−922/d` T3), while `06–18 UTC` earned **+1,148k** (`/tmp/R5_gemini/audit_deep.py`).
- **Concrete 2-variant test (NOT 43 variants!):**
  - `P1 (Smooth Conviction Sizing)`: `q = cap · clip((|Ŝ| − 3) / 22, 0, 1)` (0 MW for `|Ŝ| ≤ 3`, linear ramp to full cap at `|Ŝ| ≥ 25`).
  - `P2 (Core Hours 06–18 + P1)`: drop `19–23 UTC` in addition to `00–05 UTC`.
- **Fast validation plan (20 min on existing data, zero new API calls):**
  - Run **only** on `E3` (live curve re-clear with `bot/impact.clear_with_order` at `K ∈ {0.0087, 0.02, 0.028}`) across **all three 60 MW thirds separately** (`T1`, `T2`, `T3`) on the 253+ captured live curve days, plus `ex-top-5`.
  - **Pass bar (Tier L-strict):** Paired `t ≥ 2.5` overall at all 3 K, **positive in at least 2 of 3 thirds** (and not `< −1.0` in the 3rd), `ex-top-5 > 0`, and **reduces worst-decile day loss by ≥30%**.
  - **Expected impact if it passes:** +1.5k to +4k/day at 60 MW (+4k to +12k/day at 180 MW) + cuts our −19.5k wrong-day bleed toward top-5's −7.7k. **Confidence: Medium** (empirically motivated by C7/C10, not yet re-cleared across all 3 thirds). If it fails the bar, **KILL it cleanly and stop searching**.

---

### 5.3 (c) Lean Operating Protocol for the Final ~4–5 Hours (02:00–07:00 UTC)

Replace the chaotic multi-thread swarm with a **3-role, low-churn war-room protocol**:

1. **Single Deploy Owner (1 thread + 1 human approver):**
   - **Only ONE thread** may edit `bot/strategy.py` or restart `sf-bot`. All other threads are **strictly read-only**.
   - **Zero uncommitted edits** to `bot/`. Every change is a 1-file git commit with a 1-line env-var kill switch.
   - **Explicit user YES required** for every live change (including `SF_QMAX_MW` ramp steps).
2. **Hard Freeze Rules:**
   - **Freeze 1 (`02:45–03:07 UTC`):** Zero code changes during the 180 MW phase transition. Only `SF_QMAX_MW=60` armed before `02:45 UTC`.
   - **Freeze 2 (`03:30–07:00 UTC`):** **No strategy logic changes after 03:30 UTC.** Only the pre-registered `SF_QMAX_MW` step (`60 ↔ 120 ↔ 180`) or emergency drawdown circuit-breaker may be touched.
   - **No "fix-search" swarms:** Ban launching >2 research subagents at once. Maximum **2 pre-registered candidates** (`P1`, `P2`) for the entire remaining hackathon.
3. **Evidence Hierarchy (Resolving the History vs. Live Conflict):**
   - **For sizing, crowd, and hour-block decisions:** Live `E3` curve re-clear (`clear_with_order` at all 3 K) + **3-regime consistency** (T1/T2/T3) + `ex-top-5 > 0` is authoritative. Zero-team 2023–24 history is **informational only** (not a veto) for crowd-dependent levers.
   - **For forecast-model (`Ŝ`) changes:** Must pass **both** live `E3` (`t ≥ 2.5`, 2/3 thirds positive, `ex-top-5 > 0`) **and** not blow up on history (`t_hist > −1.0`).
   - **Ban `E4` (harness observed-price) and `E5` (linear-K proxy)** as deployment evidence.
4. **Clean Monitoring:**
   - One read-only monitor (`sf-watch` + `R6-180/check.py` at N = 15, 30, 60) reading local logs + `data/krejzac/` mirror — **never** sharing the live bot's game API key for bulk fetches.
   - Silence single-day PnL alerts (`pnl_drop`) during 180 MW (where 1-day std is ~100k EUR!); alert only on: (a) missed round / 0 orders / 429 error, (b) `TWO_SENDERS`, (c) pre-registered Checkpoint 1/2/3 triggers.

---

## 6. What We Got Right (Keep List)

1. **`v2rs` core + `lag1` + `H13` + `drift`:** Proven high-conviction alpha (`|Ŝ| > 15` = +698k; `10–15 UTC` = +2.3k/day in all three thirds of 60 MW). Do not rip out the core engine.
2. **Exact auction clearing (`bot/impact.py`) & `E3` re-clear harness:** 0.04 EUR/h accuracy; the only trustworthy evaluator.
3. **Ex-top-5 + multi-K + honest retractions:** Saved us from deploying `v2a_pure_fast` (−754k OOS) and `sf_crowd_fade` (−1.85k/d OOS).
4. **Pre-registered `R6-180` kit (`research/sf_r6_180/check.py`):** Exact right framework for measuring the unknown 180 MW crowd multiplier live instead of guessing.
5. **Local `sf-bot` + `Restart=on-failure` + `data/krejzac/` mirror:** Reliable execution (~24 s slack) and full 21-team visibility.

---

*Verification scripts saved to `/tmp/R5_gemini/audit_verify.py` and `/tmp/R5_gemini/audit_deep.py` (read-only; no repo files modified except this report).*
