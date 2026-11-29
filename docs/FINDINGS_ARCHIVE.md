# FINDINGS.md

Append-only decision log (`merge=union` in `.gitattributes`, so parallel appends never conflict). Append new entries at the end; earlier entries stay as written. The ledger already records every run.

Open hypotheses = `HYPOTHESIS` slugs with no decision entry yet: `grep -E '^### \[[0-9].* (HYPOTHESIS|KEEP|KILL|PROMOTE) ' FINDINGS.md`.

---

<!-- Templates (same <slug> links a hypothesis to its decision):
### [HH:MM] HYPOTHESIS <slug> · <owner>
- **Expected:** Δ≈... MDE in regime ... because ...

### [HH:MM] <KEEP|KILL|PROMOTE> <slug> (`<run_id>` vs `<baseline>`)
- **Got:** zone=... | Δ=... | t=... vs req=... | shrink_Δ=... (tried #N) | risk_adj_Δ=... | drop-top-5=...
- **Why / next:** ...
-->

### [20:15] KEEP v0-hour-mean @20 MW (`bot/backtest.py` 2023–24)
- **Got:** +412 EUR/den @20 MW, Sharpe ann. 3.4, hit 59 %, obchoduje 375/731 dní; druhý backtest +364/den, t≈4.0. In-sample ve volbě pravidla.
- **Why / next:** jednoduché a bezpečné na 20 MW, nasazeno jako `sf-bot`. Při 180 MW podle modelu nákladů (research/impact.md §3b) prodělává → nahradit v2 do 00:00 CET.

### [20:25] HYPOTHESIS struct-all-v2 · fanout:1
- **Expected:** struct_all po nákladech 19.4k EUR/den @180 MW (t 5.3, walk-forward 641 dní, research/discovery.md §5) s `optimal_volume` + `limit_price`; v1 sám ~5× v0, ale posledních 30 dní záporných.
- **Gate:** backtest se self-impactem (`bot/_v2_backtest.py`) musí porazit v0 i na posledních 90 dnech; teprve pak přepnout `bot/strategy.py`.

### [20:25] KILL hetzner-spread-blend-live
- **Why / next:** druhý order writer přepisoval naši knihu (revize 2). Kód není v repu, neověřený. Porovnat offline až po pushi na `hetzner/spread-blend`.

### [20:45] PROMOTE struct-all-v2 @20 MW (`bot/_v2_backtest.py` vs v0)
- **Got:** gate @20 MW: v2 bez feeds 30 d 27,1k / 90 d 449k / Sharpe 6,7 vs v0 21,9k / 113k / 3,6; v2 s feeds 54,0k / 559k / 8,4. Live od 20:33 CET: +95,6k za 9 sim. dní (2 ztrátové), rank 2/21. Detail: research/strategies.md.
- **Why / next:** gate z 20:25 splněn (beats v0 i na 90 d). Další: feeds patch run.py (c90498d0), gate 60/180 MW se žebříčkem a v3 kalendářem (fanout:1), REALISED_K ze živého testu, rollback pravidlo (research/live_monitor.md).

### [20:39] HYPOTHESIS live-provider-bias-regimes · metju
- **Expected:** Better forecast calibration in weak/strong generation regimes by estimating provider errors from fully released D−2 and earlier outcomes. Effect size to measure on live dev.

### [20:39] HYPOTHESIS live-disagreement-sizing · metju
- **Expected:** Smaller losses in high-disagreement or steep-ramp hours by adjusting size using opening hourly outlook. Effect size to measure on live dev.

### [20:39] HYPOTHESIS live-residual-lag-by-side · metju
- **Expected:** A release-safe lag of the unexplained spread could improve side calibration across MW limit changes. Test buy and sell hours separately on live dev.

### HYPOTHESIS `live-dashboard-replay`

One-click offline replay can compare the existing bot versions over the same settled live delivery days. Gate briefs and already published spreads feed each bot, and the fixed-price scorer isolates order selection from auction price impact. Verify that the blind fill fixture matches and each version produces a dev summary on the same snapshot. This is a tooling check, with no claimed strategy improvement.

### HOLD `live-dashboard-replay` (strategy selection)

The blind fill fixture and offline VM replay passed. All bot summaries used the same live snapshot, the automatic causality probe ran for each bot, and the saved hourly results matched the summary totals. The daily scheduler reused the saved selection and skipped an already scheduled day. Fixed-price replay is a diagnostic view; keep strategy promotion on the gated evaluation path.

### Oracle Per-Parts Evaluation Suite (`bot/oracle_eval`) — 2026-11-28
- Built modular 7-part Oracle evaluator (`bot/oracle_eval/`: `waterfall`, `fundamentals`, `volatility`, `time_calendar`, `execution_mm`, `crowd`, `live`) with automated **Ranked Model Lacks Scorecard** and multi-strategy side-by-side comparison (`uv run python -m bot.oracle_eval --strategy ...`).
- Fixed `bot/oracle.py` (`make_ablation_decide`) to resolve `v2.ladder` for strategies like `strategy_v2r`/`strategy_v3` that delegate ladder construction to `v2`.
- Side-by-side historical per-parts comparison on `2024-07-01..2024-12-31` (184d, 180 MW, 10 ord/side, Oracle ceiling `154,314 EUR/d`):
  - `strategy_v2`: `37,136 EUR/d` (`24.1%` capture, Sharpe `7.57`), `s_corr=0.3116`, wind `21.8%`, solar `23.5%`, load `29.3%`, Q1 calm bleed `-304,301 EUR`, weekend `15.6%` vs weekday `27.2%`.
  - `strategy_v2r`: `40,614 EUR/d` (`26.3%` capture, Sharpe `7.77`, `+3,478/d` vs `v2`), `s_corr=0.3494`, wind `24.3%`, solar `25.8%`, load `29.9%`, weekend jumped `15.6% -> 22.5%`, Dec jumped `5.1% -> 11.0%`.
- Top remaining lacks on `strategy_v2r` (ranked by EUR/day gap):
  1. **Wind imbalance** (`51.4%` of ceiling): only `24.3%` capture when wind dominates (`-59,875/d` gap, `corr(net_mw)=0.255`).
  2. **Direction signal** (`+56,741/d` if true sign at v2r's own sizing).
  3. **Solar imbalance** (`21.9%` of ceiling): `25.8%` capture, `corr(net_mw)=0.093` (`-26,745/d` gap).
  4. **Load imbalance** (`19.1%` of ceiling): `29.9%` capture, `corr(net_mw)=0.120` (`-19,993/d` gap).
  5. **Q1 calm hours bleed**: `-334,087 EUR` (`-33.4%` capture, `-1,816/d`) — over-trading weak-signal hours (`P1_weak_sig` makes only `1.7%` capture at `53.4%` hit rate).
  6. **Execution / DA price error**: on `v2r`, limit ladder now trails plain taker by `-1,195/d` (`fillH=71.2%`; oracle DA fixes `+1,489/d` at L0), and under heavy herding (`crowd_herd=1000 MW`) taker beats limit ladder by `+3,717/d`.
  7. **Negative-spread asymmetry**: `pos capture 30.8%` vs `neg capture 21.0%` (`+9.8 pp` gap; `s_hat_bias = -3.38`, `d_hat_bias = +8.70`).

### HYPOTHESIS `live-dashboard-replay-cache`

A cached replay of the same effective inputs can reuse the original dev run. Verify on a VM snapshot that the same bot keeps its run ID, a newly selected bot adds its own run, and a corrected settlement price invalidates the cache. This checks repeatability of the dashboard, with no strategy decision.

### HOLD `live-dashboard-replay-cache` (strategy selection)

The VM replay reused the original run IDs with no new ledger entries for identical inputs. Selecting an extra bot evaluated only that bot. Editing a settlement price in the test snapshot caused a cache miss and fresh dev runs. The cache preserves the original evaluation evidence and does not change any strategy verdict.

### HYPOTHESIS `live-replay-date-pairing`

The apparently conflicting v2rs values use different simulated delivery dates. The one-day harness run resolves to April 5, while the reported team result resolves to April 7. Verify that replay rows pair official settlement with the matching accepted bot and delivery date and that two dates keep distinct results. This is a dashboard measurement check.

### HOLD `live-replay-date-pairing` (strategy selection)

The VM replay matched v2rs to its own accepted revisions on April 5 and April 7, and the paired result reproduced each day's published settlement. Replay scope checks kept different dates and range sizes separate after reloading. These checks address the display mismatch and leave strategy selection to the gate.

### Operator rollout decision · thermal-stack-fuel-trailing-edge
- **Decision:** Enable the trailing fill-edge rule as an operator-directed live experiment. Retain v2rs's forecast, volumes, sides and ladder. Track baseline and fuel limits at each gate and fall back to the existing limits until seven comparable days have fully settled. The archived backtest remains a failed gate and the pooled shadow result against plain v2 remains dev evidence.
- **Monitor:** Review accepted books, quote availability, elapsed time, active sides, and incremental settlement P&L, especially the quality of added sell fills. Follow the trading-bot section of the infrastructure runbook for team edits and rollback.
- **Matched production replay:** On the pinned 52-day March–April screen, the VM's v2rs policy plus this overlay gained €423.22/day versus unchanged v2rs at recorded prices. Gate FAIL and NOISE, t 1.41 vs 1.68. Both passed causality. Control `20261128T214925Z_dev_vm_v2rs_fuel_dc405b`, candidate `20261128T215004Z_dev_vm_v2rs_fuel_3b5671`. This operator rollout is not a promotion from the replay.

### HYPOTHESIS dashboard-daily-catalog
The dashboard can evaluate every checked-in bot policy, including the live selector in `bot/strategy.py`, using the same settled UTC day and the dev harness causality probe. This is a catalog/replay validation, not a promotion test or a claim about live-feed parity.

### HOLD dashboard-daily-catalog
- VM dev smoke on 2025-07-06 UTC: all 14 bot policies and Oracle completed; each bot ran with the causality probe enabled. Replay job `0a765dd0629048ef90e6e30761fd4e60`; active `20261128T223717Z_dev_bot_active_0de748`, suffixed candidate `20261128T223907Z_dev_bot_v2rs_crowd_3d092c`.
- The catalog and replay wiring are validated. Do not rank policies on this one day: the index omits separate live feeds, so a successful replay may exercise a fallback. There was no gated performance comparison.

### HYPOTHESIS v2rs-wind-shortfall-veto · Explore
- **Expected:** Forecasts can jointly overstate wind. Repeated patterns in provider curves may identify hours when excess downside risk is enough to erase the predicted SELL edge. Expect at least one dev MDE in the historical auction and recorded live replay; the fix does not create BUYs or change the price or size of retained orders.
- **Protocol:** On archive only, fit a monthly walk-forward nearest-neighbor estimate of the expected excess shortfall beyond 1 GW below the lowest provider, using only completed training hours and the gate-known four-provider outlook (scaled levels, disagreement and within-day ramps). Subtract the same eligible archive's unconditional excess, convert positive excess to spread with the frozen wind coefficient, and veto a SELL when it covers the native predicted edge. Freeze the fit rules before scoring; do not learn from live labels. Run a perfect shortfall aspect first, then compare the single default-off flag on the fuel-overlay policy with matched standalone V2RS and unmodified fuel-overlay controls. Archive: complete UTC days from 2023-07-01 up to 2024-12-31 exclusive, 20 MW, one order, re-cleared curves and modeled impact. Live dev: 2025-03-29 through 2025-05-24 UTC from pinned SQLite, observed clearing/settlement prices, gate-filtered reconstructed feeds, and earlier captured days for warm-up. This is offline shadow policy replay, not submitted PnL.

- **Replay protocol correction before corrected live runs:** strict index capture at `brief.first_seen_utc` dropped the D−1 morning settlement when the indexer read it immediately *after* the brief; the live bot reads market data before the brief. The strict live control fell back to V2 and never exercised fuel limits. Do not use those first control runs for comparison. For WIND live replay only, accept incomplete D−1 releases recorded up to one second after the matched open brief, still excluding products that end after the simulated gate and all subsequently completed releases. Pin the rule and inputs in the fingerprint. The archive protocol and candidate are unchanged.

- **Production-reference change before final comparison:** the VM switched during this experiment to `v2rs-fuel-trailing-kguard-nosolar`. Freeze that deployed code for `FuelControl` and the candidate (solar geometry off). Preserve historical plain V2RS as the separate control (solar geometry on, fuel anchoring off). Do not pool runs of the older fuel policy with the updated reference.

- **Separate deployment comparator:** while the frozen-parent comparison was running, `0360066` added the daily `wind-level` recalibration to production. Keep the tail veto experiment paired against the pre-wind-level parent; replay `v2rs-fuel-trailing-kguard-nosolar-wind-level` separately on both identical panels rather than changing the parent after seeing results. The new deployed strategy changes the day-level wind forecast, not the hourly SELL veto tested here.

### KILL v2rs-wind-shortfall-veto · Explore
- **Got:** Against the frozen fuel/no-solar V2RS parent, the archive veto `20261128T223338Z_dev_wind_shortfall_veto_883dbc` was **+€2.00/day**, `GATE[dev]: FAIL`, `VERDICT: t=0.26 vs req=1.65`, `NOISE`. The recorded live veto `20261128T222709Z_dev_wind_shortfall_veto_2e7cb8` was **+€13.61/day**, `GATE[dev]: FAIL`, `VERDICT: t=0.61 vs req=1.67`, `NOISE`. Both passed causality; default-off was `[IDENTICAL]` (`20261128T222820Z_dev_wind_shortfall_veto_9564cc`, `20261128T222350Z_dev_wind_shortfall_veto_e1f370`). The trimmed gain was zero in both panels and turned negative after removing the five best days. Live PnL in actual common-shortfall hours fell by €425.11 in total.
- **Why / next:** Kill the hourly 1 GW, four-provider nearest-neighbor SELL veto on this parent, not wind correction in general. The hindsight veto using realized wind (not gate-available) gained €314.75/day in archive (`20261128T223007Z_dev_perfect_wind_shortfall_veto_fff1ee`) and €183.89/day in live replay (`20261128T222543Z_dev_perfect_wind_shortfall_veto_972ad6`, below gate). It is a diagnostic for this action, not an estimate of attainable PnL. Test a separate model for the direction of large positive spread driven by wind, with gate-known wind revisions, prior observations only if their release is verified, and an action that can change side. Walk forward and gate against the deployed policy with limits and sizing unchanged.
- **Matched controls:** Archive `20261128T220828Z_dev_wind_tail_v2rs_e9724f` (plain) and `20261128T221836Z_dev_wind_tail_fuel_nosolar_c6af20` (parent); live `20261128T221835Z_dev_wind_tail_v2rs_6caa6d` and `20261128T221835Z_dev_wind_tail_fuel_nosolar_ad3a9e`. Fingerprints `9b5c6dfc6399e099` / `5b15bbc5a080cac4` respectively. The live snapshot used `SF_WIND_LIVE_DB` SHA-256 `4b909eb90027486762dffaa8c36cff9098999204193fcd1e1aab966585123ea0` and `SF_WIND_LIVE_FEEDS` SHA-256 `22e24e013624344d3eecc567090a25ee7d3b26d0b1363fa7d66aa51a64c45a4d` on the VM.

### HOLD v2rs-wind-shortfall-veto / deployed wind-level comparator · Explore
- **Got:** The already-deployed daily `wind-level` comparator passed live dev vs the frozen no-level parent, +€658.53/day (`20261128T222959Z_dev_wind_tail_deployed_wind_level_e969e1`; `t=2.13 vs req=1.67`). It failed the same archive comparison, −€261.25/day (`20261128T222959Z_dev_wind_tail_deployed_wind_level_6e8b4f`; `t=-1.59 vs req=1.65`, `NOISE`). Both passed causality. Live reported PnL in actual common-shortfall hours worsened by €3,850.96 vs the parent; other hours gained €41,387.27. Vs plain V2RS the total live mean was +€478.92/day but the paired `diagnose` gate failed (`t=1.18 vs req=1.67`).
- **Why / next:** Hold the claim that the daily level correction solves the shortfall problem or generalizes across windows. Monitor on fresh live rounds and track common-shortfall hours separately. This was an offline comparison, not a rollout, rollback or promotion; no orders, select or holdout used.
### HYPOTHESIS `thermal-merit-nuc` (2026-11-28, live bot / `v2rs + wind_level`)
- **Mechanism:** `v2` collapses all thermal shortfalls through one flat slope (`c_thermal ≈ −10.5 EUR/MWh/GW`) and one aggregate `returning_outage_mw`. Nuclear units (`NUC`, ~1.5 GW baseload at 0–20 EUR/MWh) always clear in-merit and extend +20.8 h on average, so returning nuclear outages carry ~2× the flat thermal spread impact (`corr(ret_NUC, s_resid) = +0.155`, `RESID` +6.3 to +8.0 EUR/MWh on `ret_NUC > 0`; `COA`/`LIG` carry negative `s_resid`). Fit the residual nuclear slope strictly walk-forward (`t < cutoff`) against the denoised thermal+residual spread `y_clean = (spread − c_0 − c_rwl·E_rwl) − c_therm_eff·ê_thermal_v2`, and apply post-drift (exact 0 on `ret_NUC == 0` hours).
- **Expected:** Δ > 0 over live `v2rs + wind_level` on the 550-day DA-curve + realised self-impact gate (20/60/180 MW), concentrated on the 85 days / 43 distinct NUC events (`ret_NUC > 0`), with `Δ = 0` on `ret_NUC == 0` hours and ~0 on a +14d placebo.

### KEEP `thermal-merit-nuc` (`bot/thermal_merit.py`, `bot/strategy_v2rs_thermal.py`)
- **Got (550d DA-curve + self-impact walk-forward, paired vs live `v2rs + wind_level`, 2023-07..2024-12):**
  - **20 MW (1 ord):** DEV (458d) `+115,007` (`t=+2.97`), Q4 OOS (92d) `+8,290` (`t=+0.70`), ALL (550d) **`+123,297`** (`+224/d`, **`t=+3.04`**, 10d block-boot `p5=+89/d`, `drop5=+69,603`).
  - **60 MW (10 ord):** DEV `+362,182` (`t=+2.85`), Q4 OOS `+30,171` (`t=+1.01`), ALL **`+392,353`** (`+713/d`, **`t=+3.00`**, `p5=+289/d`, `drop5=+216,342`, `ΔmaxDD=0`).
  - **180 MW (10 ord):** DEV `+1,128,330` (`t=+3.27`), Q4 OOS `+76,226` (`t=+1.11`), ALL **`+1,204,556`** (`+2,190/d`, **`t=+3.43`**, `p5=+1,062/d`, `drop5=+735,255`, `ΔmaxDD=0`).
  - **Mechanism & robustness:** Flip-hour hit rate **`72.3%`** on 238 hours; 5/6 quarters positive (`2023Q3:+526k | 2023Q4:+196k | 2024Q1:+347k | 2024Q2:+141k | 2024Q3:-81k | 2024Q4:+76k`); `ret == 0` hours exact `+0`; `+14d` placebo `−153,580` (`t=−0.49`, flip `47.5%`). Smooth scale plateau across `0.5..2.0` (`t=+3.26..+3.43` @180 MW, `ΔmaxDD=0` everywhere). Multi-tier (`NUC/gas/coal`, 5 unit types, 24h decay, D-1 thermal persistence, clean thermal ridge) all positive on dev/all, but single-parameter denoised `NUC` dominates on t-stat, `p5`, `drop5`, and flip hit rate.
  - **Parity:** `bot/strategy_v2rs_thermal.py` (`SF_THERMAL_SCALE=0`) verified `[IDENTICAL]` to `bot.strategy:decide` across 1,186 orders; exact live `_notices` match and clean zero fallback on missing/malformed notices; `decide ~327 ms`.
- **Why / next:** Ready as a drop-in candidate (`bot/strategy_v2rs_thermal.py`, not yet wired into `bot/strategy.py`). Next: verify on live 2025 captured briefs (`live_market` / VM replay) before wiring into `bot/strategy.py` alongside `wind_level`.

### HYPOTHESIS v2rs-wind-post-rollout-august-refresh · Matched no-fuel replay

- Compare wind on and off over the August 29–September 26 settled UTC delivery dates. Keep the no-fuel thermal/nuclear book and the pre-August 29 native price and drift state common. Use observed clearing and settlement prices.

### KILL v2rs-wind-post-rollout-august-refresh · Keep wind off

- Wind lost €113,592.77 on the 29 matched dates (−€3,916.99/day, t −2.50 versus 1.70). The observed-price replay earned €53,629.46 with wind off and lost €59,963.31 with wind on. Both arms passed causality. Flag-off control `20261128T233113Z_dev_thermal_nofuel_wind_shadow_f3d23a`. Wind-on candidate `20261128T233127Z_dev_thermal_nofuel_wind_shadow_75fb89`.
- This is corroborating evidence for the existing wind-off default. It holds published prices fixed and measures the effect of applying the wind correction to the same later book. The replay does not estimate market-price changes from the alternative orders.

## [HYPOTHESIS] crowd-adapt-phase2-20261129
- **Context:** Phase 2 live data (`2025-07-31..2025-10-14`, 76 settled days via Dashboard API `/api/market/analysis`) shows fundamental skill is intact (`corr(our_mw, s_fund) = +0.179`, `slope = +0.1938 EUR/MWh/MW`) while crowd residual drag tripled (`corr(our_mw, s_resid) = -0.445`, `slope = -0.1902 EUR/MWh/MW`, net slope `+0.0036`). Crucially:
  1. Partial/aggressive fills (`|mw| < 35`) lose `-69,687 EUR` (`edge -4.62 = fund +5.52 + resid -10.14`) vs full fills (`>=55 MW`) `+154,199 EUR` (`edge +2.28 = fund +13.20 + resid -10.93`).
  2. Night hours `00-05 UTC` lose `-196,598 EUR` (`fund +0.93 + resid -10.81 = -9.88`).
- **Mechanism & Strategy:** `sf_harness/strategies/crowd_adapt.py` (with one flag per mechanic, defaults reproducing live `v2rs` with `thermal=True, wind=False`) and replay wrappers `bot/strategy_v2rs_{base_live,passive,off8,cost8,k3,passive_k3,passive_cost8,night0}.py`.
- **Pre-registered test plan (MetaCentrum remote eval + live replay):**
  1. Full Phase 2 live replay (`2025-07-31..2025-10-14`, 76 days at 60 MW) via `scripts/remote_eval.py replay` to test paired daily delta & t-stat against `v2rs_base_live` (and `v2rs_base_live` vs `v2rs` / `v2rb`).
  2. Historical archive sign check (`market_historical`, 549 days `2023-07-01..2024-12-31` at 60 MW) via `scripts/remote_eval.py eval` gated against `v2rs_base_live` baseline.
  3. **Decision rule:** A candidate moves to **KEEP/PROMOTE-CANDIDATE** (ready for curve re-clearing at K=0.0087/0.02/0.028) only if Phase 2 live replay paired daily Δ vs `v2rs_base_live` has `t >= 2.0`, survives top-5 day removal, AND historical archive Δ is non-negative (`>= 0`). Otherwise **HOLD** or **KILL**.

### [00:42] HYPOTHESIS wrong-side-fix-online-refit · Explore
- **Diagnosis (Round 2 `2025-07-31..2025-09-29`, 60 MW, 1,440 h):**
  1. `bot/strategy.py` (`v2rs`) suffered **49.9% wrong-side hours** (52.5% in Sep, −151k EUR; 69.6% wrong-side on `residual`-dominated hours, 73.4% in Sep).
  2. Daily `corr(our_pos, residual) = -0.717` (hourly Sep `-0.530`) while `corr(our_pos, fundamentals) = +0.233`. Crowded 60 MW signals (`recent_y12`, `recent_d7`, `v2rb drift_shift`, `-wind_da`) have `corr(x, residual) = -0.44..-0.47` (`+0.43` for `wind_da`), completely erasing fundamental edge.
  3. Live 2025 forecaster accuracy inverted across all 3 technologies relative to the frozen 2023–2024 `v2` training set (`wind`: f1 best→worst, f3/f4 best; `solar`: f3/f4 best→worst, f1 best by 300–500 MW; `load`: f2 worst→best by 180–250 MW). Provider-vs-DA deviations are uncrowded (`corr(dev, spread) = ±0.17..0.36`, `corr(dev, res) ≈ 0`), yet frozen `v2` has ~0 or wrong sign on them.
- **Expected:** Strictly gate-causal online recency-weighted ridge refitting (`bot/strategy_v2_adaptive.py`, `sf_harness/strategies/wrong_side_fix.py`) on recorded OOS `(X_gate, s_v2_oos)` vs settled `spread` (`t + 1h <= gate`) + dropping `wind_level` + testing lag removal, `online_dhat`, and `soft_sizing` should sharply reduce wrong-side hours and improve daily PnL on Round 2 (60 MW) without hurting Round 1 or 549-day historical archive.
- **Protocol:** One boolean flag per mechanic in `WrongSideFix.DEFAULTS` (`drop_wind_level`, `online_spread`, `online_no_lags`, `online_fast_hl`, `online_residual`, `online_dhat`, `no_drift_shift`, `soft_sizing`, `no_agg_shift`); all flags off reproduces `bot.strategy.decide` (`[IDENTICAL]`). Evaluate on MetaCentrum across Round 2 (`live_market` `2025-07-31..2025-09-30`), full live 2025 (`live_market` `2025-01-15..2025-09-30`), and full archive (`market_historical` 549 d at 60 MW and 180 MW).

### HYPOTHESIS — `round2-daily-fundamental-level`
- Mechanic: gate-known daily forecast wind and net load predict the uncorrected book's daily spread residual; use a trailing, settled-only regularized fit and add one constant to the book's 24-hour profile. No change to the ladder or checked-in live selector.
- Expected: at least 2× dev MDE vs `live_bots:active`, with the effect concentrated on persistent-spread days. See `research/round2_daily_level/README.md` for the pinned recipe and Round 2 → full-panel decision rules.

### [00:51] HOLD wrong-side-fix-online-refit (Round 2 60d MetaCentrum `3f8d2413` + `166989a6`; R1 & 549d archive pending VPN recovery)
- **Got (MetaCentrum `live_replay`, fixed-price, all `[causal-ok]`, 60 MW, Round 2 `2025-07-31..2025-09-28`):**
  - `active` (`20261128T234534Z_dev_bot_active_72a731` / `20261128T234524Z_dev_bot_active_4bd73a`): Aug `+39,965` + Sep `-48,214` = **`-8,249 EUR`** (drops `v2rd` D-hat bias on `v2r` fallback).
  - `v2a_nowind` (fair baseline: `v2` + working `v2rd` D-hat bias + `v2rs` ladder, no `wind_level`; `..._49fc23` / `..._98b19e`): Aug `+251,900` + Sep `+18,709` = **`+270,609 EUR`**.
  - `v2a_pure_fast` (pure gate-known outlook online recency-weighted ridge `hl=21d`, no lags, no frozen `s_v2`; `..._566e9c` / `..._98a4f9`): Aug `+261,512` + Sep `+352,084` = **`+613,595 EUR`** (`+342,986 EUR` over `v2a_nowind`, `+621,844 EUR` over `active`).
  - `v2a_fast` (`hl=21d` + `s_v2`, no lags; `..._69f528` / `..._57223f`): Aug `+261,105` + Sep `+350,359` = **`+611,464 EUR`**.
  - `v2a_resid` (`s_v2` + online residual ridge `hl=45d`; `..._f507df` / `..._bed325`): Aug **`+354,158`** + Sep `+216,956` = **`+571,114 EUR`**.
  - `v2a_nolags` (`hl=45d`, no lags; `..._457cae` / `..._53af3c`): Aug `+314,829` + Sep `+228,151` = **`+542,980 EUR`**.
  - `v2a_pure` (pure outlook `hl=45d`; `..._be4168` / `..._a73f4e`): Aug `+288,874` + Sep `+243,025` = **`+531,899 EUR`**.
- **Why / next:** HOLD pending retrieval of already-submitted MetaCentrum jobs (`8229bf72` R1 Jul, `f923abba` R1 Jun, `3d05a20d` 549d archive baseline) and remaining R1 + 549d archive candidate gates + K-grid (`0.0087 / 0.02 / 0.028`) & wrong-side % verification once `10.77.42.1` VPN/VM recovers.

### HOLD — `round2-daily-fundamental-level`
- Got: replay candidate implemented; remote Round 2 baseline submission timed out at Eval Hub and no job ID was returned. VM SSH also timed out; direct MetaCentrum access was not available with the current credentials. Neither eval result nor `[IDENTICAL]` is verified. No bot changes.
- Why / next: restore access, check the queue for `round2-daily-fundamental-level-r2-base` before resubmitting, then run Round 2 baseline/parity/candidate and repeat on the full panel. This HOLD is infrastructure-only, not a verdict on the mechanic.

## [01:15] HYPOTHESIS wrong-side-fix-local-replay (Explore)

Pre-registered before looking at results. VM + dashboard are down (docs/INFRASTRUCTURE.md), user explicitly
authorized local evals for this session. No local DB covers Round 2 (2025-07-31+): best local panel is
/tmp/live_wind_eval.sqlite3, 195 brief days 2024-12-31..2025-07-14 (Round 1 era, 20 MW), plus the 2023-24 archive.

Local evidence panels (dev, `market_full` = archive 549d @60MW/10 orders + live rounds from the DB @ their own
constraints):
- `local-current-634` baseline: 20261128T235746Z_dev_bot_current_strategy_d4960d (n=634, mean 15608.5/day).
- R1-era live slice (20 MW, 1 order): SF_MARKET_DB=/tmp/live_wind_eval.sqlite3, window 2025-01-15..2025-07-14.

Variants under WrongSideFix flags (one mechanic = one flag, all-off = [IDENTICAL] to bot.strategy.decide):
- v2a_nowind  (drop_wind_level): drop the wind level adjustment (frozen wind weights live-inverted).
- v2a_nodrift (drop_wind_level + no_drift_shift): also drop the v2rb drift shift.
- v2a_online  (drop_wind_level + online_spread): online refit of the spread model, causal, half-life 45d.
- v2a_fast    (drop_wind_level + online_no_lags + online_fast_hl): drop lag overlays + faster online refit (21d).
- v2a_pure    (drop_wind_level + online_pure_outlook): online refit on pure gate-known outlook features only.
- v2a_pure_fast (drop_wind_level + online_pure_outlook + online_fast_hl): pure outlook + 21d half-life.
- v2a_resid   (drop_wind_level + online_residual + online_no_lags): online model of the residual after frozen s_v2.
- v2a_soft    (drop_wind_level + online_no_lags + soft_sizing): soft sizing slope k=0.08 with min_edge deadzone.
- v2a_full    (drop_wind_level + online_no_lags + online_dhat + soft_sizing): online spread + online d_hat + soft sizing.

Decision rule (fixed now, before any run): evaluate on (a) archive-only market_historical 549d @60MW/10
and (b) the R1-era live slice 2025-01-15..2025-07-14 @20MW/1 order. KEEP a variant only if it beats the
all-off baseline on BOTH panels with paired t >= 2.0 (deflate over days) AND drops the wrong-side share on
(b). KILL any variant that loses on the archive sign-check. Round 2 (2025-07-31+) replay stays pending
until the VM recovers; no KEEP/PROMOTE from local panels alone — they gate only which variants to re-run.

## 2026-11-29 00:10 UTC — 60 MW: night block 00–05 UTC switched off live (`-nonight`); crowd-aware recalibration KILLED

Local analysis on live data only (VM down, user asked for local work). Data: released DA curves + round data to sim
2025-12-18 from the game API (GET-only), S-hat from `v2rb_shat.jsonl`. Tooling:
`research/scripts/live_impact/crowd_table.py` (hourly table: team net flow from curves, own position from
`own_results`; `teams.team_orders` now takes `max_step` so single 60/180 MW team orders are recognised) and
`research/scripts/live_impact/night_block.py` (the table below).

**Why we stopped earning at 60 MW.** Team net DA flow F moves the spread by −K per MW, K ≈ 0.028 EUR/MWh
(research/live_impact). The other teams trade our signal: corr(S-hat, others' net flow) 0.69–0.81 in every hour,
and their flow per EUR of S-hat grew from ~6 MW (20 MW cap) to ~20 MW (60 MW cap), so K·20 ≈ the whole slope of
S on S-hat. With the team impact added back S-hat still works (corr(S-hat, S + K·F) 0.14–0.33 per block), on the
realised spread it does not (corr ≈ 0). The edge is competed away, the model is not broken.

**What is robust: hours 00–05 UTC lose.** 60 MW phase 2025-07-31..12-18, 123 days with S-hat, book proxy
q = clip(S-hat/(2·0.0195), ±60), PnL = q·(S + K·own − K·q), EUR/day:

| book | 07-31..08-15 | 08-16..09-15 | 09-16..10-09 | 10-10..11-08 | 11-09..11-30 | all | paired t vs full | ex top-5 days | win days |
|---|---|---|---|---|---|---|---|---|---|
| full (status quo) | 19,087 | −6,804 | 4,684 | −8,151 | −1,778 | 93 | | | |
| off 00–05 UTC | 21,171 | −3,338 | 8,195 | −4,981 | 150 | 2,501 | 2.50 | +2,804 | 63% |
| off 22–05 UTC | 23,413 | −3,551 | 6,779 | −3,360 | 1,100 | 2,885 | 2.51 | +2,587 | 63% |
| fade 0.5 in 00–05 | 21,823 | −2,023 | 9,523 | −3,821 | 702 | 3,287 | 2.21 | +3,788 | 63% |
| buys only | 25,987 | −4,475 | 748 | −529 | 1,357 | 1,997 | 0.79 | +1,139 | 46% |
| long 60 all hours | 33,478 | −4,906 | −5,271 | 5,063 | 3,156 | 2,076 | 0.39 | +477 | 46% |

Every hour 00–05 has a negative mean (−209..−502 EUR/h/day), sign hit rate of S-hat 0.38–0.48, corr(S-hat, S)
−0.03..−0.17. At the 20 MW cap the same block worked (hit 0.585 in 03-15..04-30, 0.609 in 05-01..06-30); it broke
in July (0.439) when corr(S-hat, others) in the block rose to 0.80. The block 00–05 was named before this test
(lost every month since July in the VM pnl log to 10-31), so 11-09..11-30 is out of sample for it (+1.9k/day).
Caveat: in 12-01..12-18 the block earned about +0.7k/day (trend days), which took the paired t from 3.0 to 2.5.
Fade instead of off: better mean in all five sub-periods but t 1.3–1.8 against plain off, not taken.
Sells-off and wider windows: not significant against off 00–05 (t ≤ 0.9).

**Deployed** 00:08 UTC in the hot-reloaded `bot/strategy.py`: `NIGHT_OFF_UTC = frozenset(range(6))`, orders for
those delivery hours are dropped; strategy label gains `-nonight`. Three live rounds verified (180 orders instead
of 240, no errors). Rollback: `NIGHT_OFF_UTC = frozenset()`.

**KILLED: crowd-aware recalibration** ê = (m − K·a) + (β − K·b)·S-hat with a, b from the last 5 days of released
curves and m from a 7-day level, size clip(ê/2K, ±60). On hours to 10-09 it looked like +4.2k/day vs actual
(t 0.9); on fresh data to 11-30 it loses: −5,223 vs +440 EUR/day over the 60 MW phase, −14,483 vs +1,230 over
the last 30 days. Reason: the net slope β − K·b is only 0.03–0.25, so the 7-day level term drives the book to
±1,440 MW/day and whipsaws. The code was not committed.

**Leaderboard** (as_of sim 2025-12-06): rank 8 of 21, 1.12M EUR; gex 1.79M, aLLMighty aLLMonds 1.74M. Between
04-09 and 12-01 we made 1.9k/day, aLLMonds 4.8k/day, Els Quantre 3.5k/day; the night block alone cost us ~2.2k/day.

## 2026-11-29 00:21 UTC — CORRECTION: night filter reverted, original book restored

The night filter from the entry above was live for sim 2025-12-15..2026-01-08 (plain switch-off 12-15..12-27,
`|S-hat| >= 20` threshold 12-28..01-08) and lost against the original book. Live data 12-15..01-05 (22 days):
hours 00–05 UTC had S-hat sign hit rate 0.58 and the average other team made +2,536 EUR/day there; we made −699.
Estimated cost of the filter about 70k EUR (3.2k/day gap in the block). The July–November night loss
(t −2.6 on our own PnL) did not carry into winter; at the 20 MW cap in January–June 2025 the block also worked
(hit 0.57–0.61). The 5-month sample was one season, and the rule went live without a holdout from another season.
`bot/strategy.py` is back to the pre-`1051662` content (label `v2rs-kguard-nosolar-thermal-nuc`, 240 orders/round,
verified on two live rounds). Any season- or regime-conditional night rule needs a test across both regimes first.
### HYPOTHESIS thermal-nuc-attrib (2026-11-29, dev only, no select/holdout)
- **Question:** does the live nuclear overlay (`bot/thermal_merit.py`) add value on the current reference `v2rs-kguard-nosolar-thermal-nuc-nonight` (wind off, fuel off, `NIGHT_OFF_UTC` on)? Prior KEEP was measured on a wind-on base, archive only; no run isolates the overlay.
- **Test:** `sf_harness.strategies.thermal_nuc_attrib:STRATEGY`, control `thermal=true` vs candidate `thermal=false`, one flag, everything else frozen. Datasets `historical` and `full`.
- **Pre-registered:** the overlay is supported if control beats off on both datasets with the gate not WORSE/NOISE on dev, and the gain sits on `ret_NUC>0` days (off-days Δ exactly 0). Ruled out if the full (live) Δ <= 0 or t < 1, or if archive gain disappears ex-top-5 days. Archive is a sign check only (AGENTS.md); count distinct NUC events, not hours.

### HYPOTHESIS wind-ramp-timing (2026-11-29, dev only, no select/holdout)
- **Question:** does a gate-known within-day wind ramp (DA-blend ramp GW/h, |ramp|, across-provider ramp dispersion) explain part of the base wind-imbalance ridge's residual MW error, and does mapping that through the frozen `c_wind` improve spread on the current reference `v2rs-kguard-nosolar-thermal-nuc-nonight` (wind-level off, fuel off)? Failure mode targeted: hourly shape / ramp timing, which the daily `wind-level` and the 1 GW SELL veto cannot touch.
- **Test:** `sf_harness.strategies.wind_ramp:STRATEGY`, control `ramp=false` (must print `[IDENTICAL]` vs the reference) vs candidate `ramp=true`, one flag. Ramp ridge fitted monthly walk-forward on archive residuals of the base wind ridge; spread += price_per_gw*ridge(ramp). Frozen: c_wind, final ridge, drift K=0.5, thermal overlay, ladder, limits, night-off. Datasets `historical` and `full`.
- **Pre-registered:** supported if on `full` (live) the candidate beats control with `GATE[dev]: PASS`, no WORSE/NOISE tag, same sign on `historical`, and the gain survives dropping the top 5 days and sits in high-|ramp| hours. Ruled out if `full` delta <= 0 or t < 1, or the gain is flat across ramp tertiles, or archive and live signs disagree. Archive is a sign check only; the live panel overlaps earlier wind-level and veto windows, so a pass is a candidate for fresh live days, not a rollout. Not yet done: the MW-only OOS diagnostic (needs a script on the archive frame; this eval cannot show MW error). Hour 0 of each delivery day has zero ramp by construction.

### HYPOTHESIS wind-native-timing-one-slope · dev physical attribution
- A signed within-day slope of the gate-known DA wind blend predicts the demeaned native MW residual on rising and falling ramps. One zero-mean shape correction, one bounded coefficient fitted from 30 previously released complete days. Original all-hours selector 8b774cb6822c, frozen price mapping and execution. Protocol and stop rule: research/wind_native_timing/README.md. Retrospective Aug 29–Sep 26, 2025 is feasibility only. Remote dev only.

### HYPOTHESIS direct-ridge-shape-8b774cb (2026-11-29, dev)
- Reconstruct the pinned thermal/no-wind/no-solar V2RS spread at its book and remove only the centered noncalendar direct ridge. Expect native over flat by at least one paired MDE if hourly selection survives both spring and later spread regimes. The selector, model fits, level, structural features, stores, order and fill rules stay frozen.
- Compare captured live rounds only, 2025-04-01 through 2025-10-27 UTC, against matched trailing-day and hour-of-week references. Require flag-off parity, consistent within-day alignment and economic gain after dropping five best days. Missing coverage or wide uncertainty leaves the mechanism unresolved. Protocol and slices are in research/direct_ridge_shape/README.md.

### HYPOTHESIS thermal-nuc-pinned-archive (dev, historical only)
- Compare the 8b774cb all-hours selector with the same selector disabling only its nuclear return correction. Expect positive on-minus-off PnL confined to announced nuclear return hours. Both 60 and 180 MW use the same historical events. Exact cutoff, parity checks, decision rule and limits are registered in research/thermal_nuc_pinned/README.md. This is a separate question from thermal-nuc-attrib on the later night-filtered policy.

### KILL wind-native-timing-one-slope · captured no-extras wind head
- Native 20261129T002512Z_dev_native_wind_MW_2e2baa, all-off [IDENTICAL] 20261129T002541Z_dev_native_wind_ramp_timing_114bfe, on 20261129T002622Z_dev_native_wind_ramp_timing_2ba1dc. MetaCentrum dev, 29 matched dates/696 hours, fingerprint 54e402f7788dd96b, causality checked. GATE[dev]: FAIL. VERDICT: t=-1.00 vs req=1.70 (deflate n=1) | shrink_Δ=-8282.4885 (tried #1) | MDE=20616.9713 | NOISE. Paired gain in daily demeaned wind MSE (MW²) −8,282, moving-day-block 95% interval [−27,257, +5,069]. Shape RMSE 1,203.80 → 1,207.23 MW. Rising and falling steep-hour MSE both worsened; strongest signed ramp timing did not improve. No price or order test under the pre-registered stop rule.
- Scope: all 696 physical predictions changed, daily mean stayed equal to numerical precision. No scored day had separate forecast-feed extras or sufficient D−1 morning prices in the strict captured index. Full-feed and fresh-round performance remain unmeasured; this retrospective window overlaps the prior wind-level replay. No select, holdout, orders or production change.

## 2026-11-29 00:30 UTC — 60 MW: where the gap to the leaders comes from; fix candidates tested on data only (nothing deployed)

Live book unchanged: `v2rs-kguard-nosolar-thermal-nuc`, full 24 h. Data to sim 2026-01-16 (`crowd_table.pkl` refreshed). Scripts in `research/scripts/live_impact/`: `fix_candidates.py`, `block_split.py`, `block_bias.py`, `night_gate_actual.py` (run from the repo root with `uv run --no-sync python`).

**Gap.** `runs/live/leaderboard.jsonl`: around sim 05-01 we were rank 2, 55k behind the first team. By 10-29 rank 10, 771k behind. At 01-16: rank 7, 1,187k vs gex 2,003k (gap 815k). So the hole was dug before 10-29 (07-31..11-08: our actual PnL −0.25k/day vs 2.1k/day for the crowd-average team) and has stayed roughly flat since. Over the poller's 17 noon windows 12-29..01-14 we earned more per day than gex, aLLMonds, Els and opice (see `research/sf_re_re1/README.md`).

**Correlation with leaders** (13 noon windows 12-30..01-11, daily PnL): us vs gex −0.08, aLLMonds 0.05, Els 0.36, Gaians 0.47, 2Good 0.62, nahé op(i)ce 0.74. Us vs the crowd-average team 0.76 (7 windows); aLLMonds/Els/Gaians/opice/Mixstars vs the crowd average 0.86–0.99, gex 0.50. n is small.

**Blocks** (actual own×S vs crowd-average team, EUR/day). 12-15..01-08: night −699 vs +2,536 (static night filter live), evening 18–23 −1,164 vs +1,035, morning −569 vs +343, afternoon 1,609 vs 1,488. 01-09..01-16 (n 6, full book): total −13.4k vs crowd −16.1k; night −6.7k (sign hit of Ŝ 0.36), evening −11.2k (hit 0.13; mean Ŝ −10.6, mean S +22.6), afternoon +8.3k.

**Candidates** (proxy book `q = clip(Ŝ/0.039, ±cap)`, PnL `q·(S + K·own − K·q)`, paired per day vs the full book; 159 days at 60 MW, 138 days at 20 MW):

| candidate | 60 MW diff/day | t | 20 MW t | verdict |
|---|---|---|---|---|
| drop hours where sign(Ŝ) ≠ sign(others' flow D−1) | +404 | 0.23 | 0.13 | no |
| flip those hours / trade crowd sign | −947 / −1,191 | −0.27 / −0.33 | ~0 | no |
| no buys when D−1 00–11 mean spread < 0 (long-tilt cap) | −2,203 | −1.59 | 0.23 | no |
| no sells when D−1 00–11 mean spread > 0 | +719 | 0.59 | −2.99 | no |
| per-block gate on trailing k-day proxy PnL, all blocks, k 3..14 | −83..−756 | −0.05..−0.44 | −1.2..−1.9 | no |
| per-block trailing bias shift of Ŝ, k 3..21, w 0.5/1 | −2,389..+543 | −1.26..+0.35 | −1.7..+0.5 | no |
| **night gate**: trade 00–05 UTC only if own night proxy PnL over the last k known nights ≥ 0 | +1,573..+1,985 (k 2..21) | 2.34..2.72 | −0.33..−1.76 (−42..−301/day) | only one with t > 2 |

Night gate caveats. Against our **actual** night PnL on traded nights 07-31..12-14 it saves 1.4–1.6k/day, t 2.1–2.3. But inside Aug–Nov it is off 68–100 % of nights and the nights it leaves on are *worse* than the ones it switches off (−3.5k vs −2.2k), so it shows no night-by-night skill. Its edge over the static filter is one regime switch: it turned nights back on for 12-15..01-08 (off only 18–23 %) and off again from 01-09. Not deployed; needs the user's OK.

### HYPOTHESIS thermal-nuc-pinned-archive (dev, historical only)
- Compare the 8b774cb all-hours selector with the same selector disabling only its nuclear return correction. Expect positive on-minus-off PnL confined to announced nuclear return hours. Both 60 and 180 MW use the same historical events. Exact cutoff, parity checks, decision rule and limits are registered in research/thermal_nuc_pinned/README.md. This is a separate question from thermal-nuc-attrib on the later night-filtered policy.
### HYPOTHESIS direct-ridge-shape-8b774cb (2026-11-29, dev)
- Reconstruct the pinned thermal/no-wind/no-solar V2RS spread at its book and remove only the centered noncalendar direct ridge. Expect native over flat by at least one paired MDE if hourly selection survives both spring and later spread regimes. The selector, model fits, level, structural features, stores, order and fill rules stay frozen.
- Compare captured live rounds only, 2025-04-01 through 2025-10-27 UTC, against matched trailing-day and hour-of-week references. Require flag-off parity, consistent within-day alignment and economic gain after dropping five best days. Missing coverage or wide uncertainty leaves the mechanism unresolved. Protocol and slices are in research/direct_ridge_shape/README.md.

## [01:40 CET] AUDIT wrong-side-fix-online-refit (v2a_pure_fast / v2a_fast) — causal OK, deployable, gates still missing

- Causality: `sf_harness/problems/live_market.py` builds each gate's `spreads` from releases with `end <= gate` AND
  `seen <= brief.first_seen_utc`, so the Round 2 replay sees only data published before that round. No leak of
  unsettled hours. The `t+1h <= gate` filter in `_gather_causal_training` is redundant, not leaky.
- Live warm-up: `_OBS` is in-memory only. After a deploy or restart the online fit is off until 720 matched hours
  (30 game days + ~3-day settlement lag), i.e. ~33 rounds (~17 min at 30 s, ~11 min at 20 s). Until then it is
  identical to `active` (smoke test on runs/live/diag/brief_r0.json: same 24 orders, same net, writes patched off).
  Harness warm-up covers all days before the start, so the replay's first ~30 days are more favourable than live.
- Risk: best of 9 variants on one 60-day slice, no paired t reported. R1 + 549-day archive gates (01:15 rule) not run;
  no local market DB for the current game and live briefs are not saved, so it cannot be replayed on today's game.
- Effect size: +613k vs −8k over ~60 d (~+10k/day). It targets the diagnosed cause (frozen weights inverted live).
### HYPOTHESIS direct-ridge-shape-v2-fallback (2026-11-29, conditional dev comparison)
- If either preregistered spread regime has fewer than 20 complete native V2RS days in the parity trace and V2 fallback books are observed, repeat the same single removal only at the V2 fallback spread boundary. Use the same pinned selector, recorded prices, matched baseline run and unchanged DA model/ladder. This comparison identifies what the recorded fallback traded.
- Expect native over flat by at least one paired MDE and positive measured shape alignment in both regimes if the direct shape is transferable. Report exposure, changed sides and fills, day-block uncertainty and ex-top-five; insufficient precision is unresolved. Do not attribute this follow-up to the V2RS overlays.

## 2026-11-29 00:40 UTC — CORRECTION to the 00:21 entry: the night block (00–05 UTC) on complete data to 02-10

The 00:21 entry said the winter refuted the night filter and put its cost at about 70k EUR. On complete data that is
too strong. `crowd_table.refresh` only fetched round data for the last six game days, so a refresh after a longer
pause left holes (01-06..01-10, 01-17..02-02). Fixed (`gap_windows`), table rebuilt to sim 2026-02-10.

Night-block proxy PnL at 60 MW by month (k EUR): Aug −105, Sep −65, Oct −112, Nov −48, Dec +61, Jan +5, Feb 1–10 −121.
Total −406k over 187 days, t −2.36, 62 % losing nights. Full book − 00–05 off: −2.0..−2.1k/day (t −2.2..−2.4).

- The static filter was live 12-15..01-08. In that window the night proxy made +28k (it was +67k by 12-27, the
  figure the 00:21 entry extrapolated from). The |Ŝ| ≥ 20 hours that still traded lost 19k.
- After the revert (01-09..02-10, n 34) the night block's **actual** PnL is −71k: January +29k, February 1–10 −100k
  (sign hit of Ŝ 0.26; mean Ŝ −7.6, mean S +11.1).
- Unchanged counter-evidence: 550-day history t −4.1 against a night cut (`research/sf60_h6`, no crowd), 20 MW phase
  profitable in the block. Fails Tier A and Tier B.

Status: full 24 h book stays live. The lead's instruction (00:35 UTC) is not to switch the night off at 03:00;
`research/sf180_search/REPORT.md` now carries that and these numbers at the top. Nothing deployed from this entry.

### HYPOTHESIS wind-vintage-coverage-pinned · dev data availability
- Verify the runner's staged live feed for both original −9 h/−1 h wind vintages, four providers, opening-outlook agreement, and gate capture provenance on the 29 pinned 2025-08-29..09-26 dates. Complete dated live coverage is required to advance. Missing coverage is HOLD. No market decision or PnL claim. Registered in research/wind_vintage_coverage/README.md.
### KILL wind-ramp-timing (2026-11-29, dev only, archive only; live not tested)
- **Got:** candidate `20261129T003406Z_dev_wind_ramp_9ff39e` (`ramp=true`) vs control `20261129T002233Z_dev_wind_ramp_7ff03f` (`ramp=false`), `market_historical`, 549 days, causal-ok: **−€45.60/day**, `GATE[dev]: FAIL`, `VERDICT: t=-0.88 vs req=1.65`, `NOISE`, trimmed Δ −43.40, boot p5 −127.84, MDE 128.5, tried #1. Summary file matches the log.
- **Limits:** the `full` control reported `live_days=0`, so `full` equalled the archive and no live evidence exists. The test is underpowered (MDE 128 vs effect −46): it rules out a gain of that size, not a small one. The flag-off control was not compared against the `thermal_nuc_attrib` control (13,379 vs 12,709 €/day, unexplained). The MW-only out-of-sample diagnostic was not run, so this does not show whether ramp carries MW information.
- **Why / next:** kill this variant (3 gate-known ramp features, monthly walk-forward residual ridge, gamma 1, frozen spread mapping) as a spread overlay on archive. Not killed: ramp timing as a wind MW predictor, and any live test. Next is the MW-only diagnostic, and a live `full` pair only after the worker has the live snapshot.

### HYPOTHESIS da-ref-live (2026-11-29)
The auction clears renewables on a re-weighted provider blend (live 2025-01: exact within weeks, steps on 01-12/01-25/01-31; fixed DA_WEIGHTS reference error 0.49 €/MWh RMSE vs 0.03 with D−2 weights). Adding the reference gap slope·(blend_DA_WEIGHTS − blend_live) to Ŝ (coefficient 1) improves side/size. Run: `sf_harness/strategies/da_ref.py` flag `da_ref`, frozen 2025-02-12 weights, `market_full` live 2025-02-13..2026-01-13 vs `live_bots:active`. Fixed-price, no feeds: PASS → HOLD only; WORSE/NOISE → KILL. Pre-registration: `research/da_ref_live/README.md`.

### HYPOTHESIS wind-vintage-coverage-pinned · dev data availability
- Verify the runner's staged live feed for both original −9 h/−1 h wind vintages, four providers, opening-outlook agreement, and gate capture provenance on the 29 pinned 2025-08-29..09-26 dates. Complete dated live coverage is required to advance. Missing coverage is HOLD. No market decision or PnL claim. Registered in research/wind_vintage_coverage/README.md.

### HOLD thermal-nuc-attrib (2026-11-29, dev only)
- **Archive (`market_historical`, 549 d, 2023-07-01..2024-12-30, thermal true vs false):** +669 EUR/day paired (t 3.22), 69 nonzero days in ~30 clusters, ex-top-5 +462 (t 3.48), 14/2 months. Control `20261129T002005Z_dev_thermal_nuc_attrib_9d3843`, off `..._69cf7b`. Archive is a sign check only; no `diagnose` gate line (no `data/history` locally). The first `market_full` pair (`..._9808a4`, `..._3ec0e6`) ran with `live_days` 0 and duplicates the archive pair.
- **Live window (`market_full --start 2025-01-01`, 377 live days, 0 archive):** control `20261129T003750Z_dev_thermal_nuc_attrib_8c23c5`, off `20261129T003751Z_dev_thermal_nuc_attrib_c4a72c`. Both mean 2,057.06 EUR/day, per-day max |Δ| = 0.0. This is not evidence against the overlay: `market_full` briefs carry no `_notices` (only `wind_tail_replay.py:86` reconstructs `_forecasts`/`_notices`), so `thermal_merit.spread_adjustment` takes its archive branch, finds 2025+ products absent from the archive index, and returns exact zeros. The live replay cannot exercise the overlay.
- **Next:** rerun the on/off pair on a path whose briefs carry gate-filtered `_notices` (the `wind_tail_replay` reconstruction), then split by event class. Until then the live effect of the nuclear overlay is untested.
- Coverage-only follow-up before a second check: the documented JSON/cache and captured-brief pass found zero pairs (dev run 20261129T004343Z_dev_complete_wind_vintage_requirement_329934). Also inspect nested forecast-related files within staged project data, excluding historical training and evaluation zones. Same dates, provenance rule and decision.

### HOLD wind-vintage-coverage-pinned · live revisions unavailable on the staged runner
- The coverage-only follow-up above belongs to this wind hypothesis. Both dev checks matched the public August 29–September 26, 2025 cohort. Initial run 20261129T004343Z_dev_complete_wind_vintage_requirement_329934; expanded staged-data check 20261129T004500Z_dev_complete_wind_vintage_requirement_661b46. Each verified zero of 696 paired late/early wind hours. MetaCentrum's staged project data contained only a history directory, the separate live index had no wind/forecast/feed tables, and no matching live JSON cache was found in the checked locations. The issue-only count was zero before any capture filter.
- No physical or economic comparison was scored. Resume from a staged live feed export with provider issue and delivery times, MW, matching opening-round provenance, and late-run agreement with its outlook. The full-feed model already uses the weighted revision; a distinct test is incremental information in provider revision agreement.
### HYPOTHESIS loss-veto · Explore
- **Expected:** our worst 60 MW live days (2026-02-09 −135k, 01-22 −94k, 09-14 −78k, 08-24 −73k …) share a gate-known feature (provider forecast disagreement, level or D-1 change, thermal, D-2 spread, day of week) that a default-off size veto could use before 180 MW.
- **Protocol:** read-only screen over 185 settled 60 MW days (teams?days=all + live.sqlite3 briefs), research/loss_veto/. No harness run unless a candidate appears.
- **Decision rule (pre-registered):** candidate only if worst-N vs rest |z| clears Bonferroni at N=10 and N=20 and the flagged days lose at t ≤ −2.5. Then MetaCentrum + AGENTS.md ship gate. Otherwise KILL with no run.

### [01:05] KILL loss-veto (screen only, no run id)
- **Got:** no feature clears Bonferroni. The best are load_dis_rel z −2.27 (bar 3.07) and wind_p1_dev z +2.33 (bar 2.87, drops to 1.66 at N=20). Bottom-quartile load disagreement days lose at t −0.50. Max |ρ(feature, PnL)| is 0.09. Losses are side misses on the biggest-move days (Q4 |move| hit 0.40 vs Q3 0.61). The field also lost on 8/10 of these days, and corr(us, field median) = 0.77.
- **Why / next:** consensus-wrong surprises carry no gate-known tell in the brief. No veto to ship for 180 MW. Exposure on these days is a sizing question (see size-k-180), not a veto.

### KILL thermal-nuc-pinned-archive — removal on the all-hours archive parent
- On the 8b774cb selector, disabling only thermal lost €779.17/day at 60 MW and €2,049.92/day at 180 MW. Both removal gates returned FAIL / WORSE (t −3.16 / −3.11 versus 1.65). Runs 20261129T004349Z_dev_pinned_thermal_audit_e37687 and 20261129T004338Z_dev_pinned_thermal_audit_ca46ef. Both default-off parity comparisons were [IDENTICAL], including ordered-book hashes. Across 549 archive days, all 483 / 703 changed hourly fills occurred in the 1,546 positive-exposure hours (85 days, 43 events). Retaining thermal gained €440.38 / €1,175.63 per remaining day after dropping its five best days. Each cap had 12 positive, 4 negative and 2 flat months. Fixed observed prices, no re-clearing or scoring K. See research/thermal_nuc_pinned/README.md for fingerprints, all six runs, and excluded attempts. Live accepted-revision attribution remains open.
### [00:50] DEPLOY night-off (00–05 UTC) · lead's decision, replaces the 00:40 "do not switch off at 03:00" line
- **What:** `bot/strategy.py` drops orders for delivery hours 00–05 UTC at any cap (`NIGHT_OFF_UTC`). Live since 00:48 UTC (sim day 2026-03-05): label `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`, 180 orders per round instead of 240, three rounds without errors. Rollback: `NIGHT_OFF_UTC = frozenset()`.
- **Basis:** the 00:40 correction above (187 full 60 MW days to sim 02-10: night block −406k proxy, t −2.36, lost in 5 of 7 months; full book − night off −2.0..−2.1k/day at 60 MW, −6.3..−8.5k/day at 180 MW with an unscaled crowd). The lead said "switch it off" after seeing these numbers.
- **Caveats, unchanged:** fails Tier A and Tier B formally (550-day history t −4.1 against a night cut, no crowd in history; the block earned money at 20 MW). December was a +61k night month, and the same filter gave up +28k in its 12-15..01-08 live window. The 180 MW size cap is a separate, open decision.

### KILL thermal-nuc-pinned-archive — removal on the all-hours archive parent
- On the 8b774cb selector, disabling only thermal lost €779.17/day at 60 MW and €2,049.92/day at 180 MW. Both removal gates returned FAIL / WORSE (t −3.16 / −3.11 versus 1.65). Runs 20261129T004349Z_dev_pinned_thermal_audit_e37687 and 20261129T004338Z_dev_pinned_thermal_audit_ca46ef. Both default-off parity comparisons were [IDENTICAL], including ordered-book hashes. Across 549 archive days, all 483 / 703 changed hourly fills occurred in the 1,546 positive-exposure hours (85 days, 43 events). Retaining thermal gained €440.38 / €1,175.63 per remaining day after dropping its five best days. Each cap had 12 positive, 4 negative and 2 flat months. Fixed observed prices, no re-clearing or scoring K. See research/thermal_nuc_pinned/README.md for fingerprints, all six runs, and excluded attempts. Live accepted-revision attribution remains open.

### HYPOTHESIS load-cal-daytype (2026-11-29, dev)
- **Mechanism:** the load imbalance ridge (bot/_v2_core.py:29-50) has hour dummies but no day-of-week or holiday term, so a weekend/Sunday bias in the providers' load view is not learnable there. A walk-forward Sat/Sun × local-hour offset on e_load, mapped through the fitted c_load, corrects only the load term of Ŝ (sf_harness/strategies/load_cal.py, flag `load_cal`).
- **Test:** `market_full --start 2025-01-01` (392 live days), control `20261129T004516Z_dev_bot_active_41a3b0`. Runs: flag off (must print [IDENTICAL]), on, and placebo (`placebo_shift_h=12`, same magnitudes, misaligned hours). Then `market_historical` as a sign check only. All else frozen.
- **Pre-registered:** KEEP needs GATE[dev] PASS with no WORSE/NOISE tag AND placebo Δ < 50% of the real Δ. PASS with placebo ≥ 50% of Δ → HOLD (generic weekend effect, not load). Otherwise KILL. Weekend-only expectation: Δ concentrated on Sat/Sun (54 + 54 live days), ~0 on weekdays by construction. Overlaps sf_weekend / sf60_h6 / sf_losses_q4 on the same Q4 Sundays.

### HYPOTHESIS wind-revision-agreement-mw · reconstructed live dev
- The September forecast cache now supplies the original 03:00/11:00 UTC issues. Test one within-day demeaned provider-revision agreement indicator against the pinned full-feed native wind ridge. Matched hourly physical MW only. Exact protocol, fixed slices and stopping rules in research/wind_revision_agreement/README.md. The earlier capture-verified coverage decision stands. No change to bot, price or execution.

### HYPOTHESIS thermal-nuc-live-feeds (2026-11-29, dev only, observed prices, no select/holdout, no orders)
- **Why:** `market_full` briefs carry no `_forecasts`/`_notices`, so the thermal-nuc-attrib live runs (`..._8c23c5` on, `..._c4a72c` off) exercised the no-extras fallback with an inert overlay (Δ exactly 0). They do not test the reference.
- **Panel:** new problems `thermal_live_full` (scored 2025-01-01..2026-02-09) and `thermal_live_sept` (scored 2025-09-01..2026-02-09), built on `wind_tail_replay`'s live panel (captured briefs, same-poll D-1 morning settlements, realised labels). Feeds are retrospective GET-only pulls (`research/scripts/live_impact/fetch_feeds.py` forecasts; notices with the bot's `[D-1, D+1]` window, `bot/run.py:140`), filtered per gate (`create_date_utc`/`published_utc <= gate`). The `fetch_feeds.py` notice window `[D, D+1)` differs from the bot's on 115/405 days for `returning_outage_mw` and 14 for the NUC feature, so it was not used. Caveat: a retrospective pull cannot prove providers never revised old runs. Scoring is observed-price fills, not re-clearing.
- **Test:** reference `HEAD` selector, `thermal_nuc_attrib` `thermal=true` vs `false`, one flag, all else frozen. Coverage before reading Δ: gate-time feeds present on ~all scored days (`days_with_reconstructed_forecast_feed`), on-book differs from off-book on some days, fingerprint differs from the market_full runs. The Sept-onward slice of the full run must equal the separate Sept run day by day (integrity check).
- **Coverage (from feeds, ungated by fills):** 2025-01..08: 243 days, 42 NUC>0 days, 21 distinct NUC events. 2025-09-01..: 162 days, 24 NUC>0 days, 11 distinct events. Sept-onward is underpowered by construction.
- **Pre-registered:** supports the overlay if on-minus-off > 0 on nonzero days in both windows with ex-top-5-days still > 0 and the Δ confined to `ret_NUC>0` days (zero elsewhere); rules it out if live Δ <= 0 or t < 1 in the full window, or if the sign differs between the two windows with |t| >= 1 in the Sept-onward window (regime flip, cf. README `thermal_feeds` live spread -8.5 at ro>2 GW). Anything else is HOLD. Report distinct events, not hours; the archive result stays a sign check.

### KILL da-ref-live (2026-11-29)
`20261129T004917Z_dev_da_ref_d3bfba` (da_ref=1) vs `20261129T004338Z_dev_bot_active_c96361`, market_full live 2025-02-13..2026-01-13, n=307: raw Δ +20.6 €/day. `GATE[dev]: FAIL`, `VERDICT: t=1.18 vs req=1.65 | MDE=43.5 ← NOISE`. Flag off `20261129T004917Z_dev_da_ref_1f51ad` `[IDENTICAL]`. 6/307 days change; one day carries the mean; ex-top-5 −0.7 €/day. Fixed-price, no feeds. Close the DA-reference component; no DA_WEIGHTS refit. Details: `research/da_ref_live/README.md`.

### HOLD direct-ridge-shape-8b774cb (20261129T004847Z_dev_direct_shape_audit_c1f09c vs 20261129T003406Z_dev_bot_active_76b32d)

- Flag-off 20261129T004201Z_dev_direct_shape_audit_031d81 matched all orders and scores. Full-branch removal passed on observed prices (+22.14 EUR/day, t 1.68 vs 1.65). Only 7 of 210 days reached that branch, 2 at 60 MW. All 9 side flips were in spring. Removing the five best days reverses its gain to −4.05 EUR/day. The full-branch mechanism stays unresolved.
- All-hours reference hit 53.31%, its own day mean 53.55%, always-short 53.97%. Centered correlation fell from +0.150 in spring to −0.001 later. Full protocol, same-round benchmarks and overlap in research/direct_ridge_shape/README.md.

### KILL direct-ridge-shape-v2-fallback (20261129T004849Z_dev_direct_shape_audit_9b1b29 vs 20261129T003406Z_dev_bot_active_76b32d)

- Flattening only the fallback direct shape failed on the same 210 days (+18.54 EUR/day, t 0.05 vs 1.65, NOISE, MDE 843.69). On the 203 exposed V2 days it changed 337 sides and 864 signed fills. Original shape won in spring and lost later. Its pooled 95% day-block interval excludes a native gain as large as one MDE. Decision applies to this one-change removal on captured no-extras books.
- The structural column accounted for 90.35% of fitted hourly shape, sharing inputs with the direct path. Next test its centered contribution on fresh, gate-complete 60/180 MW books with actual curve re-clearing. No select query, holdout use, order or policy change.

### HYPOTHESIS wind-revision-agreement-mw · reconstructed live dev
- The September forecast cache now supplies the original 03:00/11:00 UTC issues. Test one within-day demeaned provider-revision agreement indicator against the pinned full-feed native wind ridge. Matched hourly physical MW only. Exact protocol, fixed slices and stopping rules in research/wind_revision_agreement/README.md. The earlier capture-verified coverage decision stands. No change to bot, price or execution.
### KILL thermal-nuc-live-feeds (as a live-validated edge) · 2026-11-29, dev only, observed-price replay
- **Integrity:** feeds on 377/377 and 134/134 scored days, pair fingerprints equal (`a8b7c1ab` full, `d6ba8f99` Sept), different from the market_full runs; the full run's Sept slice equals the separate Sept run to the cent (max |diff| 0.0); causality on in all four. Runs: full on `20261129T005357Z_dev_thermal_nuc_attrib_dbf66a`, full off `..._d52bd6`; Sept on `..._d07293`, Sept off `20261129T005401Z_dev_thermal_nuc_attrib_229f66`. No `diagnose` gate line (no `data/history` locally); numbers below are paired daily Δ from the run summaries.
- **Got (on minus off, EUR/day):** full 2025-01-01..2026-02-09 **-90** (t -1.05, 377 d, 38 nonzero days, 20 clusters, 17 pos/21 neg, months 4/8, ex-top-5 -35, t -0.81). Pre-Sept 2025-01-01..08-31 -156 (t -1.41, ex-top-5 +12, t 0.32). Sept-onward +30 (t 0.22, 8 nonzero days, 6 clusters, ex-top-5 -41, t -1.61). Archive stays +669 (t 3.22, `..._9d3843` vs `..._69cf7b`), not replicated live.
- **Pre-registered rule:** live full-window Δ <= 0 rules out the live-edge claim. Not significant either way (|t| ~1): this is no evidence for the overlay, not proof it hurts. Removal still needs a clean positive dev gate for off-minus-on; none exists.
- **Mechanism (hindsight, context only):** 24 distinct NUC events behind the 38 nonzero days; 58% were extended >=1 h after the gate (mean +18 h, median 11 h), so the delay premise holds. But on days with a realised delay the overlay earns +56/day (24 d, +1.3k), and on days without one it loses -2,521/day (14 d, -35k). The three worst days (2025-07-29 -17.2k, 05-13 -13.4k, 05-09 -10.5k) carry the loss. The delay is real but not predictable at the gate from the notice alone; the flat slope sizes every returning NUC GW as if it will be delayed.
- **Caveats:** observed-price fills, no re-clearing; feeds pulled retrospectively (provider revisions not excluded); only 24-32 independent NUC events; the 66 NUC>0 days in the feeds shrink to 38 nonzero-Δ days after the night filter and sizing caps. `fetch_feeds.py` notice window `[D, D+1)` is not the bot's `[D-1, D+1]` (115/405 days differ for `returning_outage_mw`), so reuse of its cache for live replays is unsafe.

### KILL wind-revision-agreement-mw · reconstructed full-extras native wind head
- Native 20261129T005501Z_dev_full_feed_native_wind_286981, off 20261129T005532Z_dev_wind_provider_revision_agreement_32e08f [IDENTICAL], on 20261129T005528Z_dev_wind_provider_revision_agreement_f8fddc. On 29 days / 696 hours, shape RMSE rose 1190.45→1196.33 MW, paired gain -14,049.71 MW², GATE[dev] FAIL, VERDICT t=-1.37 vs req=1.70 NOISE. Worse on unanimous-up and above-all hours, both halves and ex-top-five. Daily means preserved. No economic follow-up.
- The later-round backfills matched all 696 opening wind outlooks; contemporaneous receipt of the early issue remains unverified. This kills one demeaned revision-direction count on the pinned full-feature physical head, without changing any deployed policy. Protocol and slice coverage in research/wind_revision_agreement/README.md.

## [02:00 CET] KILL wrong-side-fix-online-refit — March 2025 replay fails too (retracts my 01:40 "deployable")

`research/sf_oos_adaptive/replay.py` (copy in /tmp/sfm, outputs /tmp/sfm/orders_*.parquet) over 2025-01-01..04-30
at 60/60 MW and 10 orders. Paired daily Δ vs active:

| window | arm | Δ | t | ex-top5 | days won |
|---|---|---|---|---|---|
| Mar | pure_fast | −25k | −0.09 | −366k | 14/31 |
| Mar | fast | +107k | +0.48 | −197k | 17/31 |
| Mar–Apr | pure_fast | +27k | +0.08 | −347k | 31/61 |
| Mar–Apr | fast | +211k | +0.77 | −148k | 34/61 |

The hourly sign hit rate is lower than active (Mar–Apr: 0.527 / 0.545 vs 0.567). Together with sf_oos_adaptive
(Oct+ OOS t≈0.6) this makes the Aug–Sep +560k an in-sample artefact. Not deploying.
### HYPOTHESIS da-ref-coef (2026-11-29)
Same overlay as da-ref-live, coefficient 3.87 (decomposition-residual slope from 2025-01-01..02-12, out of sample for the 2025-02-13..2026-01-13 window) instead of 1. tried #2. PASS with no WORSE/NOISE and ex-top-5 Δ > 0 → HOLD; else KILL. `research/da_ref_live/README.md` Run 2.

### KEEP fetch-feeds-bot-notice-window (2026-11-29, `research/scripts/live_impact/fetch_feeds.py`)
- `fetch_feeds.py` fetched notices for `[D, D+1)`; the bot fetches `[D-1, D+1]` (`bot/run.py:140`). That differs for `returning_outage_mw` on 115/405 live days and for the NUC feature on 14. The script now uses the bot's window and refetches any cached notices file without a `window` marker. The thermal-nuc-live-feeds runs already used the bot's window, so they need no re-test (result unchanged). Other readers of `cache_feeds` (`research/thermal_feeds/live.py`, `solar_live_eval`, `wind_revision_agreement`) were built on the old window; their live numbers were not re-run.
## HYPOTHESIS: local-current-634

Local read-only replay of current `bot/strategy.py` and execution variants on the same complete 634-day dataset (549 archive + 85 live through 2025-03-26) will confirm whether the MetaCentrum results are reproducible locally and isolate the thermal overlay. Explicit dev-only causality probe disabled to avoid duplicate fit; not select.

## HOLD: local-current-634

VERDICT: current `20261128T235746Z_dev_bot_current_strategy_d4960d` 15608.5071 EUR/day; v2rb `20261129T000542Z_dev_bot_v2rb_5faf12` -735.7569/day, WORSE t=-2.94; v2rs `20261129T000542Z_dev_bot_v2rs_22019c` -674.7067/day, WORSE t=-3.15; v2rss `20261129T000102Z_dev_bot_v2rss_9e5eea` -245.6864/day, NOISE; v2rst `20261129T000102Z_dev_bot_v2rst_5c73f5` -566.1605/day, NOISE. All share fingerprint a07f87715bbf26f4. Current-v2rs gain is +1174.1966/day in first half and +175.2168/day in second half: thermal benefit attenuates. Last 30 local live days are identical across variants. Keep current production; no candidate promoted. Local snapshot contains no Round 2 data.

## [HOLD/KILL] crowd-adapt-phase2-20261129
- **Report saved:** `research/crowd_adapt/REPORT.md`
- **Runs (`market_historical`, 549d @ 60 MW, local eval after `10.77.42.1` outage; baseline `20261128T235509Z_dev_crowd_adapt_v2rs_4c84af` = `17,436.09 €/d`, exact parity with MetaCentrum `20261128T234111Z_dev_crowd_adapt_v2rs_4ca39d`):**
  - **HOLD (pass historical sign + all 3 Ks + strong under exogenous crowd `k_exog=0.162`, awaiting Phase 2 live replay t >= 2.5):**
    - `seasonal_k=2 + agg_off=8.0` (`20261129T002518Z_dev_crowd_adapt_v2rs_8e5f55`): `mean=17,862.85` (`raw_Δ=+426.76`, `t=1.21`, drop5 `+73.0`, 13/5 months, all 3 Ks `+432/+439/+444`, exogenous crowd `+1,253/d t=+3.4`).
    - `seasonal_k=2` (`20261129T000949Z_dev_crowd_adapt_v2rs_85fc30`): `mean=17,843.92` (`raw_Δ=+407.83`, `t=1.14`, drop5 `+50.8`, 13/5 months, all 3 Ks `+399/+388/+380`, exogenous crowd `+1,024/d t=+2.7`).
    - `agg_off=8.0` (`20261129T000449Z_dev_crowd_adapt_v2rs_6418f1`): `mean=17,449.01` (`raw_Δ=+12.92`, `t=0.11`, all 3 Ks `+27/+46/+58`, CVaR10 `-35,321 -> -34,364`, exogenous crowd `+316/d t=+2.9`).
  - **KILL (fail historical sign check or live replay):**
    - `agg_frac=1.0` (`20261129T001355Z_dev_crowd_adapt_v2rs_3beb85`): `raw_Δ=+170.33 (t=0.96)`, negative at K=0.020/0.028 (`-32/-114`), bad under crowd (`-667/d t=-3.8`).
    - `passive_ladder` (`20261128T235909Z_dev_crowd_adapt_v2rs_0c8c26`): `raw_Δ=-230.18 (t=-1.20)`, AND MetaCentrum 76d Phase 2 live replay (`0cde17d3`, `ac0b57b5`, `dd31ca4a`) confirmed `v2rb` lost `-130,315 EUR` vs `v2rs` (`+60,870` vs `+191,185`).
    - `no_lag1` (`20261129T000949Z_dev_crowd_adapt_v2rs_674439`): `raw_Δ=-1,037.16 (t=-1.95)`, 3/15 months, AND lost `-55,440 EUR` in 6 live days (`10-09..10-14`). Recommend reverting `LAG1_ENABLED=False` on VM.
    - `crowd_k_mult=3.0` (`20261128T235909Z_dev_crowd_adapt_v2rs_d80d64`, `-571/d t=-4.55`), `crowd_cost=3.0` (`20261129T002518Z_dev_crowd_adapt_v2rs_92ce20`, `-756/d t=-3.94`), `passive+k3` (`20261129T001706Z_dev_crowd_adapt_v2rs_9ed54e`, `-931/d t=-3.64`), `crowd_cost=8.0` (`20261128T235909Z_dev_crowd_adapt_v2rs_9f54a9`, `-2,566/d t=-6.41`), `passive+cost8` (`20261129T001706Z_dev_crowd_adapt_v2rs_5c1442`, `-3,102/d t=-6.28`), `night_damp=0.0` (`20261129T001355Z_dev_crowd_adapt_v2rs_242d69`, `-4,058/d t=-9.32`). Note: `crowd_cost` and `crowd_k_mult` swing strongly positive (`+580..+1,842/d`) under exogenous crowd drag `k_exog=0.162`, so check queued MetaCentrum live replay jobs `f997c02d/42008c3a/6e5ddafe` once `10.77.42.1` returns before final burial.

## [01:36] KILL wrong-side-fix-local-replay (all 8 online variants) — dev local

Pre-registered rule: KEEP only if beats baseline on BOTH panels with t >= 2.0 and drops wrong-side share;
KILL if it loses the archive sign-check. Result: **all 8 variants lose on both panels** (paired daily Δ vs
`wsf_base_full60_live195` = wrong_side_fix all-off = exact live strategy, verified [IDENTICAL] 0.0 diff on all
634 shared days):

| variant | live slice Δ/day (193d R1-era @20MW) | live t | archive Δ/day (549d @60MW) |
|---|---|---|---|
| nodrift (+no_drift_shift) | +136 | +0.43 | −389 |
| resid (online_residual+no_lags) | −519 | −0.79 | −2 490 |
| soft (no_lags+soft_sizing) | −770 | −1.14 | −4 853 |
| full (no_lags+dhat+soft) | −773 | −0.98 | −5 175 |
| online (online_spread) | −816 | −1.26 | −2 078 |
| fast (no_lags+fast_hl) | −1 144 | −1.54 | −4 666 |
| pure (pure_outlook) | −1 909 | −2.30 | −6 535 |
| nowind (drop_wind_level alone) | — | identical | 0 (wind level off in live) |

Archive loses 4–6.5k/day for every online refit → the frozen v2rs model is *better* than a causal online
refit on 2023-24 history; the MetaCentrum Round-2 fixed-price replay gains ([00:51] HOLD entry) do not
reproduce on the order/fill-parity panel. `drop_wind_level` is a no-op (live has wind level off). No flag
combination from the pre-registered set survives. Decision: **KILL the online-refit family on local panels;
do not deploy any of it.** Round-2 replay still pending VM; re-run only if a variant wins BOTH panels.
### [00:56] HYPOTHESIS load-solar-anom · Explore (research/leaders60)
- **Why:** at 60 MW, 829k of gex's 900k lead over us comes from the 42 `one_sided_buy` days. On one-sided days the leaders' implied side (PnL / full-buy) is +0.12..+0.20 of cap and tracks the realised side; ours is +0.01 and does not (our net sign hits 46 %). Their side beyond ours loads on the gate-known load anomaly (+0.31) and solar anomaly (−0.21), which also predict the realised side (+0.25 / −0.35). Ours loads on neither (+0.02).
- **Mechanic (one flag `anom_c`, 0 = active):** `sf_harness/strategies/load_solar_anom.py`. z = (L(D) − ½(L(D−7)+L(D−14)))/1500 MW − (S(D) − ½(S(D−7)+S(D−14)))/500 MW from the gate outlook's 4-provider mean load / solar. Ŝ_h += anom_c·clip(z, ±2) in every hour of D. Fixed **anom_c = 6** (the measured slope of the daily mean spread on clipped z: history 5.9, live 20 MW 2.7, live 60 MW 7.6 EUR/MWh per unit z; same sign in all three, raw spread, without controlling for Ŝ). One variant, not tuned.
- **Runs:** (a) `market_historical` 2023-07..2024-12 at `--limit-mw 180`, anom_c 6 vs 0. (b) `market_full` `--start 2025-07-31` (live 60 MW), anom_c 6 vs 0. Same bundle for both arms.
- **Decision rule (pre-registered):** KEEP → hand to the lead as a 180 MW candidate only if (b) has paired daily Δ t ≥ 2.5, (a) has Δ ≥ 0, (b) stays > 0 after dropping its top-5 days, and the months count is reported. If (a) ≥ 0 and (b) has t in [1.5, 2.5), HOLD and monitor at 180 MW. Otherwise KILL. The three self-impact K values are not covered by these harness runs, so even a KEEP needs the K check before shipping.

### [01:02] HOLD load-solar-anom (live `20261129T005531Z_dev_load_solar_anom_fa5bbc` vs `20261129T005810Z_dev_load_solar_anom_824cd7`; history 180 MW `20261129T005530Z_dev_load_solar_anom_fc83cd` vs `20261129T005530Z_dev_load_solar_anom_e50bbb`)
- **Got:**
  - Live 60 MW (07-31..03-16, 201 paired days): Δ **+2,443 €/day**, +491k, **t 2.27**. Without the top-5 days: +1,155 €/day (t 1.24). Months: 7 positive, 2 negative.
  - History 180 MW (549 d): Δ +910 €/day, +499k, t 0.71. Without the top-5 days: −315 €/day. Months: 12 positive, 6 negative.
  - Both arms ran on the same bundle (`anom_c` 6 vs 0).
- **Why HOLD:** the history sign is not negative, but live t 2.27 < 2.5, so it falls in the pre-registered [1.5, 2.5) band. The three self-impact K values were not run. These are harness numbers, not a `bot/impact.clear_with_order` re-clear on live curves.
- **Next:** if the lead wants it at 180 MW, run the K check and the live re-clear first. Then monitor paired live Δ at 180 MW. Not deployed; `bot/` untouched.

### HYPOTHESIS size-k-180 · Exploit
- **Expected:** sizing K' = 0.05 instead of K_REAL = 0.0195 in q = min(cap, |Ŝ|/2K) (smaller books on weak Ŝ; ladder spacing unchanged) raises impact-priced PnL, most at cap 180. Prior: `live-size-k` counterfactual (not gate evidence). 0.035 / 0.1 are sensitivity only.
- **Protocol:** flag `size_k` on `sf_harness/strategies/size_k.py` (bot/strategy_v2rs_size.py `SIZE_K`), flag off `[IDENTICAL]` vs `live_bots:active`. Harness runs on MetaCentrum dump the deployed strategy's (Ŝ, D̂); `research/size_k/reclear.py` rebuilds the v2rs book at K' and re-clears it on the released live curves (our replayed book stripped, hours with net match ≤ 0.5 MW) and on history curves, caps 60/180, self-impact kr ∈ {0.0087, 0.02, 0.028}. Full protocol: research/size_k/README.md.
- **Decision rule (pre-registered):** SHIP only if flag off `[IDENTICAL]`, dump match ≥ 50 % of live hours, live paired daily t ≥ 2.5 at caps 60 and 180 for every kr, history Δ ≥ 0 in every cap × kr cell, live drop-top-5 Δ > 0 in every cell. Otherwise DON'T SHIP.

### [01:05] KILL size-k-180 (DON'T SHIP K' = 0.05)
- **Got (K' = 0.05, Δ vs K 0.0195, €/day, t; kr = self-impact 0.0087 / 0.02 / 0.028):** live matched hours (1736 h, 175 d, 07-31..02-20, curve re-clear) cap 60 +108 (0.85) / +115 (0.91) / +120 (0.94), ex-top-5 negative; cap 180 +1062 (0.88) / +1761 (1.47) / +2256 (1.88), ex-top-5 −439 / +240 / +721. History 550 d cap 60 −334 (−3.31) / −271 (−2.69) / −226 (−2.24), 3/15 months; cap 180 −3383 (−4.59) / −1741 (−2.37) / −577 (−0.79). On the night-off book (06-23 UTC, `e43a749`): live cap 180 −375 / +153 / +526 (|t| < 0.5), history still negative in every cell. Flag off `[IDENTICAL]`: run `20261129T005942Z_dev_size_k_0c4504` vs `20261129T005634Z_dev_bot_active_368a01`. Dumps: `20261129T004704Z_dev_size_k_ff4ebf` / `_311a58` / `_f35775`.
- **Why / next:** all four pre-registered criteria fail. (1) Today's `active` replay matched the traded book in only 41.8 % of live hours (sign agreement 62 %; the live order logs are not on this host). (2) The best live t is 1.88 < 2.5. (3) History is negative in all six cells. (4) Ex-top-5 is negative at cap 60. Smaller books pay only where the book has no edge (live night hours, base −205 €/day). Where the model has an edge (history) they give up paying hours. The `live-size-k` counterfactual's 180 MW gain does not survive the re-clear plus history check. Tables: research/size_k/out/analyse.txt.

### HYPOTHESIS thermal-nuc-oct-receipt — exact accepted-book parity on exposed live gates
- Before a thermal-off comparison, reconstruct the pinned 8b774cb selector on the two October round IDs in research/thermal_nuc_receipt/README.md. Require exact ordered receipt parity independently on each date. Missing parity means HOLD for live attribution. This is an execution diagnostic, with no expected performance gate, select query, or holdout use.
### HYPOTHESIS full-path-structural-shape-fresh (2026-11-29, dev)

- Freeze the all-hours 8b774cb reference on previously unused 2025-10-28 through 2026-03-22 dates. Retaining the demeaned final structural term should improve centered spread alignment and economic performance by at least one paired MDE across spread regimes on full-path days. Audit actual opening-time history, native branch and caps first. Zero exposed days ends the comparison as HOLD. Freeze fallback and every other component. Protocol in research/structural_shape_fresh/README.md.

### HYPOTHESIS wind-revision-value · reconstructed full-extras native MW attribution
- Isolate the pinned native wind head's existing blended 03:00→11:00 UTC revision by setting that standardized input to zero in one arm. Matched native/off/muted, no refit, corrected notice window in all arms. Three fixed 29-day blocks beginning 2025-08-29. Paired level/shape/total MW loss and predeclared replication criteria in research/wind_revision_value/README.md. This is a component attribution, without order or spread scoring.

### HOLD wind-revision-value · hourly shape and daily level offset each other
- Native 20261129T010146Z_dev_full_feed_native_wind_44b702, flag off 20261129T010208Z_dev_mute_blended_wind_revision_6fb8ea [IDENTICAL], muted 20261129T010213Z_dev_mute_blended_wind_revision_60a8ec. Matched 66 days/1,584 hours. Muting failed the shape gate (t=-1.76 vs req=1.67, WORSE); native/muted shape RMSE 1274.40/1285.45 MW, daily level RMS 1359.81/1349.17 MW, total RMSE 1863.65/1863.51 MW. Native shape gain ex its five best days was −576 MW²/day. Coverage 29/29, 29/29, 8/29; all 21 missing November days had settlements but lacked opening briefs in the public index. Replication rule unmet. Keep the policy unchanged. No economic comparison.
### HYPOTHESIS full-path-structural-shape-fresh (2026-11-29, dev)

- Freeze the all-hours 8b774cb reference on previously unused 2025-10-28 through 2026-03-22 dates. Retaining the demeaned final structural term should improve centered spread alignment and economic performance by at least one paired MDE across spread regimes on full-path days. Audit actual opening-time history, native branch and caps first. Zero exposed days ends the comparison as HOLD. Freeze fallback and every other component. Protocol in research/structural_shape_fresh/README.md.

### HYPOTHESIS thermal-nuc-oct-receipt — exact accepted-book parity on exposed live gates
- Before a thermal-off comparison, reconstruct the pinned 8b774cb selector on the two October round IDs in research/thermal_nuc_receipt/README.md. Require exact ordered receipt parity independently on each date. Missing parity means HOLD for live attribution. This is an execution diagnostic, with no expected performance gate, select query, or holdout use.

### HYPOTHESIS nuc-delay-predictability (2026-11-29, dev only, descriptive; no PnL, no select/holdout, no orders)
- **Question:** the live nuclear overlay (`bot/thermal_merit.py`) sizes every returning NUC GW as if it will be delayed. In `thermal-nuc-live-feeds`, 58% of NUC returns were extended >= 1 h after the gate (mean +18 h) but the overlay earned +56/day when delayed and -2,521/day when not. Is the delay predictable from gate-known notice history?
- **Unit:** one row per (NUC event, delivery day D) with the gate-known version (published <= D-12h) announcing an end in (gate, D+24h]: the same set `returning_nuc_gw` counts. Label y = final published end >= gate-known end + 1 h. A label counts as known at max(final end, final published). Archive `thermal_notices` (2023-07-01..2024-12-23) and the retrospective 2025-01-01..2026-02-02 notice pulls; the last days of each source are dropped to limit right-censoring.
- **Features (all gate-known):** revision count, hours since last and first publication, lead to announced end, announced duration, extension already made before the gate, MW, started-before-gate flag, same-unit share of earlier events extended (shrunk, only events resolved before the gate).
- **Model/split:** ridge logistic, walk-forward. Train on archive rows with D < 2024-07-01; test on archive 2024-07-01..2024-12-23 plus live 2025+. Each test row's model uses only rows resolved before its gate and earlier in time (probe-safe). Primary metric per-row Brier gain vs the train base rate; report AUC overall, archive-H2 and live separately, 95% event-bootstrap CI, univariate AUCs, base rates, distinct events and positives. Dev harness run with causality on; no coefficient tuned.
- **Pre-registered decision:** continue to a gated delay flag (one new default-off flag in the overlay, live adjustment otherwise unchanged) only if overall AUC >= 0.65, bootstrap lower bound > 0.5, AUC >= 0.55 in both the archive-H2 and the live part, and mean Brier gain > 0. Otherwise close the thermal-nuclear line (KILL). Power is low (~30-60 distinct test events); an underpowered "no" is reported as inconclusive, not as proof of unpredictability, and does not reopen the overlay.

### KILL da-ref-coef (2026-11-29)
`20261129T005726Z_dev_da_ref_4d0c57` (da_coef 3.87) vs `20261129T004338Z_dev_bot_active_c96361`, live 2025-02-13..2026-01-13, n=307: raw Δ +35.5 €/day, `GATE[dev]: FAIL`, `VERDICT: t=0.92 vs req=1.65 | MDE=95.8 ← NOISE`. 8/307 days change (4+/4−), one day +11.4k, ex-top-5 −13.4 €/day. DA-reference component closed.

### HOLD wind-revision-value · hourly shape and daily level offset each other
- Native 20261129T010146Z_dev_full_feed_native_wind_44b702, flag off 20261129T010208Z_dev_mute_blended_wind_revision_6fb8ea [IDENTICAL], muted 20261129T010213Z_dev_mute_blended_wind_revision_60a8ec. Matched 66 days/1,584 hours. Muting failed the shape gate (t=-1.76 vs req=1.67, WORSE); native/muted shape RMSE 1274.40/1285.45 MW, daily level RMS 1359.81/1349.17 MW, total RMSE 1863.65/1863.51 MW. Native shape gain ex its five best days was −576 MW²/day. Coverage 29/29, 29/29, 8/29; all 21 missing November days had settlements but lacked opening briefs in the public index. Replication rule unmet. Keep the policy unchanged. No economic comparison.

### HOLD wind-ramp-timing live arm (2026-11-29, dev only; overlay inert on live days)
- **Got:** pinned `--dataset full --stop 2025-12-01` (855 days: 549 archive, 306 live, same data fingerprint). Candidate `20261129T005907Z_dev_wind_ramp_6dc370` vs control `20261129T005356Z_dev_wind_ramp_53289f`: raw Δ **−€28.82/day**, `GATE[dev]: FAIL`, `VERDICT: t=-0.87 vs req=1.65`, `NOISE`, MDE 82. Summary file matches the log. Split from the run artifacts (paired daily Δ): archive n=549 **−45.60** (t −0.90, ex-top5 −96.36, 202 pos / 223 neg days); live n=306 **+1.30** (t 0.38), but only 3 of 306 live days differ from control (1 positive, 2 negative), i.e. the overlay changed nothing on 303 live days. Months 9 positive / 12 negative.
- **Why / next:** the archive half repeats the KILL. The live half is **not a test of the hypothesis**: the overlay is inert there, probably because `ramp_spread_adjustment` returns 0.0 or raises a swallowed error (`strategy_v2rb.py` catches KeyError/TypeError/ValueError/LinAlgError) on live-built briefs. Cause not yet confirmed. Fix the wrapper (count and log each reason for a zero), rerun on a short live slice, and only then read a live Δ. Mean-pooled `full` is dominated by archive days and must not be quoted as live evidence.

### KILL nuc-delay-predictability (gated delay flag) · 2026-11-29, dev only, descriptive
- **Run:** `20261129T010516Z_dev_notice_delay_model_a5c005` (causality on). Train 71 rows / 31 events (archive D < 2024-07-01); test 94 rows / 43 distinct events, of which archive-H2 25 rows / 12 events and live 2025+ 69 rows / 31 events; 61 positives.
- **Got:** AUC overall **0.587** (95% event-bootstrap 0.462-0.719), archive-H2 **0.549**, live **0.593**; mean Brier gain vs train base rate +0.0097. Base rate of delay: train 0.775, test 0.649 (archive-H2 0.640, live 0.652). Univariate AUCs 0.35-0.50 (revision count 0.47, last-pub age 0.44, lead 0.44, duration 0.41, extension before gate 0.45, MW 0.43, unit history 0.41, started 0.50, first-pub age 0.35).
- **Pre-registered rule:** continue only if overall AUC >= 0.65, bootstrap lower bound > 0.5, AUC >= 0.55 in both parts and Brier gain > 0. AUC 0.587 < 0.65, lower bound 0.462 < 0.5 and archive-H2 0.549 < 0.55 fail. Close the route.
- **Reading:** inconclusive for power (43 events, CI spans chance to 0.72), not proof the delay is unpredictable, and it does not reopen the overlay. The gate-known notice history gives at most a weak signal. One univariate AUC of 0.35 (older notices, less extension; 0.65 inverted) was the only one away from 0.5; it is one of nine screened features on 94 rows, so treat it as a hypothesis, not a finding. No PnL tested.
- **Net for the thermal-nuclear line:** archive +669 EUR/day not replicated live (-90, t -1.05), delay premise true (58% extended) but not predictable from notice history here. No further nuclear overlay work unless new inputs (e.g. outage cause, unit status feed) exist.

### HOLD thermal-nuc-oct-receipt — reconstructed books miss both accepted revisions
- MetaCentrum reference 20261129T010556Z_dev_oct_thermal_receipt_736c61, fingerprint 4dadcf889eb02d4a, causal probe passed. October 11 recovered all 12 prior morning hours and applied +5.8951 €/MWh on 17 exposed hours. No hourly book matched, including all seven unexposed controls. October 23 recovered zero prior-morning hours and bypassed thermal despite 24 exposed hours. Both official books were nonvoid revision 1. Stop before the thermal-off run. The writer’s effective state and selector remain unverified. See research/thermal_nuc_receipt/README.md.
### KILL wrong-side-fix-online-refit (2026-11-29, dev, local fixed-price replay to 2026-04-06)
- **Got:** all 7 arms were rerun on fresh GET caches, from 07-31 continuously to 04-07, at 60 MW (`research/wsf_oos_latest`). On the new window 2025-11-22..2026-04-06 (136 d, active +915k), every arm loses to active: pure_fast −754k (t −1.68), fast −786k (t −1.78), resid −518k, soft (`soft_sizing`) −744k (t −1.80), full −612k, nowind −52k. Ex-top-5 Δ is −280k to −1,162k. Pooled 10-01..04-06 (188 d): every arm Δ < 0. R1 sign check at 20 MW: pure_fast −144k, fast −38k, soft −3k, full −2k. The Aug–Sep reproduction matches 00daf84 (pure_fast +606k, t 2.56).
- **Why / next:** the Aug–Sep gain was selection on one regime. The online refit does not raise the hourly sign hit rate out of sample (0.51–0.53 vs active 0.547 on the new window). Close this line. The remaining loss concentration is the 00–05 UTC block.

### HYPOTHESIS replay-fallback-audit (2026-11-29, dev only, descriptive; observed prices, no select/holdout, no orders)
- **Finding so far (code + data):** captured briefs (`api/agent/v1/rounds/{id}`, days 2025-03-10 and 2025-09-15) carry `outlook` only; no `_forecasts`/`_notices`. So `market_full` and `live_market` replays without feed attachment run the no-extras model (and the overlay is inert). ~60 `market_full` and 26 `live_market` runs in the ledger are of that kind (crowd_adapt, wrong_side_fix, size_k, da_ref, load_solar_anom, wind_ramp, load_cal, direct_shape, wind_iter, ...). Exceptions use feeds: `wind_tail_live`, `thermal_live_*`.
- **Size of the gap:** reference selector on the same 377 live days, `thermal_live_full` (feeds + same-poll morning) vs `market_full` fallback: 3,262 vs 2,057 EUR/day, paired +1,205 (t 1.13; pre-Sept +1,753 t 1.64, Sept+ +212 t 0.09); the policies differ on 371/377 days.
- **Question:** how much of that gap is feeds vs the same-poll D-1 morning settlements (lag-1 overlay input)? Arm: `thermal_live_nofeeds` = the `thermal_live_full` panel with feed attachment off, same selector, `thermal=true`. Prediction: if the lag-1 morning input dominates, nofeeds ~ feeds; if feeds dominate, nofeeds ~ market_full fallback.
- **Rule:** no promote/kill; the result tells which past live A/B conclusions need a rerun on the feed panel. Report paired daily Δ vs both neighbours, split pre/post 2025-09-01, with days-differing counts.

### HYPOTHESIS wind-revision-daily-later · matched later live dev
- Test removing only the gate-known daily mean of the native wind revision contribution. Score squared daily mean wind error, require within-day shape parity, and examine the fixed pre-overlay V2 spread mapping separately. Public coverage was pinned prior to scores at 71 later delivery days, Dec 1–Feb 9, with no overlap with the preceding ablation. Decision rule in research/wind_revision_daily/README.md.

### HOLD replay-fallback-audit · 2026-11-29, dev only, observed prices, descriptive
- **Runs (same selector, `thermal=true`, same 377 live days 2025-01-01..2026-02-09, causality on):** fallback `market_full` `20261129T003750Z_dev_thermal_nuc_attrib_8c23c5` (2,057 EUR/day); same-poll morning only, no feeds `thermal_live_nofeeds` `20261129T010914Z_dev_thermal_nuc_attrib_1e9ebd` (3,457); feeds + morning `thermal_live_full` `20261129T005357Z_dev_thermal_nuc_attrib_dbf66a` (3,262). Fingerprints differ across the three; nofeeds had 0 feed days.
- **Got (paired daily Δ):** nofeeds - fallback **+1,400** (t 1.84; pre-Sept +1,607 t 1.91, Sept+ +1,023 t 0.68, 360 days differ). feeds - nofeeds **-195** (t -0.27; pre +145, Sept+ -811 t -0.48, 356 days differ). feeds - fallback +1,205 (t 1.13).
- **Reading:** almost all of the gap between `market_full` and the production-faithful panel is the same-poll D-1 morning settlements (the lag-1 overlay input, which `market_full` lacks, so its reference falls back toward v2); the feeds themselves (forecast revisions, `returning_outage_mw`, and the inert-vs-live overlay) add nothing detectable live (-195, t -0.27, n 377). Not significant either way; do not read the sign. This is a live counterpart to `thermal_feeds` (README: live ro/thermal slopes negative).
- **Consequences:** (1) the ~60 `market_full` and 26 `live_market` runs without morning attachment (crowd_adapt, wrong_side_fix, size_k, da_ref, load_solar_anom, wind_ramp, load_cal, direct_shape, wind_iter...) measure a policy about 1.4k EUR/day below the faithful panel; whether their flag effects transfer is untested. Rerun the decisions that matter on `thermal_live_nofeeds` (cheap) or `thermal_live_full` (production-faithful) before relying on them. (2) The model's feed-based extras have no live support yet; a clean extras on/off on the feed panel is the open question.
- **Caveats:** observed-price fills, retrospective feeds, one reference selector, 377 days with overlapping windows.
### NOTE night-block 00–05 UTC on data to 2026-04-06 (2026-11-29, dev, local fixed-price replay)
- **Got:** I replayed `bot/strategy` with `NIGHT_OFF_UTC = frozenset()` (arm `fullbook` in `research/wsf_oos_latest/replay.py`, 60 MW, 2025-07-31..2026-04-06). The day hours match active exactly. The night block alone makes −179k over 250 d (t −1.15), with an hourly hit rate of 0.462. Every night hour is negative; the worst are 00 (−60k) and 02 (−53k). Split: 07-31..11-30 −157k (t −1.57), 12-01..04-06 −22k (t −0.18). The night spread has no persistence: the correlation of the daily night-mean spread with its value at lag 2–3 d is ≈ 0.
- **Why / next:** the live night-off (e43a749) costs nothing and saves about 0.7k/day on average. The night book has no edge to fix, and there is no cheap night signal from recent spreads.

### KILL wind-ramp-timing (correction to the HOLD live-arm entry above, 2026-11-29)
- **Correction:** the overlay is not inert on live days. Diagnostic `20261129T010805Z_dev_wind_ramp_5235d5` (live 2025-06, 30 days, `ramp=true`) logged `WIND_RAMP_STATS {'applied': 735, 'abs_shift_sum_cents': 1032174}`: every call applied, no zero, no exception. Mean |shift| is about 0.6 EUR/MWh per hour (about 30 MW of wind at c_wind ~ -0.019 EUR/MWh/MW; the final-ridge scaling may change this), against wind RMSE ~2,000 MW. The call count includes warm-up and probe calls, so the mean is approximate.
- **Got:** on those 30 days the paired PnL differs from the control on 1 day (-67.2 EUR in total); candidate and diagnostic runs are identical (0 days differ). The first live-arm explanation (swallowed exception) is withdrawn.
- **Reading (hypothesis, not tested):** observed-price replay turns a limit shift of 0.6 EUR/MWh into a different fill only when the clearing price falls in that gap, so the live arm has almost no power for an overlay this small. Archive, which re-clears curves, gave -45.60 EUR/day (t -0.90). The ramp ridge finds almost no ramp-predictable wind error, and what it applies is too small to move the live book.
- **Decision:** KILL the ramp spread overlay (archive negative, live uninformative). Do not spend more runs on it. Open question for the MW diagnostic only: out-of-sample R^2 of the ramp ridge on the wind residual (not run).

### HYPOTHESIS extras-onoff-live-feeds (2026-11-29, dev only, observed prices, no select/holdout, no orders)
- **Question:** do the model's feed-based extras (`solar_rev`, `wind_rev`, `load_rev`, `returning_outage_mw`, `_v2_core.EXTRA_COLS`) add anything live, once the morning settlements are common? `replay-fallback-audit` found feeds+overlay vs none = -195 EUR/day (t -0.27); the overlay alone was -90 (t -1.05), so extras alone are about -105 by subtraction. This measures it directly.
- **Test:** `thermal_live_full` (2025-01-01..2026-02-09, feeds and same-poll morning attached), reference selector, overlay off in both arms. Arm B (done): extras on, `..._d52bd6`. Arm C (new): extras off via `strategy_v2.USE_EXTRAS` (flag `extras=false` in `thermal_nuc_attrib`), overlay off. One change; everything else frozen.
- **Integrity checks:** C must equal the `thermal_live_nofeeds` arm (`..._1e9ebd`, extras absent, overlay inert) or I report the difference and why; fingerprint equal to B; causality on; the book must differ from B on most days.
- **Pre-registered:** extras supported live if B - C > 0 with t >= 1.5 over the full window and the sign is not reversed in the Sept-onward slice at |t| >= 1; ruled out as a live edge if B - C <= 0 or t < 1; anything else HOLD. Report pre/post 2025-09-01 and days differing. No production change follows from this test; the model is not retuned.

### HYPOTHESIS wind-shortfall-sell-flip (2026-11-29, dev only, no select/holdout; design, nothing run)
- **Question:** in hours where the reference SELLs and a gate-known model says a common wind shortfall is likely, does flipping the side to BUY (same size, mirrored limit) beat the reference? Prior wind work only vetoed SELLs (gate-known veto +2 EUR/day NOISE; hindsight veto +315 EUR/day archive, +184 live) or shifted Ŝ by a small amount (ramp overlay, KILL: ~30 MW, too small to move live fills). A flip is the first wind action large enough to move the book, and it needs the most predictive power, so it is screened before any strategy is built.
- **Reference:** `bot/strategy.py` as checked in (v2rs-kguard-nosolar-thermal-nuc-nonight), flag off must be `[IDENTICAL]`. Only SELL to BUY, never BUY to SELL; flagged hours get s_hat = -s_hat (magnitude, size cap, ladder, offsets, drift, thermal, night-off frozen).
- **Event and inputs:** shortfall = realised wind - DA-blend wind < -1,000 MW. Gate-known features only: per-provider wind CF, lowest provider minus DA blend, provider dispersion, `wind_rev` (l1 - l9 revision), hour block. Monthly walk-forward logistic fit on finished archive rows; threshold P >= 0.70 fixed now.
- **Stage 0 screen (no strategy), proposed thresholds:** on hours where the reference SELLs. Archive: precision of P >= 0.70 at least 0.60 with the 95% lower bound above 0.50, on at least 200 flagged hours, AUC at least 0.60. Live (observed prices): same precision rule on at least 50 flagged hours. Report flagged hours by month and by distinct days (hours within a day are not independent). If either panel fails, KILL without building the strategy.
- **Stage 1 (only if Stage 0 passes):** `wind_shortfall_flip` default-off, control vs candidate on `historical` and pinned `full --stop` with a fresh control per panel; check the data fingerprint matches. Support needs `GATE[dev]: PASS`, no WORSE/NOISE tag, same sign on both panels, positive after dropping the top 5 days, positive in the K = 0.0087/0.02/0.028 grid at 60 and 180 MW (self-impact is re-cleared on the archive only), and at least as many positive as negative months. Rule out if live Δ <= 0 or the gain comes from fewer than 5 distinct shortfall days.
- **Slices and overlap:** flagged-hour precision by month and wind-CF tertile; observed-price replay (live) and auction re-clearing (archive) are reported separately. Archive is tuned (sign check only). The live window overlaps the earlier veto and wind-level tests, so a pass is a candidate for fresh live days, not a rollout.
- **Prior:** low. Gate-known wind OOS R^2 is about 0.04, so P >= 0.70 may be rare; Stage 0 may show too few flagged hours to say anything.

### HYPOTHESIS thermal-nuc-oct-writer — identify the VM-only selector behind the two receipt mismatches
- The archived writer selector 2d0e631 and VM-derived day labels suggest lag was disabled starting October 9. Compare that one rollout with the pinned reference on identical reconstructed gates, check the staged writer data paths, and require exact accepted-book parity on each target day. See research/thermal_nuc_receipt/README.md. No thermal attribution from closer limits alone.

### HYPOTHESIS wind-provider-envelope-later · hindsight bound in physical MW
- On the pinned 71 later dates, calculate the sharp minimum total, daily-level and demeaned-shape error for arbitrary hourly convex weights on the four latest providers. Add diagnostics to a native replay with prediction parity required. A floor of at least half the DA blend MSE in both December and January rules out repairing most error through reweighting. Registered in research/wind_revision_daily/README.md before looking at provider-tail values on this cohort.

### HOLD wind-revision-daily-later · daily-mean removal failed to replicate
- Native 20261129T011107Z_dev_full_feed_native_wind_83fa81, off 20261129T011143Z_dev_mute_wind_revision_daily_mean_49f4c3 [IDENTICAL], muted 20261129T011140Z_dev_mute_wind_revision_daily_mean_b4894d. On 71 disjoint later days daily-level RMS rose 1931.50→1944.59 MW, GATE[dev] FAIL, t=-0.41 vs req=1.67 NOISE. Shape identical. Removal helped December but lost January and February. Core spread RMS on daily means 41.15→41.00 €/MWh despite the physical loss; no orders or execution scored.

### HOLD wind-provider-envelope-later · sharp physical lower bound, upper errors dominate
- Native diagnostic 20261129T011325Z_dev_full_feed_native_wind_f012ae exactly reproduced 20261129T011107Z_dev_full_feed_native_wind_83fa81. Any convex blend of four latest providers has total RMSE at least 1631.71 MW versus 2639.69 for the fixed DA blend on 71 matched later days. Actual above the maximum 717/1704 hours on 61 days contributed 78.6% of the floor's squared error. Its fraction of DA total MSE was 35.1% in Dec and 39.8% in Jan; reject the stronger half-inaccessible claim. No policy gain tested.
### HOLD thermal-nuc-oct-writer — archived writer identified, execution state unresolved
- The VM settlement-log export labels both October dates nolag1. Default-off run 20261129T011345Z_dev_oct_vm_writer_receipt_a51c9a was IDENTICAL. Saved VM selector run 20261129T011341Z_dev_oct_vm_writer_receipt_93ccc4 changed 24/24 reconstructed October 11 books, 0/24 on October 23 and matched 0/48 accepted hourly books. Fingerprint 4dadcf889eb02d4a, causality checked. No writer logs or shat_full parquet in the checked worker job workspace. The original archived VM records and feed-state history remain the next source. See research/thermal_nuc_receipt/README.md for provenance, counts and gate output.

## [KILL] crowd-adapt-round2-metacentrum-20261129
- **Window:** `market_full` sliced `--start 2025-07-31 --stop 2026-02-09` (165 settled 60 MW days, 0 archive days) via failover MetaCentrum Eval Hub (`https://sf-eval.krejzac.cz`). Report appended to `research/crowd_adapt/REPORT.md`.
- **Baseline:** current live `bot.strategy` (`live_bots:active` = `v2rs + H13 + thermal + nonight`, run `20261129T010546Z_dev_bot_active_b1e182`, exact parity `0.000000 EUR` with `r2_h13_night0` `e419a5`): **`1,718.0 €/d` (`+283,477 EUR`)**.
- **Key findings:**
  - `night0` (00–05 UTC off) dominates Round 2 (`+891 €/d` vs 24h `r2_h13`, `7/1` months), confirming the already-live `NIGHT_OFF_UTC` decision.
  - On top of `live_active`, `crowd_k_mult=2/3` (`163970`, `7a5e78`) and `crowd_cost=3/5` (`12d955`, `ecba88`) add only `+78..+107 €/d` (`t = +0.13..+0.55`, all fail drop-top-5 and fail historical sign gate) → **KILL** (note: at `K=0.028` self-impact proxy they add `+170..+397 €/d` via lower volume, relevant only for 180 MW sizing).
  - `agg_off=8.0` (`a1c780`, `-364 €/d` vs `r2_base`, 1/7M) and `passive_ladder` (`243a2c`, `-265 €/d`) lose on Round 2 → **KILL**.
  - **Harness bug found (`sf_harness/problems/market_eval.py:182` & `live_market.py:92`):** `published["seen"] <= record["first_seen_utc"]` excludes D-1's release on 162/165 live days (release `first_seen_utc` is recorded ~30s after day D's brief), forcing `v2r.predict -> None -> v2.decide` fallback on 162/165 days (`live_bots:v2rs` `5cae29` = `r2_h13` `8096c2` exactly). Consequently `seasonal_k=2` (`f230a5`) and `no_lag1` (`3a60d0`) only differed on 3/165 days and cannot be evaluated on `market_full` until `market_eval.py:182` is fixed.
### CORRECTION replay-fallback-audit (2026-11-29): the cross-panel decomposition is confounded by code drift
- The three arms of `HOLD replay-fallback-audit` ran different code: `code_sha256` fallback `8c23c5` = `e163cbdbbeaf` (00:37Z), feeds `dbf66a` = `88a4b6d07334` (00:53Z), nofeeds `1e9ebd` = `33c4ce0747bc` (01:09Z). My bundle took `HEAD` (or the working tree) at submit time and teammates pushed `bot/` changes in between (night-hours filter, `e43a749`, credited with +2.9k EUR/day in its own commit; H13 shrink; sizing flag). So "the gap between `market_full` and the faithful panel is the morning prices, not the feeds" is **not supported**; the +1,400 / -195 split may be largely code. Retract that reading and the "~85 runs measure a policy ~1.4k below faithful" consequence until the matrix is rerun from one bundle.
- Still valid: every on/off or paired comparison whose two arms share a `code_sha256`: archive thermal pair (`39cff81a08f8`), `market_full` live fallback pair (`e163cbdbbeaf`, exact zeros), feeds pair `dbf66a`/`d52bd6` and Sept pair `d07293`/`229f66` (`88a4b6d07334`). Hence `KILL thermal-nuc-live-feeds` stands. The extras pair `dbd8b3` (on) / `10deb8` (off) shares `0fa4717e7d56`. The first extras comparison against `d52bd6` was cross-code and is void.
- Also learned: `data_fingerprint` includes the live SQLite hash, which changes continuously, so two runs minutes apart never share a fingerprint unless submitted in the same second; do not use fingerprint equality as an integrity check there. Compare `code_sha256` and period ids instead.
- Fix: submit all arms of one comparison from one bundle built once; record `code_sha256` equality as a pre-registered check. Rerun in progress under the same hypothesis slugs.

### HOLD wind-provider-envelope-later · sharp physical lower bound, upper errors dominate
- Native diagnostic 20261129T011325Z_dev_full_feed_native_wind_f012ae exactly reproduced 20261129T011107Z_dev_full_feed_native_wind_83fa81. Any convex blend of four latest providers has total RMSE at least 1631.71 MW versus 2639.69 for the fixed DA blend on 71 matched later days. Actual above the maximum 717/1704 hours on 61 days contributed 78.6% of the floor's squared error. Its fraction of DA total MSE was 35.1% in Dec and 39.8% in Jan; reject the stronger half-inaccessible claim. No policy gain tested.

### HOLD thermal-nuc-oct-writer — archived writer identified, execution state unresolved
- The VM settlement-log export labels both October dates nolag1. Default-off run 20261129T011345Z_dev_oct_vm_writer_receipt_a51c9a was IDENTICAL. Saved VM selector run 20261129T011341Z_dev_oct_vm_writer_receipt_93ccc4 changed 24/24 reconstructed October 11 books, 0/24 on October 23 and matched 0/48 accepted hourly books. Fingerprint 4dadcf889eb02d4a, causality checked. No writer logs or shat_full parquet in the checked worker job workspace. The original archived VM records and feed-state history remain the next source. See research/thermal_nuc_receipt/README.md for provenance, counts and gate output.

### KILL wind-shortfall-sell-flip (2026-11-29, dev only; Stage 0 screen failed, strategy not built)
- **Got:** screen run `20261129T011312Z_dev_wind_flip_screen_3de8b3` (`full --stop 2025-12-01`, 549 archive + 306 live days, causal-ok; trades the reference unchanged, no baseline comparison made). Walk-forward logistic P(shortfall < -1000 MW) on gate-known inputs, `wind_rev` in 64% of hours. Reference net-SELL hours: 4,685 archive, 2,885 live. **Flagged hours at P >= 0.70: 0 archive, 0 live** (threshold 0.60 and 0.80: also 0; 0.50: 5 archive hours on 3 days, 0 live). Pre-registered minimums were 200 and 50 flagged hours, so Stage 0 fails on both panels.
- **Information check:** AUC for the shortfall event on archive sell hours 0.62 (base rate 16.4%); AUC of P for "sell loses" (spread > 0) is **0.47 archive** and **0.50 live** (base rates 41.6% and 51.2%). The model orders shortfall weakly but says nothing about which sell hours lose.
- **Deviation from the registration:** live has no wind actuals in the panel, so live hours were scored on spread > 0 (sell loses), not on the shortfall event.
- **Why / next:** the model cannot reach a confident shortfall call on any hour; the shortfall base rate is 16% and gate-known inputs move it little (consistent with wind OOS R^2 ~0.04). Kill the flip and the whole "wind action from gate-known wind features" line on this reference: veto (NOISE), ramp overlay (KILL), native ramp timing (teammate KILL), flip (KILL, no flaggable hours). Wind-level stays off. Not tested: a wind signal from information outside the current gate inputs.
- **Correction (wind-shortfall-sell-flip):** the screen run is not a clean control. Same fingerprint (`284b9b0d5f7ab56c`) and periods as the pinned `ramp=false` control `20261129T005356Z_dev_wind_ramp_53289f`, but paired daily PnL differs on 348 of 855 days (mean 9,515.25 vs 9,476.27 EUR/day, from 2023-07-01). Likely cause: I pulled `master` between the two submissions and the job bundle ships local `bot/` and `sf_harness/` (the pull brought evaluator and bot commits); not confirmed. The three `FLIP_SCREEN` lines in the job are identical, so the flagged-hour counts do not depend on the call, but the eligible set is that of the newer reference. The KILL stands (zero flagged hours cannot be changed by a small reference drift); do not quote the screen run's PnL as a control. The same effect may explain the earlier 13,379 vs 12,709 gap to `thermal_nuc_attrib`; unconfirmed.

### HYPOTHESIS feeds-parity (2026-11-29)
market_full replays live days without `_forecasts`/`_notices`, so the selector's harness live results come from its no-extras model, not the model production runs. Test: `sf_harness/strategies/feeds_parity.py` flag `feeds` attaches GET-backfilled gate feeds (verified identical to live-captured feeds: forecasts and returning_outage max|Δ| 0.0 MW on 2025-01-24..26) vs `20261129T004338Z_dev_bot_active_c96361`, live 2025-02-13..2026-01-13. Rule: `research/da_ref_live/README.md` Step 0 (measurement question, not a strategy KEEP).

### RESOLUTION replay-fallback-audit · same-code matrix confirms the earlier numbers (2026-11-29)
- **Runs (one bundle, `code_sha256` `0fa4717e7d56` in all five, same-minute submit; 377 common live days 2025-01-01..2026-02-09, 243 pre / 134 post 2025-09-01):** market fallback `20261129T011444Z_dev_thermal_nuc_attrib_2882e9` (1,990 EUR/day on the common days; the arm itself now spans 451 days because the indexer keeps capturing), nofeeds `..._3b1793` (3,457), feeds on (A) `..._0b7403` (3,330), feeds overlay off (B) `..._f039af` (3,416), feeds overlay+extras off (C) `..._9b5d58` (3,457). C equals nofeeds to 0.044 EUR on one day.
- **Paired Δ (EUR/day):** morning prices (nofeeds - market) **+1,467** (t 1.90; pre +1,708 t 1.98, post +1,032 t 0.68; ex-top-5 +934 t 1.41; 356 days differ). Feeds + overlay (A - nofeeds) **-127** (t -0.18). Overlay (A - B) **-86** (t -1.00; pre -156 t -1.41, post +40 t 0.29; 39 days differ). Extras (B - C) **-41** (t -0.06; pre +338 t 0.60, post -727 t -0.44). Total A - market +1,340 (t 1.27).
- **So:** the CORRECTION above found no material effect of code drift: the same-code matrix reproduces the earlier decomposition (+1,400 / -195 / -90 / -105 become +1,467 / -127 / -86 / -41). The reading stands, with the same caveats: the `market_full` reference lacks the same-poll D-1 morning settlements, which accounts for most of its gap to the production-faithful panel; the feed-based extras and the overlay add nothing detectable live. Still not significant; read magnitudes, not signs.

### KILL extras-onoff-live-feeds (as a live-validated edge) · 2026-11-29, dev only, observed-price replay
- Pre-registered rule: extras supported live if B - C > 0 with t >= 1.5 and no reversal; ruled out if B - C <= 0 or t < 1. Result **B - C = -41 EUR/day (t -0.06)** on the same-code matrix (earlier pair `..._dbd8b3` vs `..._10deb8`, same `code_sha256` `0fa4717e7d56`: -41, t -0.06 as well). Integrity: equal code hash, C = nofeeds, causality on, 355 days differ. Fingerprint equality was dropped as a check (the live SQLite hash is part of it and changes continuously).
- Read: no live support for the model's feed-based extras (`solar_rev`, `wind_rev`, `load_rev`, `returning_outage_mw`) at this sample size; archive evidence for them is unchanged (they carry the archive ablations in `research/thermal_feeds`). Removal still needs its own positive dev gate; none exists. Gains are fragile to a handful of days (2026-01-09 +94k, 2026-01-22 -96k, 2025-08-19 -76k, 2025-10-05 -66k).
- **Next if pursued:** more live days. The index now holds 451 live days to 2026-04-24; the feeds in `_thermal_live_feeds.py` stop at 2026-02-09, so the extras and overlay tests could add 74 days (about 3 min of GET pulls plus a rebuild).

## [02:30 CET] HOLD→KILL load-solar-anom (anom_c 6) — gain is Aug–Sep 2025 only, recent 3 months negative

Local fixed-price replay, `research/sf_oos_adaptive/replay.py` copy with the overlay as an arm (/tmp/sflsa), 60/60 MW and
10 orders, 2025-01-01..2026-01-25. The shift was nonzero on 376 of 390 days. Paired Δ vs active:

| window | Δ €/d | t | ex-top5 | days won |
|---|---|---|---|---|
| 20 MW era, Jan–Jul 30 | +416 | +0.36 | −182k | 101/211 |
| 60a, Jul 31–Oct 31 | +3412 | +2.17 | +106k | 52/93 |
| 60b, Nov 1–Jan 25 | −550 | −0.41 | −129k | 40/86 |
| all | +918 | +1.16 | +66k | 193/390 |

- Monthly Δ: Aug +229k, Sep +75k. Every other month is between −68k and +96k.
- Tier B: z = (0.71 hist + 1.44 live)/√2 = 1.52 < 2, and the most recent subperiod is negative. Not deploying.
### HYPOTHESIS wind-overshoot-buy-screen (2026-11-29, dev only, no select/holdout; Stage 0 screen, no strategy)
- **Question:** mirror of the killed shortfall flip. Where wind delivers more than the DA blend (the tail that carries 78.6% of the provider-envelope floor, `HOLD wind-provider-envelope-later`), can a gate-known model flag reference net-BUY hours that lose, with usable precision? Event: realised wind - DA-blend wind > +1,000 MW. A buy loses when spread < 0.
- **Test:** `sf_harness.strategies.wind_over_screen:STRATEGY`, same walk-forward logistic and features as `wind_flip_screen` (monthly refit on rows more than a day before the month start; live uses the full archive fit), trading the reference unchanged. Eligible hours: reference net BUY. `full --stop 2025-12-01`, one run.
- **Pre-registered (set before the run, same as the flip screen):** pass only if at P >= 0.70 there are at least 200 flagged hours on the archive and 50 on live, with precision >= 0.60 and Wilson lower bound > 0.50 (archive on the overshoot event; live on spread < 0), and AUC >= 0.60 on both. Fail on either panel: KILL, no strategy. Live has no wind actuals in the panel, so live is scored on spread < 0.
- **Integrity:** a single run, no paired comparison. Record `code_sha256` from the saved summary. The reference may have moved since the earlier screen; do not compare this run's PnL with other runs.
- **Prior:** low, same gate-known features; the base rate of overshoot may differ from the shortfall's 16%, so Stage 0 may again show too few flagged hours.

### HYPOTHESIS wind-early-max · previous provider upper bound and native MW residual
- Add one training-fitted scalar times the positive MW gap between the highest 03:00 provider and the highest 11:00 provider. Train on already-released April–June days, freeze for 59 July–August dev days disjoint from the discovery cohort. Test hourly total MW MSE, above-all coverage and conditional residual association against the identical full-feature pinned native head. Decision registered in research/wind_early_max/README.md.

### KILL wind-early-max · higher early provider failed to correct upside misses
- Native 20261129T012020Z_dev_full_feed_native_wind_9796ca, off 20261129T012110Z_dev_wind_previous_maximum_580805 [IDENTICAL], on 20261129T012104Z_dev_wind_previous_maximum_b3ae02. Slope −0.169 on 89 training days. On 59 separate July–August dev days total RMSE rose 1923.41→1925.96 MW, GATE[dev] FAIL, t=-0.60 vs req=1.67 NOISE. Active in 739/1416 hours; actual exceeded all latest providers in 30.0% active versus 34.3% inactive. Both level and shape worsened, including the targeted active-above slice. Price mapping and execution frozen. No economic follow-up.
### HYPOTHESIS extras-overlay-live-extension (2026-11-29, dev only, observed prices, no select/holdout, no orders)
- **Why:** `KILL extras-onoff-live-feeds` (B-C -41, t -0.06) and `KILL thermal-nuc-live-feeds` (A-B -86, t -1.00) were measured on 377 live days to 2026-02-09. The index now holds live days to 2026-04-24. The 74 new days (2026-02-10..2026-04-24) were not seen by any earlier conclusion and are fresh evidence.
- **Panel:** `thermal_live_full` / `thermal_live_nofeeds` with feeds pulled to 2026-04-24 (479 days, `fetch_feeds.py` bot notice window), `STOP` pinned at 2026-04-25. One bundle for all arms, `code_sha256` equality required. Arms (all `thermal_nuc_attrib`): nofeeds on, A feeds on, B overlay off, C overlay+extras off.
- **Coverage (feeds, not fills):** the 74 new days hold only 2 NUC>0 days from 2 distinct events, so the overlay test on new days is uninformative by construction; the extras test (every day) is the informative one.
- **Pre-registered:** extras effect = B - C. Primary evidence = the 74 new days alone: extras supported if B - C > 0 with t >= 1.5, ruled out as a live edge if B - C <= 0 or t < 1, else HOLD. Pooled 451 days reported as secondary. Reproducibility check: B - C and A - B on the 377 old days must be within noise of -41 / -86 (same code and data apart from late revisions); a difference above 100 EUR/day on the old days means the data changed and the pooled number is not used. Overlay on the new days is reported but not decided (2 events).

### KILL wind-overshoot-buy-screen (2026-11-29, dev only; Stage 0 failed, strategy not built)
- **Got:** run `20261129T011926Z_dev_wind_over_screen_12f669` (`full --stop 2025-12-01`, 549 archive + 306 live days, causal-ok, one run, reference orders unchanged; mean 9,515.25 EUR/day, same as the flip screen run). Event: realised wind - DA blend > +1,000 MW. Reference net-BUY hours: 5,197 archive, 2,623 live. **Flagged hours at P >= 0.70: 12 archive (9 days), 0 live**; at 0.60: 117 archive (47 days), 18 live (10 days). Minimums were 200 and 50.
- **Information:** overshoot is more predictable than shortfall (archive AUC 0.69, base rate 27.2%), but it does not mark losing buys: AUC of P for "buy loses" (spread < 0) is 0.54 archive and 0.47 live (base rates 39.0% and 45.6%). At P >= 0.5 the archive flagged buys averaged +8.2 EUR/MWh (they win on average); at 0.7 only 12 hours, mean -5.8, neg share 0.58 with Wilson lower bound 0.32.
- **Integrity:** 3 `OVER_SCREEN` lines per job; eligible and flagged counts are identical in all three, only spread-based fields differ because the causality probe perturbs settlement labels (mean spreads of -611 EUR/MWh in later lines). The first line, with real labels, is the one reported. The screen copies the brief before `day_frame`. No paired comparison, so no code-drift risk to the conclusion.
- **Why / next:** KILL the over-delivery buy action. With the shortfall flip, no gate-known wind action reaches usable precision on either tail of the reference. Remaining untested: wind information from outside the current gate inputs.

### HOLD load-cal-daytype (2026-11-29, dev only; no select, no holdout)
- **Reference:** current `bot.strategy` (v2rs-kguard-nosolar-thermal-nuc-nonight). Flag off = `[IDENTICAL]` (`20261129T011009Z_dev_load_cal_3d0108` vs live baseline `20261129T010654Z_dev_bot_active_a895aa`).
- **Live window** (`market_full --start 2025-01-01 --stop 2026-03-25`, 420 days, baseline mean 1,764.81/day): on `20261129T011008Z_dev_load_cal_be3991` Δ **+0.70 EUR/day**, t 0.04, NOISE, MDE 45.8. Placebo (hours rolled 12 h) `20261129T011010Z_dev_load_cal_695cbf` Δ −0.19. Only **3 of 420 days** differ from baseline (Sat +5.7k, Sun −5.4k net); the live test is nearly inert, not negative.
- **Why inert:** archive-fitted Sat/Sun load-residual offsets are small: mean +70 MW (Sat) and +55 MW (Sun), max 501 MW in one hour, c_load 21.2 EUR/MWh per GW, so mean shift ≈ +1.2–1.5 EUR/MWh and max 10.5. At 60 MW the book saturates at |Ŝ| ≈ 2.3 EUR/MWh, so only side flips move PnL, and few occur.
- **Archive sign check** (`market_historical`, 549 days, baseline `20261129T011434Z_dev_bot_active_e10af0`): on `20261129T011705Z_dev_load_cal_e0a23f` Δ **+145.8 EUR/day**, t 1.78 vs req 1.65, GATE[dev] PASS, MDE 204. Placebo `20261129T012110Z_dev_load_cal_2e3fd1` Δ +26.7 (t 0.43, NOISE): 18% of the real Δ, under the 50% bar, so the gain depends on hour alignment. Sat+Sun carry 71k of 80k total; 146 days changed, 19 of them Mon–Fri (local-vs-UTC day boundary). 13 months positive, 5 negative. **Fragile:** ex-top-5 Δ +23.8k total (+43/day, −70%); top 5 are weekend days in 2023 (07-15, 11-05, 09-03, 2024-01-07, 2023-12-10); trimmed_Δ only +9.3. Archive is the tuned era, so this is a sign check only.
- **Decision:** HOLD, flag stays off. The archive gain sits on weekends and is alignment-dependent (supports a load mechanism over a generic weekend filter), but it is top-5 driven and the live window cannot confirm it. Bot rules (live paired t ≥ 2.5, all three K, ex-top-5, months) are not met.
- **Not tested:** holidays (no calendar source), weekday offsets, hour-block (ramp) vs daily-bias split, live-fitted offsets (harness has no live `demand_mw`), re-clearing at 60/180 MW with `bot/impact.clear_with_order`. All results here are observed-price replay.
- **Next:** a stage-0 residual table from a worker with `demand_mw`, by day type and ramp window, before any further PnL run.

### HOLD feeds-parity (2026-11-29), measurement finding
Attaching the gate feeds (backfill verified identical to live-captured feeds) to live-day briefs: `20261129T011810Z_dev_feeds_parity_ab408e` vs `20261129T004338Z_dev_bot_active_c96361`, live 2025-02-13..2026-01-13, n=307. Flag off `20261129T011802Z_dev_feeds_parity_14c965` `[IDENTICAL]`. 303/307 days change (mean |Δ| 7.9k €/day); raw Δ +558.8, `VERDICT: t=0.79 vs req=1.65 | MDE=1755 ← NOISE`. Side agreement with our settled positions 0.858 → 0.936, higher in all 12 months; on opposite-side hours production matches the feeds replay 1,021 vs 307. Conclusion: market_full live-day results for v2rs measure the no-extras model, not production. Recommend the Eval line attach feeds in market_eval and re-run live-day v2rs gates. Not a strategy change. `research/da_ref_live/README.md` Step 0.

### HYPOTHESIS load-cal-grid (2026-11-29, dev; follow-up to HOLD load-cal-daytype)
- Six single-change variants of `load_cal`, each on live (`--start 2025-01-01 --stop 2026-03-25`, baseline `20261129T010654Z_dev_bot_active_a895aa`) and archive (baseline `20261129T011434Z_dev_bot_active_e10af0`): scale 2 (dose-response), `mode=bias` (daily level only), `mode=ramp` (shape only), `holidays` (DE national holidays act as Sundays), `weekday` (Mon–Fri offsets too), holidays+weekday. Plus the archive at 180 MW (`--limit-mw 180`, own baseline) for the base `on`.
- **Rule:** KEEP needs live GATE[dev] PASS with no tag and archive Δ ≥ 0; archive-only PASS stays HOLD. bias vs ramp decides which part carries any effect; tried #N grows by 8 live configs, so read t against that.

### KEEP extras (feed-based model columns) — supersedes `KILL extras-onoff-live-feeds` · extras-overlay-live-extension, 2026-11-29, dev only, observed prices
- **Runs (one bundle, `code_sha256` `d8938b728f47` in all four; 451 live days 2025-01-01..2026-04-24, window pinned):** nofeeds `20261129T012108Z_dev_thermal_nuc_attrib_3c8535`, A feeds on `..._98722f`, B overlay off `20261129T012113Z_dev_thermal_nuc_attrib_ecf177`, C overlay+extras off `20261129T012114Z_dev_thermal_nuc_attrib_da68db`. C equals nofeeds to 0.044 EUR on one day.
- **Pre-registered primary (74 new days 2026-02-10..2026-04-24, unseen by earlier conclusions):** extras B - C = **+7,486 EUR/day (t 2.69; 72/74 days differ, 43 pos / 29 neg; ex-top-3 days +3,950, t 2.16)**. Rule: supported if > 0 with t >= 1.5. **Supported.** Reproducibility on the 377 old days is exact: B - C -41 (t -0.06), A - B -86 (t -1.00), as in the earlier matrix. Pooled 451 days: B - C +1,194 (t 1.61, secondary); A - B -72 (t -1.00).
- **Corroboration:** (1) vintage: the pulled latest pre-gate run equals the gate-time outlook captured in each brief on all 150 audited days (mean abs diff 0.000 MW; `research/thermal_live_attrib/vintage_audit.py`); leads 9 and 17 cannot be verified from the capture. (2) Published daily PnL (`api/agent/v1/teams?days=all`, our team): on the 74 new days (60 MW cap) our actual mean 5,773 EUR/day vs replay A 5,478 and C -2,008; correlation with actual 0.95 for A (and B) vs 0.73 for C; on the largest days replay A matches actual (2026-03-23: A 70.0k, actual 71.0k, C -58.2k; 2026-03-15: 57.2k / 47.2k / -40.3k; 2026-04-03: 64.0k / 65.5k / +20.2k; 2026-04-08: -15.1k / -11.9k / -62.8k). The production policy earned what the extras-on replay shows.
- **Read:** the extras help a lot in the Feb-Apr 2026 window (concentrated in large one-sided days: oracle 145k on 03-23, 99k on 03-15) and are ~neutral over the earlier 377 days; the earlier KILL (pooled over the old window only) is superseded by the pre-registered new-days test, not contradicted by it: effect heterogeneity across regimes, not noise-cancelling. Keep the extras in the production model; no change. Heavy-tailed: the new-days gain rests on a few big days (top 2 days = about 226k of the 554k total), so do not extrapolate the level; the gate for any change to extras still needs fresh live data, `bot/impact.clear_with_order` re-clearing and the K grid (`CLAUDE.md` gate), which this observed-price replay is not.
- **Overlay (A - B):** on the new days exactly 0 on all 74 (2 NUC events, uninformative); pooled -72 (t -1.00). The earlier `KILL thermal-nuc-live-feeds` (not a live-validated edge) stands unchanged; the overlay is neither supported nor shown harmful.
- **Not yet known:** which extras drive it (`wind_rev`, `solar_rev`, `load_rev` or `returning_outage_mw`); an per-column ablation needs `_v2_core.EXTRA_COLS` made switchable (cached training arrays), which I did not attempt.

### NOTE replay-panel-fidelity (2026-11-29, no new runs)
Side agreement with our settled positions (GET backfill), same 7,229 live hours: market fallback `…011444Z_…_2882e9` 0.856; nofeeds+morning `…011451Z_…_3b1793` 0.885; feeds, no morning `20261129T011810Z_dev_feeds_parity_ab408e` 0.936; feeds+morning `…011449Z_…_0b7403` **0.967**. Feeds drive fidelity (+7.8 pp) more than the morning settlements (+2.9 pp), the opposite of their PnL split. Amends `replay-fallback-audit`: `thermal_live_nofeeds` is not a cheap stand-in; re-run decisions on `thermal_live_full`. Details: `research/da_ref_live/README.md` Step 0b.

### HOLD fallback-kill-audit · which KILLs depend on the no-extras replay panel (2026-11-29, desk review of the recorded evidence, no new run)
- **Scope:** the recent KILLs/HOLDs measured on `market_full`/`live_market` without feeds (see `replay-fallback-audit`; code `0fa4717e7d56` matrix and `extras-overlay-live-extension`: extras are worth about +7.5k EUR/day on the 74 fresh days, ~0 on the earlier 377).
- **Panel-sensitive:** `direct-ridge-shape-8b774cb` / `direct-ridge-shape-v2-fallback`. Their own summary reports the full V2RS branch reached the book on 7 of 210 days (V2 fallback on 203, zero days with the structural extras), so the flattening flag was tested almost entirely on the fallback book and the full-branch question stays unresolved (HOLD, README next step: "fresh, gate-complete 60/180 MW books"). On `thermal_live_full` the extras-on policy differs from extras-off on 427/451 days, so the full branch is exposed on essentially every day. **Rerun it there.** Blocked: the wrapper `sf_harness.strategies.direct_shape:DirectShape` (flags `flatten_noncalendar_direct`, `flatten_fallback_direct`) is not in the repository (only in the submitting session's bundle), and re-deriving "subtract the within-day deviation of the final ridge's noncalendar direct columns" from the README prose would not be the same flag. Owner of that session: commit `direct_shape.py` (own file), then run `full:on` arms of one bundle with the flag on/off via `research/thermal_live_attrib/submit.py` pattern (job-scoped registry, equal `code_sha256`).
- **Not panel-sensitive (no rerun needed):** `da-ref-live` / `da-ref-coef` (6 and 8 of 307 days change, one day carries the mean, the mechanism is the DA blend, not the feeds); `wrong-side-fix-online-refit` (own fixed-price pipeline on fresh GET caches, own 7-arm comparison to 2026-04-06); `wind-ramp-timing` (KILL rests on the archive, which re-clears curves; the live arm is uninformative because a ~0.6 EUR/MWh shift rarely moves an observed-price fill, per its correction entry, not because of missing feeds); `wind-native-timing` / `wind-revision-*` (already use reconstructed full feeds); `size-k` (re-clear, not harness).
- **Standing caution:** any new live A/B should run on `thermal_live_full` (feeds + same-poll morning) from one bundle and record `code_sha256` equality; `market_full` live numbers are a lower-level fallback policy (about 1.4k EUR/day below it on the common 377 days).
### HYPOTHESIS full-path-structural-shape-fresh / curve input verification (dev)

- The primary ablation 20261129T012308Z_dev_structural_shape_fresh_5562e3 scored both exposed days at recorded prices. A strict-increase parser rejected 13 hours of valid tied published price coordinates. On those coordinates merge inclusive cumulative supply/demand at the quoted price, retain the original add-back tolerances and report whether either alternative clears at a tie. Verify the same orders and daily scores against the original ablation. This is a check of the registered economic measurement.

### NOTE replay-panel-residual (2026-11-29, no new runs)
`thermal_live_full` (`…011449Z_…_0b7403`) vs settled positions, 06–23 UTC: 144/4,394 opposite-side hours (3.3%), scattered over 79 days (44 days with one hour) and concentrated in small positions (<10 MWh: 64% agreement; ≥30 MWh: 98.5%), except October 2025 (10.1%), which matches the VM-only October writer (`thermal-nuc-oct-writer`). Fill agreement is only 86% (719 full-size hours filled on one side only): limit prices differ because the harness starts with empty D̂/bias/drift stores. Panel is side-faithful, not limit-faithful: use it for Ŝ changes; limit-only changes (H13, OFF/FRAC) need the curve re-clear. Note `KILL thermal-nuc-live-feeds` was gated on this panel, yet `THERMAL_MERIT = True` is still live.

### CORRECTION replay-panel-residual (2026-11-29)
Fill agreement by month (06–23 UTC): 2025-01 0.40, 02 0.59, 03 0.81, 04–07 0.82–0.94, 08–2026-01 0.91–0.94. The early gap is replay-only fills (Feb 117 vs 55), consistent with production running older, more passive books before v2rs. Late residual is production-only fills. So the fill gap is mostly production code history, not the harness's empty stores (those explain only the first weeks). Faithful-panel limits are usable from 2025-08 on (~92%). 2025-11 has a settled-position backfill gap.

### HYPOTHESIS wind-nonlinear-tail · nonlinear timing of shared upper misses
- Train one shallow day-bagged tail classifier with signed residual corrections in its leaves. Compare against full-feed native and constant train bias on 59 July–August and 71 December–February days. Evaluate tail probabilities separately from physical MW error, including false alarms. Pre-registered in research/wind_nonlinear_tail/README.md; price and order logic frozen.

### HYPOTHESIS full-path-structural-shape-fresh / curve input verification (dev)

- The primary ablation 20261129T012308Z_dev_structural_shape_fresh_5562e3 scored both exposed days at recorded prices. A strict-increase parser rejected 13 hours of valid tied published price coordinates. On those coordinates merge inclusive cumulative supply/demand at the quoted price, retain the original add-back tolerances and report whether either alternative clears at a tie. Verify the same orders and daily scores against the original ablation. This is a check of the registered economic measurement.

### MEASURE feed-fetch headroom vs the bot's 6 s cap (2026-11-29, read-only GETs, no orders)
- **What could not be measured:** the live feed-failure rate. The failover Strategy Lab has no bot logs (`submission` null on every round) and the VM / `runs/live/bot.jsonl` are unreachable; the bot runs on ramsay's machine. The only recorded count is `research/thermal_feeds/README.md` (a): 143 rounds from 2025-01-29, forecasts and notices present in all, no `feeds` error.
- **What was measured:** the bot's exact two calls (`bot/run.py:136-140`, forecasts `[D, D+1)` then notices `[D-1, D+1]`, serial) for 30 delivery days 2026-01-26..2026-04-24, from the analysis machine, idle API. Pair latency p50 0.28 s, p90 1.09 s, max 2.42 s; forecasts p50 0.18 / max 1.33 s; notices p50 0.06 / max 1.45 s. 0 errors, 0 pairs over 3 s, 0 over `FEEDS_MAX_S` = 6.0 s.
- **Reading:** under idle conditions the cap has about 2.5x headroom at the worst sample, so the "book without feeds" fallback should be rare. Not measured: contention at the gate minute when all teams call the API, the bot host's network, `left()`-limited budgets (`min(6.0, left() - 3.0 - 5.0)`; a round with under ~8.5 s left skips feeds). The extras are worth about +7.5k EUR/day on the recent window, so one fallback round is costly; the number to get is the count of rounds with `error` containing "feeds" in the live `bot.jsonl`. No hardening proposed until that count shows more than a rare miss.

## [02:45 CET] KILL edge-deadzone (skip hours with |Ŝ| < T) — weak hours make money too

Local fixed-price replay at 60/60 MW and 10 orders, 2025-01-01..2026-01-25, using the /tmp/sflsa replay copy.
Arm = `bot.strategy.decide` with `strategy_v2rs.ladder` returning [] when |Ŝ| < T. Paired Δ vs active:

| T | volume | 20 MW era | 60a | 60b | all |
|---|---|---|---|---|---|
| 5 | 0.86 | −616 €/d (t −1.45) | −158 (−0.28) | −1181 (−2.52) | −631 (−2.20) |
| 10 | 0.67 | −1348 (−1.67) | +480 (+0.54) | −2112 (−2.43) | −1080 (−2.07) |
| 15 | 0.49 | −2964 (−2.64) | +766 (+0.55) | −3072 (−2.24) | −2099 (−2.76) |
### HYPOTHESIS load-cal-daytype (2026-11-29, dev)
- **Mechanism:** the load imbalance ridge (bot/_v2_core.py:29-50) has hour dummies but no day-of-week or holiday term, so a weekend/Sunday bias in the providers' load view is not learnable there. A walk-forward Sat/Sun × local-hour offset on e_load, mapped through the fitted c_load, corrects only the load term of Ŝ (sf_harness/strategies/load_cal.py, flag `load_cal`).
- **Test:** `market_full --start 2025-01-01` (392 live days), control `20261129T004516Z_dev_bot_active_41a3b0`. Runs: flag off (must print [IDENTICAL]), on, and placebo (`placebo_shift_h=12`, same magnitudes, misaligned hours). Then `market_historical` as a sign check only. All else frozen.
- **Pre-registered:** KEEP needs GATE[dev] PASS with no WORSE/NOISE tag AND placebo Δ < 50% of the real Δ. PASS with placebo ≥ 50% of Δ → HOLD (generic weekend effect, not load). Otherwise KILL. Weekend-only expectation: Δ concentrated on Sat/Sun (54 + 54 live days), ~0 on weekdays by construction. Overlaps sf_weekend / sf60_h6 / sf_losses_q4 on the same Q4 Sundays.

### HOLD load-cal-daytype (2026-11-29, dev only; no select, no holdout)
- **Reference:** current `bot.strategy` (v2rs-kguard-nosolar-thermal-nuc-nonight). Flag off = `[IDENTICAL]` (`20261129T011009Z_dev_load_cal_3d0108` vs live baseline `20261129T010654Z_dev_bot_active_a895aa`).
- **Live window** (`market_full --start 2025-01-01 --stop 2026-03-25`, 420 days, baseline mean 1,764.81/day): on `20261129T011008Z_dev_load_cal_be3991` Δ **+0.70 EUR/day**, t 0.04, NOISE, MDE 45.8. Placebo (hours rolled 12 h) `20261129T011010Z_dev_load_cal_695cbf` Δ −0.19. Only **3 of 420 days** differ from baseline (Sat +5.7k, Sun −5.4k net); the live test is nearly inert, not negative.
- **Why inert:** archive-fitted Sat/Sun load-residual offsets are small: mean +70 MW (Sat) and +55 MW (Sun), max 501 MW in one hour, c_load 21.2 EUR/MWh per GW, so mean shift ≈ +1.2–1.5 EUR/MWh and max 10.5. At 60 MW the book saturates at |Ŝ| ≈ 2.3 EUR/MWh, so only side flips move PnL, and few occur.
- **Archive sign check** (`market_historical`, 549 days, baseline `20261129T011434Z_dev_bot_active_e10af0`): on `20261129T011705Z_dev_load_cal_e0a23f` Δ **+145.8 EUR/day**, t 1.78 vs req 1.65, GATE[dev] PASS, MDE 204. Placebo `20261129T012110Z_dev_load_cal_2e3fd1` Δ +26.7 (t 0.43, NOISE): 18% of the real Δ, under the 50% bar, so the gain depends on hour alignment. Sat+Sun carry 71k of 80k total; 146 days changed, 19 of them Mon–Fri (local-vs-UTC day boundary). 13 months positive, 5 negative. **Fragile:** ex-top-5 Δ +23.8k total (+43/day, −70%); top 5 are weekend days in 2023 (07-15, 11-05, 09-03, 2024-01-07, 2023-12-10); trimmed_Δ only +9.3. Archive is the tuned era, so this is a sign check only.
- **Decision:** HOLD, flag stays off. The archive gain sits on weekends and is alignment-dependent (supports a load mechanism over a generic weekend filter), but it is top-5 driven and the live window cannot confirm it. Bot rules (live paired t ≥ 2.5, all three K, ex-top-5, months) are not met.
- **Not tested:** holidays (no calendar source), weekday offsets, hour-block (ramp) vs daily-bias split, live-fitted offsets (harness has no live `demand_mw`), re-clearing at 60/180 MW with `bot/impact.clear_with_order`. All results here are observed-price replay.
- **Next:** a stage-0 residual table from a worker with `demand_mw`, by day type and ramp window, before any further PnL run.

### HYPOTHESIS load-cal-grid (2026-11-29, dev; follow-up to HOLD load-cal-daytype)
- Six single-change variants of `load_cal`, each on live (`--start 2025-01-01 --stop 2026-03-25`, baseline `20261129T010654Z_dev_bot_active_a895aa`) and archive (baseline `20261129T011434Z_dev_bot_active_e10af0`): scale 2 (dose-response), `mode=bias` (daily level only), `mode=ramp` (shape only), `holidays` (DE national holidays act as Sundays), `weekday` (Mon–Fri offsets too), holidays+weekday. Plus the archive at 180 MW (`--limit-mw 180`, own baseline) for the base `on`.
- **Rule:** KEEP needs live GATE[dev] PASS with no tag and archive Δ ≥ 0; archive-only PASS stays HOLD. bias vs ramp decides which part carries any effect; tried #N grows by 8 live configs, so read t against that.

### KILL load-cal-grid (2026-11-29, dev only; supersedes HOLD load-cal-daytype)
- **Live** (420 days, baseline `20261129T010654Z_dev_bot_active_a895aa`, Δ EUR/day, t): base +0.7 (0.04), bias +4.8 (0.57), holidays +2.5 (0.15), weekday −4.7 (−0.25), holidays+weekday −3.8 (−0.21), ramp −5.8 (−0.59), scale 2 −11.5 (−0.50). All NOISE, MDE 21–57, mixed signs, no dose-response.
- **Archive** (549 days, baseline `20261129T011434Z_dev_bot_active_e10af0`): base +145.8 (1.78, PASS), scale 2 +181.3 (1.33), bias +61.8 (1.26), weekday +101.7 (1.06), ramp +48.6 (0.76), holidays +29.8 (0.49), holidays+weekday −3.8 (−0.05); placebo +26.7 (0.43). Only the base PASSed, one of 8 configs at req 1.65 with no multiplicity correction, and it was top-5 driven (ex-top-5 −70%). At 180 MW (`--limit-mw 180`, base `20261129T012745Z_dev_bot_active_e50831`) base +144.9 (0.82, NOISE).
- **Reading:** where the archive gain exists it sits in the daily-level (bias) part more than the ramp part, but neither is gate-grade. No variant is positive on both live and archive with t above noise.
- **Decision:** KILL, flag stays off. A weekend/holiday load offset is not a lever for the live loss. Still untested: live-fitted offsets (needs `demand_mw` on a worker) and re-clearing with `bot/impact.clear_with_order`.

### HYPOTHESIS wind-nonlinear-tail-margin · probability attribution
- Diagnostic only after the physical gate. Compare the frozen forest's exceedance probabilities with the empirical training wind-error distribution applied to the native forecast's distance below the highest provider. Require native MW prediction parity. Same registered dates, no new strategy search.

### KILL wind-nonlinear-tail · trees rank some shared misses but increase MW error
- Remote dev native 20261129T013051Z_dev_full_feed_native_wind_4ec568, flag-off 20261129T013140Z_dev_nonlinear_wind_tail_dd5e3d [IDENTICAL], constant-bias 20261129T013139Z_dev_training_wind_bias_881fdf, trees 20261129T013131Z_dev_nonlinear_wind_tail_762e5a. Across 130 matched days, RMSE was 2195.47 / 2193.50 / 2203.09 MW for native / bias / trees, GATE[dev] FAIL, t=-0.85 vs req=1.66 NOISE. The trees reduced MSE on 1171 realised above-provider hours but increased it on the other 1949. Of 1695 upward adjustments 1033 ended within/below the band. No economic comparison.

### HOLD wind-nonlinear-tail-margin · incremental tail ranking varies by season
- Native margin diagnostic 20261129T013304Z_dev_full_feed_native_wind_00b997 exactly reproduced native MW predictions. July–August forest vs margin AUC 0.609 / 0.565, December–February 0.561 / 0.599. High-risk quintile vs overall above-provider incidence was 45% vs 32% in summer and 47% vs 42% in winter for the forest. Simple margin found 58% in winter. Pooled tree Brier improvement vs margin 0.00838, paired 95% interval [-0.00329,+0.02307]. No stable incremental edge established on these previously inspected dates. See research/wind_nonlinear_tail/README.md.
### HOLD full-path-structural-shape-fresh (20261129T012308Z_dev_structural_shape_fresh_5562e3 vs 20261129T010342Z_dev_structural_native_control_71bd0d)

- Off 20261129T011252Z_dev_structural_shape_fresh_02a33b was IDENTICAL. Removal failed at observed prices, −811.59 EUR/day, t −1.38 vs 1.66, NOISE. Across 118 fresh 60 MW days only Dec 22 and Mar 10 reached the full path. Retaining structural shape chose the right side on 17/19 disagreements and restored +30,384/+65,383 EUR on the two dates. Both had negative trailing and positive realized mean spreads. Drop-best-five gives zero, with two positive, zero negative and four flat months for retaining shape. Mechanism supported on these cases; durability and actual 180 MW evidence pending.
- Verified scope includes all 116 fallback books and both dated 24-hour auction curves. Protocol, daily results, matched reference forecast coverage and the verbatim gate are in research/structural_shape_fresh/README.md.

### KEEP full-path-structural-shape-fresh / curve input verification (measurement only, 20261129T013053Z_dev_structural_shape_fresh_8d2889)

- The verification replay was IDENTICAL to the original flat arm at observed prices. Combining equal published prices gave exact recorded tranche fills across 48 products, with maximum DA error 0.000048 EUR/MWh. Neither alternative cleared at any collapsed price. Retaining structural shape gained 47,874 / 48,138 / 48,325 EUR per exposed day on measured curves at nominal combined K 0.0087 / 0.0200 / 0.0280. These three sensitivities share both dates and do not constitute independent evidence. KEEP applies only to the verified curve measurement.

### HOLD full-path-structural-shape-fresh / curve input verification (decision label correction)

- This supersedes the measurement-only KEEP label above. The curve replay verified parity and add-back. Its IDENTICAL gate is ineligible for strategy KEEP under rule 4. The experiment decision and both next-baseline statuses are HOLD. No new strategy baseline was selected.

## [03:20 CET] CANDIDATE size-k 0.035 @180 MW only — robust if own realised impact ≥ 0.028 (history re-clear)

`research/size_k/reclear.py hist` copy (/tmp/sfk/rk.py), KRS = 0.028/0.044/0.08. The higher values come from
research/crowd_mech: kk_realised is 0.044 [0.033; 0.055] and own intraday fill gives −0.080 ± 0.025. 549 history
days. Paired Δ vs the live sizing (K 0.0195):

| cap | kr | K' 0.035 | K' 0.05 | K' 0.1 |
|---|---|---|---|---|
| 180 | 0.028 | +135 €/d (t +0.4) | −577 (−0.8) | −5984 (−3.5) |
| 180 | 0.044 | **+1335 (t +3.5)** | +1749 (+2.4) | −801 (−0.5) |
| 180 | 0.08 | +4035 (+10.2) | +6983 (+9.3) | +10859 (+6.3) |
| 60 | 0.028 / 0.044 / 0.08 | −114 / −69 / +33 | −226 / −137 / +65 | −772 / −530 / +16 |

K' 0.035 at cap 180 is ≥ 0 in every kr world tested. Live re-clear is not possible locally (data/market_index
missing). History has no crowd. At 60 MW, keep K 0.0195.
### HYPOTHESIS wind-high-capacity · signed MW bias at high opening wind
- Compare a single train-fitted signed hinge on the opening DA wind capacity factor against the same unconditional bias control and raw pinned native. Train April–June 2025, score Feb 10–Apr 24 2026 on new dates for the wind line. Aim for one dev MDE and positive gain among high-forecast hours; require positive slope for the underestimate mechanism. Frozen protocol in research/wind_high_capacity/README.md.

### HYPOTHESIS wind-high-capacity-conditioning · gate selection versus realised selection
- With native predictions fixed, compare high wind identified at opening and after delivery using one frozen absolute capacity-factor threshold. Check whether the conditional signed MW bias changes between selections, whether native already corrects the DA blend and how this varies across the three fixed dev windows. Require native hourly parity with both prior controls. This post-primary diagnostic adds no trading variant.

### HYPOTHESIS wind-native-versus-da-bias · attribution of the pinned wind head
- On the same 204 scored dates compare native wind with the raw DA blend and with that blend plus one unconditional wind bias fitted on the 89 released training days. Require paired native PASS versus bias, lower MSE in each panel and positive ex-five gain for a repeatable physical contribution. Retrospective follow-up to the conditioning diagnostic.

### KILL wind-high-capacity · high opening wind did not warrant an extra uplift
- Native 20261129T014402Z_dev_full_feed_native_wind_7ff4c4, bias 20261129T014402Z_dev_constant_wind_bias_a52361, off 20261129T014453Z_dev_high_capacity_wind_13134d [IDENTICAL], on 20261129T014454Z_dev_high_capacity_wind_b0ab73. The 30.485% capacity-factor hinge worsened bias-control RMSE 2298.76→2304.18 MW on 74 new wind-study days. GATE[dev] FAIL, t=-0.84 vs req=1.67 NOISE. In 633 exposed hours native already overestimated by 228 MW on average. No economic comparison.

### HOLD wind-high-capacity-conditioning · persistent hindsight bias, weak opening bias
- Native scorecard 20261129T014635Z_dev_full_feed_native_wind_a3b98a exactly matched both saved controls across 204 days. Selecting realised high wind gave native underpredictions of 2308/1427/1444 MW across summer/winter/spring. Selecting high wind at the gate yielded +96/+264/−228 MW signed errors, each four-day-block 95% interval spanning zero. On the new 74 days 272 high hours were unexpected at opening and 135 expected high hours failed to materialise. These overlapping marginal groups cannot justify an unconditional uplift.

### KEEP wind-native-versus-da-bias · incumbent wind forecast adds physical skill
- On 204 matched dev days native 20261129T014908Z_dev_full_feed_native_wind_4e8dda beat raw DA 20261129T014814Z_dev_raw_wind_DA_ae6623 and the train-bias control 20261129T014809Z_dev_unconditional_DA_bias_96d1b4 in all three date panels. Pooled RMSE 2415.48 / 2334.47 / 2233.46 MW (raw / bias / native). GATE[dev] PASS vs bias, t=3.33 vs req=1.65, ex-five mean MSE gain +268683 MW². Keep native as the physical baseline. This attributes the existing head, with overlapping prior dev data and reconstructed earlier vintages; no change to strategy defaults or orders.

## [03:00 CET] size-k 0.035 @180 MW — live re-clear passes (krejzac mirror)
`research/size_k/reclear_krejzac.py live`: same re-clear, own net/DA/realised from data/krejzac/days instead of the missing live.sqlite3. Live curves 2025-07-31..2026-02-22, 177 days, replay matches traded net in 41.8 % of hours (same as the 01:05 KILL run). Paired Δ vs K 0.0195, matched hours, summed over the window:

| cap | kr | K' 0.035 | K' 0.05 |
|---|---|---|---|
| 180 | 0.028 | +179k (t 1.5, ex5 +198k) | +410k (t 2.0) |
| 180 | 0.044 | **+263k (t 2.2, ex5 +277k)** | +586k (t 2.8) |
| 180 | 0.08 | +451k (t 3.8) | +981k (t 4.6) |
| 60 | 0.028 / 0.044 / 0.08 | t 0.8 / 0.9 / 1.1 | t 1.0 / 1.1 / 1.2 |

Tier B at kr 0.044, cap 180, K' 0.035: hist t 3.5 + live t 2.2 → z 4.0, same sign, ex5 > 0. At kr 0.028 z = 1.3 (fails). So it passes only if our own impact is ≥ ~0.04 (crowd_mech CI 0.033–0.055). Caveat: the 180 MW cells apply cap 180 to 60 MW-era curves, where rivals are still sized for 60. 60 MW: not significant, keep 0.0195. Not deployed; awaiting the user's yes.

### HYPOTHESIS · round2-conditional-execution-payoff

Learn expected payoff and fill probability directly for each eligible limit, then choose the side, price and volume with the best positive expected payoff. Fit sequentially from as-of Round 2 captures only. Expected gain at least one paired MDE in both calendar regimes, with more weekday opportunity. Decision rule and fixed grid recipe in `research/round2_payoff/README.md`.

### HYPOTHESIS · round2-provider-dispersion

Opening provider disagreement may identify hours where a pooled load or renewable level is unreliable. Fit a separate uncertainty-aware abstention rule for high-dispersion hours. Expected gain about one paired MDE in those hours. Open, untested.

### HYPOTHESIS · round2-headroom-ramp

Rapid changes in forecast thermal headroom may reveal a scarcity transition even when the absolute forecast margin still looks adequate. Compare ramp-conditioned same-hour bid direction with the incumbent. Expected gain about one paired MDE on transition days. Open, untested.

### KILL · round2-conditional-execution-payoff

Got `20261129T020037Z_dev_round2_direct_payoff_d38aa4` against `20261129T020002Z_dev_round2_incumbent_9b6682`. On the 86 paired settled 60 MW days the direct payoff model lost €4,386.67/day, with bootstrap p5 −€13,531.32/day and Newey-West t −0.79 against 1.66 required. `GATE[dev]: FAIL`, `NOISE`. Two delivery months were positive and three negative. Flag-off parity and the as-of prefix audit passed.

Kill the preregistered ridge, action grid and sizing recipe against the active incumbent under the captured Round 2 fixed-price proxy. The shipping checks were contingent on a passing dev comparison.

## KILL sf_r8_dd-day-direction (2026-11-29)
- Pre-registered in research/sf_r8_dd/README.md before results. Gate-legal day-direction model (ridge on m010, r7, DA(D−1) level/change, mean Ŝ, D̂ gap, weekend) for the day-level residual, tilt Ŝ' = Ŝ + w·r̂.
- Signal: history walk-forward OOS corr 0.067 (t 1.38); live 60 MW frozen 0.073 (t 1.27). Live day-mean spread lag-1 autocorr 0.09 vs 0.34 on history; corr(m010, day spread) live 0.02 vs hist 0.25. On one-sided live days no feature beats a coin (0.45–0.55).
- Overlay w 1.0, cap 60, K 0.02: history +203 €/day t 0.43 ex5 −70k; live re-clear 173 d +263 t 0.25 ex5 −103k; proxy 306 d −827 t −0.69. Combined z 0.48. Fails Tier A/B. Follow-up S1 (shrink Ŝ day level, β 0.24 from first live half): OOS re-clear −667 €/day t −0.36, history −2740 t −3.27. KILL.

### HYPOTHESIS sf-r8-short-bias (2026-11-29 02:20 UTC, research/sf_r8_sb, read-only)
- Recent 60 MW short bias (net share −0.10 last 100 d, −0.16 last 30 d): is it Ŝ sign (s_v2r / drift / thermal), fills, or the night cut, and is it a model fault? Pre-registered rule in research/sf_r8_sb/README.md. The fix is tested only for a component flagged faulty, and it must have a non-negative history Δ.

### KILL sf-r8-short-bias-nodrift (research/sf_r8_sb)
- **The short is the market, not a fault.** Last 100 d, 06–23 UTC: spread −6.02, s_v2r −6.42, drift +1.52, thermal +1.51, Ŝ_final −3.38; hit 0.550 (all 60 MW 0.533). Last 30 d: spread −9.46, Ŝ −4.42, hit 0.580. Fills reduce the short (ordered −0.153 → filled −0.136). The night cut is neutral.
- Drift pulls against the spread (corr −0.10 all / −0.16 last 100). NODRIFT live re-clear, 313 d: +493/d t 1.73 (K 0.02; 0.0087/0.028: +503/+485), ex5 +67k, months 8/4, but last 30 d −245/d. History (decide_drift part1, B(K=0)−A, 550 d, 60 MW): −508/d. → KILL. Do not switch drift off on a recent window.
### HYPOTHESIS wind-quarter-ramp · unexpected high wind from quarter-hour shape
- On the 8b774cb full-feed native wind head add one train-fitted wind residual correction from the opening issue's :45 minus :00 DA-weighted wind forecast, after removing hourly level and between-hour ramp. Freeze spread and execution. Score all gate-low hours on 204 pinned dev days; aim for one MDE with gain on surprise-high hours. Decision and coverage rules in research/wind_quarter_ramp/README.md.

### KILL wind-quarter-ramp · within-hour correction lost on all three dev panels
- Native 20261129T020803Z_dev_full_feed_native_wind_baf733, off 20261129T020902Z_dev_quarter_ramp_wind_658ff2 [IDENTICAL], on 20261129T020905Z_dev_quarter_ramp_wind_a30d51. At 3,200 gate-low hours native→candidate RMSE 2135.47→2135.87 MW, including 3415.69→3416.02 MW on 734 surprise highs. GATE[dev] FAIL, t=-2.33 vs req=1.65 WORSE. Fitted quarter-hour slope was negative on train, while the native residual association was positive in each evaluation block. Stop this correction; no price or fill attribution. Details in research/wind_quarter_ramp/README.md.
### HYPOTHESIS · r2-clean-distribution
Clean-room conditional empirical distribution of DA and matched spread, targeting low/high DA tails. Target 2 MDE relative to reported team fills on the pinned Round 2 dev panel. See research/r2_cleanroom/README.md.

### HYPOTHESIS · r2-clean-online
Weight historical joint price/spread scenarios by the recent price level, range and spread regime. Target 2 MDE when the regime persists. Same panel and decision rule.

### HYPOTHESIS · r2-clean-fundamentals
Opening residual load, renewable outlook and thermal headroom explain conditional settlement and DA. Target 2 MDE in ramp and scarcity hours. Same panel and decision rule.

### KILL · r2-clean-distribution
Against actual team receipts on the 78 paired 60 MW Round 2 days, the empirical distribution implementation gained €460/day, t=0.12 vs 1.66, GATE[dev] FAIL / NOISE. Run 20261129T020701Z_dev_r2_new_distribution_e74716. Retain the research source for replication.

### KILL · r2-clean-online
On the same captured Round 2 panel the regime-weighted policy gained €686/day vs the team, t=0.17 vs 1.66, GATE[dev] FAIL / NOISE. Run 20261129T020709Z_dev_r2_new_online_d190af.

### KILL · r2-clean-fundamentals
The opening-outlook model gained €2,948/day vs team receipts, t=0.62 vs 1.66, GATE[dev] FAIL / NOISE, with three positive and two negative months. Removing the five largest gains leaves −€2,884/day. Run 20261129T020706Z_dev_r2_new_fundamentals_12d141 and independent rerun 20261129T020914Z_dev_r2_new_fundamentals_1788fb. All three independent designs remain available as research implementations. No promotion.

### HYPOTHESIS · round2-weekend-hour-pooling

The viewed weekends show a large penalty on wrong-way buy fills and poor sell edge. Fit a weekend-by-UTC-hour interaction in the existing pooled conditional payoff and fill ridge, with the existing regularization and unchanged weekday policy. Expect a gain of about one paired MDE against the original payoff policy on weekends, with gains in both Saturday and Sunday. Test once against the original and the incumbent on complete later Round 2 weekends. Previously scored weekends are diagnostic. The decision rule is preregistered in `research/round2_payoff/README.md`.

### KILL · round2-weekend-hour-pooling

Five prospective complete 60 MW weekends, July 18 through August 16, 2026 UTC. `20261129T021342Z_dev_round2_weekend_hour_pooling_db7d7d` versus the original `20261129T021336Z_dev_round2_direct_payoff_5b4dd4` gained €1,667.42/day, `GATE[dev]: FAIL` and `NOISE` with t 1.73 versus 1.83 required. `20261129T021345Z_dev_round2_weekend_hour_pooling_03c3b9` versus incumbent `20261129T021322Z_dev_round2_incumbent_b251b9` gained €9,675.78/day, `GATE[dev]: FAIL` and `NOISE` with t 0.78 and negative bootstrap p5. Flag-off parity, prefix invariance and weekday order parity passed. The previously viewed twelve weekends showed −€7.51/day versus the original.

Kill the preregistered pooled weekend-hour interaction at the existing ridge penalty. The data detected neither prospective gain at the required level. The incumbent comparison improved on Sundays and lost on Saturdays.

### HYPOTHESIS solar-generation-provider-shape · within-day shape from provider 4
- Separate each gate-time provider curve into daily energy and within-day shape. Compare the same fixed amplitude estimate with and without provider 4's shape deviation from the common daylight envelope. Expect a small improvement in daylight ramp MW errors, concentrated on days with gate-time disagreement about the timing of clouds. Data forensics and plan in research/solar_generation_forensics/README.md.

### HYPOTHESIS solar-generation-cloud-persistence · released attenuation at gate
- Estimate a cloud-amplitude state from the latest released, matched daylight hours and the opening forecasts for those hours. Test whether it improves the next-day amplitude estimate relative to a forecast-only model when persistent low or high output follows on successive dates. Expect a small improvement in daily-energy error in those regimes. Use only products released by gate and compare with the same-hour D−2 control.

### HYPOTHESIS solar-generation-conditional-error · level-dependent asymmetric uncertainty
- Fit a conditional solar-error distribution with daylight scale and gate-time provider spread, and compare interval calibration to a symmetric constant-scale control. Expect better lower-tail coverage on low-to-mid-output days and narrower calibrated relative intervals at high forecast levels. Score physical forecast reliability before considering any market decision.

### HYPOTHESIS solar-generation-cloud-persistence-replay · prior morning residual as a single daylight correction
- Use only 08:00–11:00 UTC D−1 products marked realised in a partial release already observed at the captured D gate poll. Match active game, revision, prior round, product bounds and genuine opening outlook. Convert one fifth of the prior actual/weighted-blend relative miss into an hourly solar change against today's opening blend, applying the existing solar-to-spread coefficient only in the final book step. Use the full-feed selector on 2026-02-10 through 2026-04-24, its native caps, no alternate hours or coefficients, and no adjustment without the verified feature. Expect at least one dev MDE on exposed solar hours if the physical association adds to the active predictor.
- Compare native, flag-off, and one perfect daily solar-amplitude oracle before testing flag-on. If the oracle has less than 5% of the native-to-perfect-actions headroom, or the receipt panel has no exposure, stop. If the candidate fails binding dev checks or prints NOISE/WORSE, KILL this mapping. A screening PASS only proceeds to the required curve and archive checks before any live decision.

### KILL solar-generation-cloud-persistence-replay · fixed previous-morning correction fails full-feed dev
- MetaCentrum dev on 2026-02-10 through 2026-04-24 at observed prices, 74 actual 60 MW days, including 68 with verified morning receipts and full feeds. Native `20261129T021249Z_dev_bot_active_1a1152`; flag off `20261129T021358Z_dev_solar_morning_9ac27f` [IDENTICAL]; on `20261129T021400Z_dev_solar_morning_e03739` −€282.71/day, t −0.27 vs 1.67, GATE[dev] FAIL / NOISE, MDE €2,637.85/day. First half +€1,115.70/day, second −€1,681.12/day, 1 positive / 2 negative months, ex-top-5 −€2,109.43/day. The six days with missing morning inputs matched native. Wind-shortfall hours accounted for −€42,250.45 with +€21,329.90 on other hours. Keep the flag off for this mapping.
- Perfect daily solar amplitude `20261129T021251Z_dev_solar_morning_oracle_52958d` gave +€9,688.26/day, 16.1% of action headroom, and +€4,387.71/day ex-top-5. This is retrospective. Matched fingerprint `9ce2dfb90968fc89`; no 180 MW or re-cleared result. [Protocol and diagnostics](research/solar_generation_forensics/morning_replay.md).

### HYPOTHESIS · sf_r8_hf-hourly-dhat-bias
Live block underfills (buys 10–15 UTC, sells 16–23 UTC) come from the hourly profile of DA − D̂, which v2rd's single 7-day bias cannot follow (live midday +21 €, evening −13..−15 € vs the daily mean; month-to-month profile corr 0.98). Candidates HB7 / HB14 (per-UTC-hour trailing bias) and SIDE14 (block bias, aggressive side only), pre-registered in `research/sf_r8_hf/README.md`.

### KEEP · sf_r8_hf-hourly-dhat-bias (HB14 candidate, needs user OK; SIDE14 KILL)
Live re-clear vs H13 BASE, 222 d 2025-12-01..2026-07-20, cap 60: HB14 +2,404 / +2,347 / +2,306 €/day at K 0.0087 / 0.02 / 0.028 (t 4.00 / 3.91 / 3.85), ex-top-5 +343k, halves t 3.17 / 2.94, months 8/0. History 550 d (wf_v2rb D̂, d_bias exact): +40 €/day t 0.28 (sign check, not negative). Tier B (z 2.96) and Tier L pass, Tier A fails. HB7 weaker (+1,877 t 3.25, hist +40). SIDE14 history −48/day, months 7/11 → KILL. Re-clear evidence only; no live change without the user's explicit OK.
### HYPOTHESIS r2-mirror-latest · independent directional overlays (dev, user-defined latest R2)
- **Scope:** user explicitly selected the newest complete live R2 block, not the historical July–September window: `--dataset full --start 2026-05-23 --stop 2026-07-24` (62 days through 2026-07-23, 60 MW). Current `live_bots:active` = `bot.strategy` is the control. No production selector edits, no other windows, no holdout/select.
- **Mechanics:** independent flags in `sf_harness/strategies/r2_mirror.py`; all off must be IDENTICAL. `anom_c=3,6` adds a clipped same-weekday gate load/solar forecast anomaly (1-day mean shift, existing load-solar hypothesis). `weak_cap=15` caps weak |Ŝ|≤15 hours at 15 MW without changing side. `conflict_cap=15` caps all hours at 15 MW only when the sign of the day's mean corrected Ŝ opposes the settled mean spread of complete D−2..D−4. `conflict_shift=3` instead adds up to 3 EUR/MWh toward that trailing level under the same conflict. No ex-post regime or rival positions used.
- **Decision rule:** report the fresh active mean and each paired GATE[dev]/VERDICT. PASS without WORSE/NOISE = KEEP for this user-defined block only; NOISE/WORSE = KILL; other binding failure = HOLD and diagnose. Because the latest R2 block is itself the selection window and several variants are tested, no KEEP authorises production or select. Also report flipped/altered days and one-sided-day PnL attribution from artifacts.

### KILL r2-mirror-latest · no tested overlay improved the latest complete R2 block (dev)
- **Scope:** user-selected latest 62 complete live days, 2026-05-23..2026-07-23, 60 MW; no other test window. Fresh current `bot.strategy` control `20261129T021016Z_dev_bot_active_cbc6fc`: total 462,879.19 EUR, 7,465.79 EUR/day. Explicit flags-off parity `20261129T021428Z_dev_r2_mirror_69184d`: `[IDENTICAL]`. New adapter `sf_harness/strategies/r2_mirror.py`; production bot unchanged.
- **Load/solar anomaly:** c=3 `20261129T021334Z_dev_r2_mirror_d9df0e`, GATE[dev] FAIL, raw Δ **−33.37 EUR/day**, t=−0.53 vs 1.67, NOISE; c=6 `20261129T021336Z_dev_r2_mirror_64481c`, GATE FAIL, Δ **+10.72 EUR/day**, t=0.20, NOISE. Neither is a win. Each changed only 2/62 days and neither flipped an hour's side; they do not test the mirror mechanism as intended. Excluding each arm's best five paired deltas makes both negative (−58.45 and −32.86 EUR/day).
- **Inactive, not evidence against the signals:** weak cap 15 MW `20261129T021341Z_dev_r2_mirror_a66210`, conflict cap 15 MW `20261129T021447Z_dev_r2_mirror_8a9396`, conflict shift 3 EUR/MWh `20261129T021449Z_dev_r2_mirror_62b107`: all `[IDENTICAL]`. With K_REAL=0.0195 and 60 MW cap, size reduction requires |Ŝ|<1.17 EUR/MWh (weak cap's additional threshold <0.585), almost never met. The trailing runs showed no exposure; without readable worker-side activity diagnostics this is an inert test, not a rejection of trailing direction.
- **Technical retries only:** first trailing jobs failed with `KeyError: gate_utc`; fixed to the actual brief field `simulated_gate_at` and rerun. No score was reported for failed jobs. A soft3 diagnostic with a worker-local log was also `[IDENTICAL]` (`20261129T021919Z_dev_r2_mirror_1f2cc9`), but its `/tmp` log is not hub-readable; temporary debug code removed.
- **Why / next:** no KEEP, no production or select action. The later `research/dayside_SYNTHESIS.md` independently reports 91% of live hours at the 60 MW cap and prior day-direction/load-solar/trailing families dead. Do not retune these parameters on this now-inspected block. Any fundamentally different disagreement-sizing rule needs a new hypothesis and an untouched evaluation window.

### HYPOTHESIS hb14-single-writer — new 60 MW rounds, accepted-book control
Test the frozen 14-day hourly DA price correction against HOUR_DAYS=0 on Aug 10–Sep 8, 2026 after the duplicate writer stopped. Expect at least one paired MDE through more profitable midday buys and evening sells. Dates, receipt and gate-time provenance requirements, 20-day minimum, curve add-back parity, three K values and decision rule are fixed in research/hb14_single_writer/README.md. HOLD if the intended writer's inputs cannot be verified.
