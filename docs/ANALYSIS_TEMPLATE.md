# ANALYSIS_TEMPLATE.md — How to Run Great Analysis & What to Build Into the Interface

> **Purpose:** Drop-in blueprint for both **humans and coding agents** in any quant hackathon:
> 1. **Part A:** Exactly *how* to analyze any new dataset & strategy run (zero guesswork, dual-output for both LLMs and humans).
> 2. **Part B:** Exactly *what* to put in the Analysis Frontend / Dashboard, **what to look at on every panel**, and **what action each visual signal triggers**.
> 3. **Part C:** Practical engineering blueprint so an agent can build either a **15-minute static HTML report** OR a **full React/ECharts/Flask interactive app**.

---

## Part A — The Analysis Template (What Every Analysis Script Must Produce)

Whenever you get new data (train + dev only, through `problem.load_split("dev")`; never select or holdout) OR run a strategy (`sf-harness eval`), do NOT dump raw summary statistics (`mean/std/min/max`) and call it EDA. Build a reproducible CLI script that computes **6 targeted modules** (skipping only modules inapplicable to the data schema) and emits **dual outputs**:
- `AGENT_REPORT.md` — bounded Markdown tables + anomaly flags (<400 lines, ready for LLM context)
- `tables/*.json` + `summary.json` — compact pre-binned arrays feeding the visual interface directly.

### Module 1: Data Integrity & Contract Audit (ALWAYS run first)
- Exact time span, row count, sampling cadence (irregular µs ticks vs. regular bars), max timestamp gap, duplicate/tied timestamp ordering.
- Missingness & degenerate states: empty/one-sided books (`% of time`), crossed/locked books, zero-volume bars, price jumps/splits, NaN/Inf check.
- Exact economic rules verified against simulator/API source: tick size, lot size, maker/taker fee, rebate, latency, soft penalty vs. hard cap, terminal valuation, scoring formula.

### Module 2: Horizon, Volatility & Predictability Diagnostics (ALWAYS run)
- **Volatility Signature $\sigma(\Delta t)$** across 8–10 scales (e.g., `50ms, 100ms, 500ms, 1s, 5s, 10s, 30s, 60s` for ticks, or `1, 2, 5, 10, 30, 60, 240` bars).
- **Variance Ratio $\text{VR}(q)$** across horizons → classifies **random walk (`≈1`) vs. momentum (`>1`) vs. mean-reversion/bounce (`<1`)** and identifies the exact holding horizon!
- **Multi-Scale Return ACF** (fine scale, medium scale, bar/tick-by-tick) with $\pm 1.96/\sqrt{n}$ significance band + latency marker.
- **Return distribution:** Skewness, excess kurtosis, % unchanged intervals, top 20 largest $| \Delta P |$ moves with exact timestamps.
- **Seasonality / Clock effects:** Volatility, volume, spread, and mean return grouped by time-of-day / session phase / periodic countdown (open, close, funding, auction).

### Module 3: Regimes, Jumps & Precursor Forensics (ALWAYS run)
- **"Manhattan" Rolling-$\sigma$ + Context Series:** Rolling $\sigma$ (short + long window) alongside spread, touch depth, volume, and event/insert arrival rate. Separate **discrete jumps** (flat box on rolling $\sigma$, normal base spread) from **sustained high-vol regimes** (rounded hump + wide spread + thin book + elevated flow).
- **Event-Aligned Precursor Study:** Align the top 20–50 largest price moves at $\tau = 0$; compute median/mean trajectories over $[-W, +W]$ for liquidity/depth, insert rate, cancel rate, spread, volume, and signed flow. (Immediately reveals droughts, news pauses, auction buildups, or sweep cascades!)

### Module 4: Microstructure, Execution Physics & Anomaly Hunt (Run if L2/L3/Trades exist)
- **Post-Trade Impact & Markout Decay Kernel $G(\tau)$:** Log-horizon curve from `latency` to `60s+` showing both `price impact vs pre-trade mid` (flat = permanent; falling = transient decay!) and `taker PnL vs fill = -maker PnL`.
- **Latency-Survival Check:** Predictability of top public features (`imbalance`, `OFI`, `microprice`, `flow`) measured at `t` vs. `t + venue_latency`.
- **Pre-Strategy Execution Physics:**
  - Empirical FIFO fill probability by `lots ahead`
  - Conditional maker markouts by `(spread, touch share, vol regime, aggressor size)`
  - Hypothetical cancel-race fill probability across latencies (`1, 5, 10, 25 ms`) + slow-maker cancel delay after price moves.
- **Real-vs-Synthetic / Bot Anomaly Scanner (Mandatory Branch Gate):**
  - Exact inter-event gap ($\Delta t$) histogram spikes (`maker→maker`, `taker→maker`, `cancel→maker`, `same-size taker→taker`)
  - Order-size histogram vs. smooth baseline (flags TWAP/algo clip sizes where `obs/exp > 5×`)
  - Resting depth profile by distance `0..20` ticks from touch (flags shelving/ladders/walls)
  - **Iceberg refill excess:** Probability of new limit order at the exact same price within `1–20 ms` of a full fill vs. unconditional rate
  - Nonlinear impact scaling fit ($\Delta P \propto \text{sign}\cdot Q^\alpha$: check $\alpha \approx 0.33, 0.5, 1.0$) & size-weighted mid gap.
  - **Explicit verdict printed at top of report:** `STRUCTURAL_BOTS_FOUND` vs. `NO_DETERMINISTIC_BOTS_FOUND (pivot to real-market/statistical edge)`.

### Module 5: Cross-Asset, Factor & Derivatives Diagnostics (Run if Multi-Asset / Options / Futures exist)
- **Pairwise Correlation & Lead-Lag Matrix:** `corr(r_i(t), r_j(t + k))` across multiple lags `k` → finds leaders and laggards immediately!
- **PCA Eigenvalue Spectrum:** % variance explained by PC1 (market) vs. PC2–PC5 vs. idiosyncratic residuals.
- **Structural Parity Residuals:** ETF − NAV, Put − Call − (F − K), Futures − Spot carry basis, triangular FX residuals (net of fees!).
- **Cointegration & Half-Life Table:** Top mean-reverting pairs/baskets with ADF p-value, OU half-life, and rolling correlation stability.

### Module 6: Strategy Run Forensics, Dataset Diff & Aspect Oracles
- **Exact PnL Decomposition:** `Net PnL = Entry/Spread Capture + Holding/Inventory Carry − Fees − Penalties + Terminal Markout`, checked to exact numeric equality!
- **Regime & Action Attribution:** Split PnL, volume, and markouts by regime (`calm / vol / jump / per-asset / per-day`), role (`maker / taker`), and code send-site / signal trigger.
- **Worst-Loss List:** Top 10 worst windows/trades/events with timestamps and mechanical tags (adverse fill, cancel race, wrong regime, fee churn, penalty breach).
- **Ranked Diff (`Dataset B vs. Dataset A` or `Candidate vs. Baseline`):** Sorted by effect size / z-score.
- **Aspect-by-Aspect Oracle Headroom Table:** Single-input oracle `+Δ` per aspect (level, horizon move, velocity, regime, tail event, cap/cost/latency).

---

## Part B — Interface Blueprint: What Panels to Build & What to Look At

Whether you build a quick tabbed Plotly HTML explorer (15 min) or upgrade a React + ECharts dashboard, include these **9 views** (hide inapplicable ones dynamically based on data schema!).

### Interface Design Rules (Non-Negotiable)
- **Synced X-Axis Zoom** across all stacked time-series panels (zooming price zooms PnL, inventory, spread, vol, and activity together).
- **Click-to-Microscope:** Clicking ANY anomaly badge, jump marker, shock row, or worst-losing block immediately opens that exact narrow window at full raw resolution.
- **Scope / Causality Badges:** Clearly mark `RETROSPECTIVE DIAGNOSTIC` on regime labels/oracles and show the `TRAIN+DEV` scope in the header.
- **One-Click Agent Export:** Button/CLI command producing the exact `AGENT_REPORT.md` matching what you see on screen.

### Panel-by-Panel Cheat Sheet (What to Add + What to Look At)

| View / Tab | Panels to Include | What to Look At (Visual Signal) | What It Means → Action to Take |
| --- | --- | --- | --- |
| **1. Overview & Alerts** | Tape/dataset KPI strip; **Auto-Anomaly Alert Badges**; Branch Gate verdict (`Real` vs. `Bot/Struct`); copyable fitted-params snippet | Red/amber badges (empty books, exact clock spikes, size spikes, high fees, extreme kurtosis, high cancel-race rate) | Triage in 2 minutes: know exact units, costs, missing-data guards, and whether bot forensics or statistical/cross-asset modeling wins |
| **2. Market Timeline ("Manhattan" View)** | 4–5 synced stacked axes: **(1) Price / Mid + Jump markers**, **(2) Rolling $\sigma$ (short & long)**, **(3) Spread & Touch Depth**, **(4) Activity / Insert / Volume Rate**, **(5) Auto-shaded Regimes** | **Flat-topped boxes** on rolling $\sigma$ = single discrete jumps; **rounded humps + wide spread + thin book** = true vol regime; **dips in maker rate right before jumps** = precursor warning | Never conflate jumps with vol regimes! Build separate jump-guard/precursor logic vs. sustained vol-regime mode |
| **3. Horizon & Dynamics** | **Volatility Signature $\sigma(\Delta t)$**; **Variance Ratio $\text{VR}(q)$**; **Multi-scale ACF** (with 95% band + latency line); **Impact Decay $G(\tau)$** (log time, price impact vs. taker/maker PnL); **0ms vs. +Latency Signal Decay** | $\text{VR} > 1$ rising = momentum; $\text{VR} < 1$ falling = reversion; $G(\tau)$ peaking then dropping = transient impact; orange taker-PnL line $>0$ = passive touch quoting loses! | Sets your **exact holding horizon**, tells you trend vs. fade, tells you whether to model transient impact $Y$, kills signals that vanish inside latency |
| **4. Anomaly & Bot Hunter** *(LOB/Ticks)* **OR Cross-Asset Matrix** *(Multi-Asset)* | *LOB:* Exact-$\Delta t$ gap histogram + spike table; Order-size hist vs. smooth lognormal; Resting depth `0..20` bar + Heatmap; Iceberg refill excess.<br>*Multi-Asset:* Lead-Lag Heatmap; Rolling Corr; PCA spectrum; Parity residual timeline. | Spikes $>5\times$ background in $\Delta t$ or size; depth cliff/shelf at ticks `2–7`; iceberg excess $>3\times$; strong off-diagonal lead-lag `corr(A_t, B_{t+k}) > 0.25`; persistent parity gaps | Filter/exploit detected bots (ladders, TWAP, icebergs, joiners) — OR immediately pivot to leader-follower quoting, basket/parity arb, and cross-sectional neutralization |
| **5. Execution Physics** *(Pre-Strategy)* | **FIFO Queue Fill Prob** by lots ahead; **Conditional Maker Markouts** (by spread, touch share, vol, aggressor size); **Cancel-Race Curve** (`1..50ms`) + **Slow-Maker Cancel Delay**; **Fee/Turnover Breakeven Bar** | Maker markouts negative in high-vol or low-touch-share buckets; queue markout collapsing when `lots ahead > X`; rival makers cancelling in `20–40ms` vs. our `5ms` | Proves BEFORE coding: where passive quoting earns vs. bleeds, when to snipe stale quotes, and how high your edge hurdle must be after fees/latency |
| **6. Strategy Diagnostics** *(Per-Run & Multi-Run)* | Synced timeline: **PnL Decomposition** (`Net` vs. `Entry/Spread` vs. `Carry` vs. `Fees/Penalty`), **Inventory** with soft/hard limit lines, **Price + User Quotes + Fills**, **Drawdown**.<br>Below: **35-KPI Tile Grid**, **Markout-by-Horizon Curve** (`all/maker/taker/buy/sell` + send-site table), **Time-Weighted Inv Histogram**, **Fill-Edge Hist**, **Order Outcomes / Cancel-Race Losses / Lifetime Log-Hist** | Spread edge rising while Carry falls = adverse selection; Inventory piled at `±cap` = pinned/capacity-bound; high `cancels_failed` = losing latency races; high turnover + negative net = fee churn | Diagnoses the EXACT leak in 30 seconds: fix fair-value/pulling (adverse selection), add deadbands (fee churn), or optimize capacity/flatten exits (pinning) |
| **7. Regime Scorecard & Raw Event Microscope** | **Regime-Split PnL Table** (`Calm / Vol / Jump / Per-Asset / Per-Day`); **Clickable Event / Worst-Loss Table**.<br>Clicking any row opens **Bounded Raw Microscope** (`[t0, t1]`, max ~15s or 500 bars): raw ticks/orders, fills, user sends/cancels with **`+latency` activation arrows** (red `X` on lost cancel races!), fair value `F`, live inventory + synced raw event table | Exact sequence of a loss: Did we predict wrong? Get filled during the `+5ms` cancel flight? Hold stale quotes through a jump? Pay huge unwind slippage? | Turns mysterious `-15k` losses into concrete, fixable bugs in 2 minutes instead of guessing blind parameter grids |
| **8. Oracle Headroom & Pareto Frontier** | **Aspect-by-Aspect Oracle Waterfall** (stacked `+Δ` per aspect: level, horizon, velocity, regime, tail, cap, cost); **Interactive Pareto Scatter** (`Score` vs. `Max DD / Penalty / Worst Fold / Turnover`); **Leave-One-Out Ablation Matrix** | Tallest bar on oracle waterfall = #1 priority; zero/negative bars = **BAN work there**; Pareto knee = robust submission choice; LOO bar `< 0` = deadweight module to delete | Eliminates wasted hours on low-ceiling tweaks and stops you from shipping an overfit high-drawdown bomb |
| **9. Dataset / Run Diff** | **Ranked Anomaly Diff Table** (`Tape B` vs. `Tape A`, or `Candidate` vs. `Baseline` with regime-split paired `t`, window win-rate, and param diff table) + overlaid key curves (`Depth`, `G(τ)`, `VR`, `Size`, `Markouts`) | Top-ranked shifts when a new round/day/asset drops; verify candidate beats baseline across **multiple regimes/folds**, not 1 lucky spike | Catches structural shifts in 60 seconds and prevents shipping fragile overfits |

---

## Part C — Fast Build Guide for the Coding Agent

### Option 1: 15-Minute Hackathon MVP (Self-Contained HTML Explorer — Zero Frontend Setup)
When starting cold on a brand-new 12h hackathon repo without an existing React app:
- Write ONE vectorized Python script `tools/forensics_report.py` (numpy + pandas + plotly) that computes Modules 1–5, writes `AGENT_REPORT.md` + `summary.json`, and outputs a single self-contained tabbed `forensics.html` (embedded Plotly divs + dark-theme CSS + JS tab switcher).
- Write ONE companion script `tools/run_report.py` that reads runs through `sf-harness ledger` and `diagnose` (never by listing `runs/`) and outputs `results.html` (Tab 6 + Tab 7 scorecard + Tab 8 Pareto/Oracle).
- **Speed rule:** Vectorize with numpy/polars; cache parsed arrays to `.npz`/`.parquet`; downsample full-tape timelines to `≤ 3,000` points (LTTB/1s), keeping full raw resolution strictly inside bounded Microscope slices (`≤ 15 s` / `≤ 20k` rows).

### Option 2: Full Interactive Dashboard (React + Vite + ECharts + Flask)
When upgrading an existing web dashboard:
- Precompute artifacts via CLI (`build_forensics` + cached `diagnostics.py`) so every Flask `/api/*` endpoint responds in `< 200 ms` with `< 1.5 MB` JSON.
- Keep `microscope.py` strictly bounded (`t1 - t0 <= 15s`, `<= 20k` rows) reading an indexed `.npz`/`.parquet` file.
- See `$KB/second-foundation/05-frontend-upgrade-plan.md` (KB: see `README.md`) for the complete React/Flask file layout, API endpoints, and 4-phase implementation checklist.
