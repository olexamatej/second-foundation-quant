# IDEA_MENU.md — Comprehensive TL;DR Catalog of Quant Techniques

> **What this is:** A dense, no-BS catalog of **12 quant archetypes and 100+ high-leverage techniques** — especially the ones AI agents almost never try unless explicitly told.
> **How to use:** Identify which archetype(s) match your competition, run your forensics + aspect-oracle headroom check, then pull concrete structural ideas from the matching sections below.

---

## 0. Cross-Cutting Techniques (Work Across Almost Every Archetype)

### Estimation & Filtering (Beat Simple Averages)
- **Kalman `[level, velocity]` filter:** Track latent price + drift simultaneously; fix filter lag via targeted lead `F_eff = F + k·V` (`k ≈ 0.1–0.3` horizons) instead of broad momentum chasing.
- **1D Bayesian grid / particle filter:** Handles arbitrary non-Gaussian likelihoods, jumps, and nonlinear constraints in pure Python stdlib (`O(G)` per step).
- **Censored-observation likelihood (no-cross clipping):** A quote pinned against the opposite touch (`bid = ask - 1`) gives a *one-sided inequality* (`S >= bid + D`), NOT a point estimate `S ≈ bid`.
- **Outlier mixture floor (`η = 0.02–0.15`):** Mix every observation likelihood with a uniform floor so fat-finger prints, mechanical bots, or data glitches never nuke the state estimate.
- **Permanent vs. transient impact split (`S = F + Y`):** Decay transient stock `dY = -Y/τ dt` when impact curve `G(τ)` peaks early and reverts.
- **Online HMM regime probability (`p_vol` / `p_trend`):** Smooth posterior over discrete regimes updated by spread/vol/arrival likelihood ratios — beats lagging trailing-vol thresholds.
- **Savitzky-Golay / double-EMA / Kalman-smoothed residuals:** Clean noise without adding excessive phase lag.
- **Robust estimators (Huber / median / winsorized / rank):** Neutralize heavy-tailed jumps in online regressions and volatility estimates.

### Sizing, Constraints & Payoff Geometry
- **Soft-penalty vs. hard-cap math:** Under flat breach fees (`C/s` for `|I| > B`), never drift slightly past `B`; either stay strictly inside `B` or size near hard cap `Q_max` on confirmed high-EV dislocations with a fast unwind (`Q·(edge - slip) >> C·T_unwind`).
- **Separate opening vs. closing edge hurdles:** Closing existing risk should require far less edge (or even negative raw edge under inventory risk) than opening fresh risk.
- **Unused capacity headroom:** Check if resting extreme catch quotes or staggered exits in `B..Q_max` headroom captures sweeps safely.
- **Coupled 4-part execution packages:** Co-design `armed regime/precursor + multi-signal confirmation + conviction sizing + time-escalating exit` (e.g., passive `0..T1`, progressively aggressive crossing after `T1`). Never test sizing alone on a noisy trigger!
- **Volatility-scaled sizing (`size ∝ signal / σ_t` or `1 / σ_t²`):** Equalizes risk across calm/wild regimes; massive Sharpe & drawdown booster.
- **No-trade buffer / hysteresis deadband:** Trade only when `|w_target - w_curr| > cost_hurdle` and use `enter_th > exit_th` to kill fee churn.
- **Dynamic kill-switch / drawdown throttle:** Cut cap (e.g. `100 → 20` with exponential backoff) if trailing PnL drops beyond `k·σ` — crucial under zero-floor z-score scoring!
- **Regime shutdown:** Explicitly test **turning OFF** passive quoting (or all trading) in regimes where conditional markouts are negative.
- **Scoring-function alignment:** Optimize directly for competition metric (PnL vs. Sharpe vs. Calmar vs. `max(0, z)` vs. RMSE/log-loss).

---

## 1. LOB / HFT Market Making (Replay — Real or Simulated)

- **Queue-priority engineering:**
  - Never cancel-and-repost unchanged touch quotes; use size-reducing `modify_order` (with airtight `pending_mod` accounting!) to preserve FIFO rank on flattening portions.
  - **Pre-join behind depleting touch:** When touch depletes (`share < 10%` and `qty < 50%` peak), trim adding size and rest 1 tick behind so you sit at the front of the *new* touch when the level breaks.
  - **Queue-position conditioned quoting:** Pull/widen when lots ahead is huge (markouts collapse at the back of the queue!).
- **Stale-quote sniping (latency arbitrage against slow makers):** Send IOCs into quotes crossing your fair value `F` before slow makers cancel (`5 ms` vs. `20–40 ms`).
- **Adverse-selection protection:** Pull or step back on `dist(quote, F) < θ`, multi-level sweeps (**S1 sweeps**), rapid touch depletion, or high short-window toxic flow (`100–500 ms`).
- **Microstructure price signals beyond L1 mid:**
  - **Stoikov calibrated microprice** (state-dependent Markov shift by spread & imbalance).
  - **Multi-level OFI (MLOFI)** weighted across levels `1..5` (exponential/power decay).
  - **Nonlinear / cube-root / square-root impact (`sign · q^α`)** and **size-weighted mid gap**.
  - **Quote-age disagreement:** Fresh quotes carry much more information than old stale quotes.
  - **Trade-sign & unfilled-IOC tells:** Unfilled/rejected aggressive orders reveal price bounds or side bias.
- **Participant & bot filtering (when present):**
  - **Iceberg detection:** Excess same-price refill within `1–20 ms` of full fill → lean with iceberg support / don't fight the hidden wall.
  - **Ladder / shelving filter:** Drop mechanical multi-rung bursts (`exact Δt`, 1-tick steps behind touch) from fair-value updates — **CRITICAL: disable any hold-delay during jumps/droughts!**
  - **TWAP / metaorder detection:** Fixed-size, fixed-interval IOCs → ride predictable impact during episode, fade transient portion after last child.
  - **Reactive/informed touch joiner:** Instant (`1 µs`–`1 ms`) refill at touch after fills/cancels → directional drift tell.
  - **Precursor / drought detection:** Maker-insert rate collapse or cancel burst signaling an impending shock jump → pull all stale quotes *before* the jump!
- **Spread-capture & execution refinements:**
  - **Inside-spread pennying** ONLY when spread ≥ 2–3 ticks AND edge budget vs. `F` is positive (blindly pennying wide spreads loses badly!).
  - **Volatile mode = snipe-only + flatten-only passive exit** when two-sided volatile quoting is negative-EV.
  - **Anti-breach in-flight guard:** Track `abs(inv + s·(resting + pending_add + new)) <= cap`; treat pending cancels as STILL LIVE until exchange confirmation; return early on empty/one-sided book!

---

## 2. Live Multi-Team Simulated Exchange (Adversarial / Reactive)

- **Harvest forced liquidations:** Detect rival bots pinned near position caps, margin calls, or end-of-round flatten timers; quote wide to absorb their urgent crossing orders.
- **Fade naive rival bots:** Spot predictable 1-tick pennyers, overreacting momentum chasers, or slow cross-asset updaters; let them push price away from fair value, then fade.
- **Adversarial quote-stuffing / rate-limit discipline:** Respect orders/sec budgets strictly; prioritize cancels & high-EV takes over low-EV quote updates.
- **Toxic counterparty / sweep shielding:** Pull/widen immediately on multi-level sweeps or repeated same-direction fills within `<500 ms`.
- **Anti-fingerprinting:** Slightly jitter non-critical quote sizes/refresh intervals so rival teams can't detect and front-run your strategy.
- **State-resync & disconnect resilience:** Handle out-of-order acks, partial fills during cancels, and full order-book resyncs gracefully without double-counting inventory.

---

## 3. Multi-Asset Stat-Arb, Pairs, Baskets & ETFs

- **Cross-asset lead-lag matrix:** Measure `corr(r_A(t), r_B(t + lag))` across lags (`10ms..5min`); use the liquid leader (index future, BTC, spot ETF) to quote/trade lagging assets!
- **Exact structural / accounting parity:**
  - ETF vs. weighted basket components (`NAV = Σ w_i P_i`)
  - Triangular FX / crypto loops (`A/B × B/C vs A/C`)
  - Conversion / creation-redemption arbitrage *net of exact landed fees + non-atomic leg execution risk*!
- **Cointegration & dynamic hedge ratios:**
  - Estimate spread `z_t = y_t - β_t x_t` via **Kalman-filter dynamic β** or Johansen/OLS on rolling train windows (never static full-sample β!).
  - Measure Ornstein–Uhlenbeck **half-life** `t_{1/2} = -ln(2)/ln(φ)` to set exact lookback and holding horizon.
- **Spread execution & risk:**
  - **Legging order:** Execute the illiquid/volatile leg first (or passively) and hedge immediately on the liquid leg.
  - **Correlation-breakdown stop:** Scale down or pause pair trades when spread variance explodes or rolling correlation drops below threshold.
  - **PCA / statistical factor residuals:** Regress each asset on top `k` rolling PCA factors; trade mean reversion on the orthogonal residual `ε_{i,t}` rather than raw pairs.

---

## 4. Cross-Sectional Factor & Ranking Alpha (Universe of N Assets)

- **Cross-sectional neutralization:** Demean / rank-normalize (`rank → z-score` or Gaussianized rank) signals *across assets at each timestamp* to strip out common market noise!
- **Factor / beta neutralization:** Project target portfolio weights orthogonal to market beta, size, volatility, or sector exposures (`w ← w - B(B^T B)^{-1} B^T w`).
- **Classic cross-sectional signals worth checking fast:**
  - Short-term reversal (1–5 bars / 1–5 days, especially **volatility-adjusted** `r / σ` and **volume-weighted**).
  - Medium-term momentum (`t-20..t-2`, skipping most recent bar to avoid short-term bounce).
  - Volume-price divergence, Amihud illiquidity (`|r| / dollar_vol`), high-low Parkinson/Garman-Klass vol ratio, idiosyncratic vol anomaly.
  - Residual momentum / lead-lag industry momentum.
- **Turnover-penalized portfolio construction:** Solve `max w^T α - (λ/2) w^T Σ w - c ||w - w_prev||_1` (or use simple trade-band shrinkage `w = clip(w_prev, w_target - δ, w_target + δ)`) — routinely doubles net Sharpe vs. naive full rebalance!
- **Covariance shrinkage:** Always use **Ledoit–Wolf** or diagonal shrinkage on sample $\Sigma$ when `N` is large relative to `T`.

---

## 5. Time-Series & Tabular Return Prediction (Bar / ML Sprint)

- **Target engineering (often 3× bigger gain than model choice!):**
  - Predict **vol-normalized returns** `r_{t,t+h} / σ_t` instead of raw returns.
  - Predict **cross-sectional excess return** `r_{i} - median(r)` or **triple-barrier labels** (hit +TP vs -SL vs timeout).
  - **Horizon matching:** Sweep `h` guided by Variance Ratio & Aspect Oracle — predicting the wrong horizon wastes everything.
  - **Sample weighting:** Weight training rows by tradeable volume, inverse noise variance, or recency decay.
- **High-signal domain features (before throwing 200 junk lags):**
  - **Signed flow / depth (Kyle's λ proxy)**, buy-sell imbalance, close-location value `(2C - H - L)/(H - L)`.
  - **Realized vol ratios** (`σ_short / σ_long` — vol-of-vol & compression breakouts), Parkinson/Rogers-Satchell range vol, upside vs. downside semivariance skew.
  - **Interaction features:** `imbalance × spread`, `flow × (1/depth)`, `return × volume_zscore`, `momentum × regime_vol`.
  - **Clock / calendar / session features:** Time since open, time to close, funding/settlement countdown, day-of-week, auction boundaries.
  - **Fractional differentiation** (preserve memory while achieving stationarity instead of losing level info with integer differencing).
- **Model & validation craft:**
  - **Orthogonal ensemble:** Blend **1 linear/Huber/Ridge model + 1 shallow regularized GBDT (LightGBM/HistGBDT, depth 3–5, strong L2/min_child) + 1 simple economic rule** — almost always beats a deeply tuned single GBDT out-of-sample!
  - **Purged & embargoed chronological CV:** Purge label overlaps at split boundaries; check **fold win-rate + worst fold + IC stability over time**.
  - **Signal-to-trade optimization:** Optimize entry/exit hysteresis, vol-scaled sizing, and deadbands *net of exact fees* on validation folds.

---

## 6. Options, Volatility Surface & Derivatives

- **Model-free no-arbitrage checks FIRST:**
  - **Put-call parity:** `C - P = S·e^{-qT} - K·e^{-rT}` (instant risk-free arb if violated net of fees!).
  - **Vertical spread monotonicity** (`0 ≤ -∂C/∂K ≤ e^{-rT}`), **butterfly convexity** (`∂²C/∂K² ≥ 0`), **calendar monotonicity**.
- **Implied volatility smile / surface trading:**
  - Invert market mids to Black–Scholes / Bachelier IV (using forward `F`, never raw spot if rates/dividends exist!).
  - Fit a smooth **low-parameter smile** (quadratic in log-moneyness `m = ln(K/F) / (σ√T)` or delta, or SVI) across strikes at each timestamp.
  - Trade **residual IV dislocations** (`IV_market - IV_fitted`) while continuously **delta-hedging** with the underlying!
- **Volatility risk premium & gamma scalping:**
  - Compare implied vol (`IV`) vs. forecasted realized vol (`RV` via HAR-RV / EWMA / Parkinson): sell overpriced IV (delta-hedged) or buy cheap gamma before high-vol regimes.
  - Manage **vega, gamma, and pin risk** near expiry (delta explodes at `K ≈ S` as `T → 0`; reduce/close near-ATM short gamma before expiration!).

---

## 7. Futures, Perpetuals, Basis & Carry / Funding

- **Cash-and-carry / spot-futures basis:** Trade `basis = (F - S) / S` mean reversion toward fair carry (`r - q` or funding rate), accounting for borrow/margin costs and expiry convergence (`basis → 0` at maturity).
- **Perpetual funding-rate arbitrage:** Long spot + short perp when funding is persistently positive (net of entry/exit fees + funding reset timing); watch for **pre-funding price jumps** around 8h/1h funding timestamps!
- **Calendar / term-structure spreads:** Trade roll yield, slope/curvature (butterfly across front/mid/back maturities), and expiry roll congestion.
- **Liquidation cascade trading (crypto/leveraged futures):** Rapid open-interest drop + extreme funding + aggressive sweep = forced liquidation cascade → ride short-term momentum during cascade, then fade violent V-rebound once OI stabilizes.

---

## 8. Auctions, Fixing & Closing-Cross Imbalance

- **Paired vs. unpaired imbalance:** Track `imbalance_ratio = unpaired / (paired + unpaired)` and its **rate of change** over the final minutes before uncrossing.
- **Indicative clearing price vs. continuous mid:** Measure `far_price - mid` and `near_price - mid` convergence; large persistent divergence predicts auction clearing move (and post-auction reversion!).
- **Late-window liquidity arrival:** Account for nonlinear arrival of offsetting auction orders in the last 60–120 seconds; never extrapolate linear imbalance from T-10m blindly.
- **Post-auction reversal:** Auctions often overshoot to clear institutional MOC/MOO imbalances → test fading the auction jump immediately after continuous trading resumes.

---

## 9. Optimal Execution & Liquidation

- **Almgren–Chriss tradeoff:** Front-load liquidations when volatility risk $\sigma$ dominates impact; spread out when temporary impact dominates.
- **Volume-curve (VWAP / POV) adaptation:** Execute proportionally to predicted intraday liquidity curve rather than uniform clock time.
- **Transient-impact scheduling (Obizhaeva–Wang):** Split large child orders with pauses calibrated to measured book-resilience / impact half-life $\tau$ so liquidity replenishes between slices.
- **Opportunistic passive-aggressive hybrid:** Post passive limit orders on the favorable side of short-term alpha (`microprice`/`OFI`) and cross aggressively only when behind schedule or when alpha turns strongly adverse.

---

## 10. Event-Driven, Scheduled Releases, News & Regime Breaks

- **Pre-event risk hygiene:** Flatten or reduce zero-mean inventory and pull resting quotes ahead of unforecastable scheduled announcements (macro releases, earnings, funding, shocks) — eliminates massive left-tail variance at near-zero expected cost.
- **Post-event drift vs. overreaction:** Measure event-aligned cumulative returns `[0, +1s, +10s, +1m, +10m, +1h]` conditioned on **surprise magnitude** and **initial spread/liquidity state** — distinguish under-reaction (PEAD / drift → follow) from liquidity-vacuum overshoot (fade once spread normalizes).
- **Structural break / changepoint detection:** Use CUSUM or online Bayesian changepoint detection on return mean, variance, and correlation to reset stale rolling estimators rapidly.

---

## 11. Portfolio Optimization & Risk Allocation

- **Kelly & fractional Kelly (`0.25×–0.5× Kelly`):** Optimal log-wealth growth with safety margin for estimation error (`f* = μ / σ²`, half-Kelly gets 75% of growth with 25% of variance!).
- **Hierarchical Risk Parity (HRP) / Inverse-Vol weighting:** Dramatically more stable out-of-sample than unconstrained Markowitz mean-variance inversion (`Σ^{-1} μ` blows up on noisy correlations!).
- **Drawdown-controlled leverage (CPPI / vol targeting):** Scale gross exposure to maintain constant target realized volatility `σ_target / σ_realized`, clamped by `[min_lev, max_lev]`.
- **Strategy-level combining:** Combine uncorrelated strategy sleeves by inverse residual variance (check **downside loss overlap** across blocks — different parameter names don't mean real diversification!).

---

## 12. Fast Sanity Checks (Kill Fake Alpha in 5 Minutes)

> In this repo the binding checks are the harness ones: `[IDENTICAL]` (off control), `perturb` ±15% (plateau), `diagnose` Drop-top-5 (outliers), and `sf-robustness` (placebo, stress, worse environment).

- [ ] **Off-control parity:** `FLAG=0` reproduces parent PnL, fills, and orders bit-for-bit.
- [ ] **Sign-reversal / timing-placebo check:** Flipping signal sign or delaying trigger by `2–5×` horizon MUST hurt PnL.
- [ ] **Execution cost stress:** Re-run with `1.5×` fees / `2×` latency / worst-case fill assumption — does edge survive?
- [ ] **Outlier removal check:** Drop the top 1–3 best blocks/trades — is the remaining strategy still positive (for steady-state alpha), or honestly classified as a tail-event strategy?
- [ ] **Parameter plateau:** Perturb every new knob `±30%` — sharp needle spikes = overfit; flat plateau = mechanism.
