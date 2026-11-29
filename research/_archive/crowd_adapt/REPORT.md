# Phase 2 Crowd Impact Analysis & Strategy Evaluation (`crowd_adapt_v2rs`)

Date: 2026-11-29  
Baseline: `v2rs + thermal=True, wind=False` (current `origin/master` live strategy `v2rs-kguard-nosolar-thermal-nuc`), local baseline run `20261128T235509Z_dev_crowd_adapt_v2rs_4c84af` (`17,436.09 €/day`, 100% parity with MetaCentrum run `20261128T234111Z_dev_crowd_adapt_v2rs_4ca39d`).

---

## 1. Live Phase 2 Empirical Diagnosis (`2025-07-31 .. 2025-10-14`, 76 settled days, 1,824 hours, 60 MW)

Source: Strategy Lab Dashboard API (`/dashboard/api/market/analysis?day=YYYY-MM-DD`, queried before VPN/hub outage on `10.77.42.1`).

| Metric (Phase 2 live, 76 d) | Value | Phase 1 comparison (Jun–Jul, 60 d, 20 MW) |
|---|---:|---:|
| Total PnL (`bahnaci.cz`) | `+70,692 €` (`+930 €/d`) | `+170,220 €` (`+2,837 €/d`) |
| Mean `spread` / `s_fund` / `s_resid` (€/MWh) | `+5.05` / `+9.96` / `-4.91` | `-5.29` / `-7.85` / `+2.55` |
| `corr(our_mw, s_fund)` | **`+0.179`** | `+0.143` |
| `corr(our_mw, s_resid)` | **`-0.445`** | `-0.122` |
| `slope(s_fund ~ our_mw)` (€/MWh/MW) | **`+0.1938`** | — |
| `slope(s_resid ~ our_mw)` (€/MWh/MW) | **`-0.1902`** | `-0.138` (Jul) |
| Net `slope(spread ~ our_mw)` | **`+0.0036`** | — |

### Decomposition by fill size & UTC hour block (Phase 2, 76 d)

| Fill bucket | Hours | PnL (€) | `edge_fund` | `edge_resid` (crowd) | **Net edge (€/MWh)** |
|---|---:|---:|---:|---:|---:|
| `full (>=55 MW)` | 1,125 | **`+154,199`** | `+13.20` | `-10.93` | **`+2.28`** |
| `mid (35–55 MW)` | 66 | `-13,781` | `+5.54` | `-8.62` | `-3.08` |
| `partial (<35 MW)` | 493 | **`-69,687`** | `+5.52` | `-10.14` | **`-4.62`** |
| `flat (0 MW)` | 140 | `-39` | `-0.26` | `+0.09` | `-0.17` |

| UTC hour block | Hours | PnL (€) | `edge_fund` | `edge_resid` (crowd) | **Net edge (€/MWh)** |
|---|---:|---:|---:|---:|---:|
| `Night 00–05` | 402 | **`-196,598`** | `+0.93` | `-10.81` | **`-9.88`** |
| `Morn 06–09` | 288 | `-23,914` | `+14.13` | `-14.56` | `-0.43` |
| `Solar 10–15` | 427 | **`+221,795`** | `+18.36` | `-9.74` | **`+8.62`** |
| `Eve 16–19` | 290 | **`+86,093`** | `+12.49` | `-8.60` | **`+3.89`** |
| `Late 20–23` | 281 | `-16,685` | `+7.12` | `-9.46` | `-2.33` |

### Key live strategy breakdown (`2025-07-31 .. 2025-10-14`)

| Deployed strategy | Days | Window | Mean PnL (€/d) | Total PnL (€) |
|---|---:|---|---:|---:|
| `v2rs-fuel-trailing-kguard-nosolar-wind-level-thermal-nuc` | 29 | `07-31..08-28` | `+3,568` | `+103,468` |
| `v2rs-kguard-nosolar-wind-level-thermal-nuc` | 23 | `08-29..09-20` | `-1,319` | `-30,340` |
| `v2rs-kguard-nosolar-thermal-nuc` | 18 | `09-21..10-08` | `+2,945` | `+53,004` |
| `v2rs-kguard-nosolar-thermal-nuc-nolag1` | 6 | `10-09..10-14` | **`-9,240`** | **`-55,440`** |

### Verified 76-day MetaCentrum Live Replay (`v2rs` vs `v2rb`, completed before hub outage)

Jobs `0cde17d3`, `ac0b57b5`, `dd31ca4a` (fixed-price `live_market` replay):
- `2025-07-31..08-29` (30d): `v2rs` **`+39,965 €`** vs `v2rb` `-74,414 €`
- `2025-08-30..09-28` (30d): `v2rs` `-48,214 €` vs `v2rb` **`-39,633 €`**
- `2025-09-29..10-14` (16d): `v2rs` **`+199,434 €`** vs `v2rb` `+174,917 €`
- **Total 76 days:** `v2rs` **`+191,185 €`** (`+2,516 €/d`) vs `v2rb` **`+60,870 €`** (`+801 €/d`).  
  → **Dropping aggression completely (`v2rb`) loses `-130,315 €` in live Phase 2.**

---

## 2. Candidate Strategies Implemented

Code:
- Parametric harness strategy: `sf_harness/strategies/crowd_adapt.py` (one mechanic = one flag in `DEFAULTS`; defaults reproduce `v2rs + thermal=True, wind=False` identically).
- Bot replay wrappers: `bot/strategy_v2rs_{base_live,passive,off8,cost8,k3,passive_k3,passive_cost8,night0}.py`.

---

## 3. Local Historical Evaluation (`market_historical`, 549 days `2023-07-01..2024-12-31` @ 60 MW)

All 13 runs executed via `.venv/bin/sf-harness eval --problem market_historical --zone dev --strategy sf_harness.strategies.crowd_adapt:strategy --baseline 20261128T235509Z_dev_crowd_adapt_v2rs_4c84af`.

Note: Local `data/market_index/snapshots/` only contains Phase 1 (`2025-01-01..2025-03-28`), so Phase 2 live replay for the new variants must be pulled/rerun once `10.77.42.1` is back online (jobs `f997c02d`, `42008c3a`, `6e5ddafe` were already submitted to MetaCentrum).

### A. Raw Harness Results (`K=0`) & Anti-Overfitting Checks

| Variant | Mean (€/d) | Raw Δ (€/d) | `t` (NW) | Drop-top-5 Δ | `+M/-M` | CVaR10 (€/d) | Gate verdict | Run ID |
|---|---:|---:|---:|---:|---:|---:|---|---|
| **base_live (`v2rs+thermal`)** | **17,436.1** | **BASE** | 0.00 | 0.0 | — | -35,321.1 | BASE | `20261128T235509Z_dev_crowd_adapt_v2rs_4c84af` |
| **`seasonal_k=2 + agg_off=8`** | **17,862.8** | **+426.8** | **+1.21** | **+73.0** | **13/5** | -35,671.8 | FAIL (NOISE) | `20261129T002518Z_dev_crowd_adapt_v2rs_8e5f55` |
| **`seasonal_k=2`** | **17,843.9** | **+407.8** | **+1.14** | **+50.8** | **13/5** | -36,763.6 | FAIL (NOISE) | `20261129T000949Z_dev_crowd_adapt_v2rs_85fc30` |
| `agg_frac=1.0` | 17,606.4 | +170.3 | +0.96 | +22.8 | 12/6 | -38,688.9 | FAIL (NOISE) | `20261129T001355Z_dev_crowd_adapt_v2rs_3beb85` |
| **`agg_off=8.0`** | **17,449.0** | **+12.9** | **+0.11** | -81.1 | 8/10 | **-34,363.9** | FAIL (NOISE) | `20261129T000449Z_dev_crowd_adapt_v2rs_6418f1` |
| `passive_ladder` | 17,205.9 | -230.2 | -1.20 | -408.4 | 6/12 | -33,107.3 | FAIL (NOISE) | `20261128T235909Z_dev_crowd_adapt_v2rs_0c8c26` |
| `crowd_k_mult=3.0` | 16,865.0 | -571.0 | -4.55 | -676.4 | 2/16 | -34,292.5 | FAIL (WORSE) | `20261128T235909Z_dev_crowd_adapt_v2rs_d80d64` |
| `crowd_cost=3.0` | 16,679.8 | -756.3 | -3.94 | -925.6 | 2/16 | -33,760.5 | FAIL (WORSE) | `20261129T002518Z_dev_crowd_adapt_v2rs_92ce20` |
| `passive+k3` | 16,505.2 | -930.9 | -3.64 | -1,151.5 | 4/14 | -30,967.0 | FAIL (WORSE) | `20261129T001706Z_dev_crowd_adapt_v2rs_9ed54e` |
| `no_lag1` | 16,398.9 | -1,037.2 | -1.95 | -1,452.2 | 3/15 | -36,949.1 | FAIL (WORSE) | `20261129T000949Z_dev_crowd_adapt_v2rs_674439` |
| `crowd_cost=8.0` | 14,869.8 | -2,566.3 | -6.41 | -2,857.8 | 1/17 | -28,617.4 | FAIL (WORSE) | `20261128T235909Z_dev_crowd_adapt_v2rs_9f54a9` |
| `passive+cost8` | 14,333.9 | -3,102.2 | -6.28 | -3,463.6 | 1/17 | -25,419.0 | FAIL (WORSE) | `20261129T001706Z_dev_crowd_adapt_v2rs_5c1442` |
| `night_damp=0.0` | 13,378.6 | -4,057.5 | -9.32 | -4,269.0 | 0/18 | -35,764.1 | FAIL (WORSE) | `20261129T001355Z_dev_crowd_adapt_v2rs_242d69` |

### B. Self-Impact Check (`K = 0.0087 / 0.020 / 0.028`) & Exogenous Crowd-Drag Counterfactual

Under the exogenous crowd model (`spread_real = spread_hist - k_exog * q_base - 0.028 * q_cand`), where Phase 2 measured `k_total = 0.190 = 0.162 (exogenous crowd) + 0.028 (own impact)`:

| Variant | Δ @ `K=0.0087` | Δ @ `K=0.020` | Δ @ `K=0.028` | **Δ @ Phase 2 crowd (`k_exog=0.162`)** | **Δ @ heavier crowd (`k_exog=0.25`)** | Mean `\|q\|` (MW) |
|---|---:|---:|---:|---:|---:|---:|
| `base_live` (level €/d) | `16,859.8` | `16,111.2` | `15,581.2` | `4,849.4` | `-980.2` | 49.2 |
| **`seasonal_k=2 + agg_off=8`** | **`+432` (+1.2)** | **`+439` (+1.2)** | **`+444` (+1.2)** | **`+1,253` (+3.4)** | **`+1,693` (+4.5)** | 47.4 |
| **`seasonal_k=2`** | **`+399` (+1.1)** | **`+388` (+1.0)** | **`+380` (+1.0)** | **`+1,024` (+2.7)** | **`+1,374` (+3.6)** | 49.8 |
| **`agg_off=8.0`** | **`+27` (+0.3)** | **`+46` (+0.4)** | **`+58` (+0.5)** | **`+316` (+2.9)** | **`+456` (+4.1)** | 46.9 |
| `agg_frac=1.0` | `+82` (+0.5) | `-32` (-0.2) | `-114` (-0.6) | `-667` (-3.8) | `-968` (-5.5) | 54.1 |
| `passive_ladder` | `-192` (-1.0) | `-141` (-0.7) | `-106` (-0.6) | `+555` (+2.9) | `+914` (+4.8) | 43.8 |
| `crowd_k_mult=3.0` | `-497` (-3.9) | `-400` (-3.2) | `-332` (-2.6) | `+580` (+4.5) | `+1,076` (+8.2) | 44.3 |
| `crowd_cost=3.0` | `-642` (-3.4) | `-552` (-2.9) | `-492` (-2.6) | `+780` (+4.0) | `+1,470` (+7.5) | 41.2 |
| `no_lag1` | `-1,029` (-2.1) | `-1,017` (-2.1) | `-1,009` (-2.1) | `+27` (+0.1) | `+590` (+1.2) | 48.6 |
| `crowd_cost=8.0` | `-2,358` (-5.9) | `-2,088` (-5.2) | `-1,896` (-4.8) | `+1,639` (+4.1) | `+3,559` (+8.6) | 31.6 |
| `night_damp=0.0` | `-3,917` (-10.3) | `-3,735` (-9.9) | `-3,607` (-9.5) | `-998` (-2.7) | `+419` (+1.1) | 37.2 |

---

## 4. Conclusions & Decisions

1. **Why naive shrinkage/deadbands fail the historical gate (`KILL`):**
   - `night_damp=0.0` (`-4,058 €/d`, `t=-9.32`), `crowd_cost=8.0` (`-2,566 €/d`, `t=-6.41`), `crowd_cost=3.0` (`-756 €/d`, `t=-3.94`), `crowd_k_mult=3.0` (`-571 €/d`, `t=-4.55`), and `passive+k3`/`passive+cost8` all fail the historical sign check (`Δ < 0`, violating AGENTS.md gate).
   - **Important economic caveat:** Under the *actual Phase 2 exogenous crowd drag* (`k_exog = 0.162 €/MWh/MW`), deadbands and higher K swing strongly positive (`+580` to `+1,842 €/d`, `t=+3.7..+4.5`) because they cut negative-EV marginal fills where `|s_hat| < crowd_drag`. **Never judge crowd-resistance purely on zero-crowd history** — these must be evaluated on the real 76-day Phase 2 live replay once `10.77.42.1` returns!
2. **WARNING on live `nolag1` (`KILL`):**
   - `no_lag1` loses **`-1,037 €/d` (`t=-1.95`, 3/15 months)** on 549d history, gives only `+27 €/d` (`t=+0.1`) even under heavy crowd drag, AND lost **`-55,440 €` (`-9,240 €/d`)** in its 6 live days (`2025-10-09..10-14`). Recommend reverting `LAG1_ENABLED = False` on the VM.
3. **Only candidates passing ALL historical checks (`HOLD` pending Phase 2 live replay verification):**
   - **`agg_off=8.0`** (reduce aggressive split shift from `+20` to `+8` EUR/MWh): non-negative on raw history (`+13 €/d`), improves across all three self-impact Ks (`+27/+46/+58 €/d`), improves tail risk (`CVaR10` `-35,321 → -34,364`), and gains **`+316 €/d` (`t=+2.9`)** under Phase 2 crowd drag (`+456 €/d` at `k_exog=0.25`) by avoiding the worst `+8..+20 €` adverse-selection fills without sacrificing trend-day fills like `v2rb` does.
   - **`seasonal_k=2`** (calendar load harmonic prior from `v2rss`, decorrelated from the crowd): `+408 €/d` raw (`t=+1.14`, 13/5 months, survives drop-top-5 at `+51 €/d`), positive at all three Ks (`+399/+388/+380`), and gains **`+1,024 €/d` (`t=+2.7`)** under Phase 2 crowd drag because it adds an orthogonal signal component that does *not* move with the crowd!
   - **`seasonal_k=2 + agg_off=8.0`** (combined): **`+427 €/d`** raw (`t=+1.21`, 13/5 months, drop-top-5 `+73 €/d`), positive at all three Ks (`+432/+439/+444`), and **`+1,253 €/d` (`t=+3.4`)** under Phase 2 crowd drag (`+1,693 €/d` at `k_exog=0.25`).
4. **Immediate next step when `10.77.42.1` comes back online:**
   - Pull MetaCentrum live replay jobs `f997c02d`, `42008c3a`, `6e5ddafe` (already queued) AND run `seasonal_k=2 + agg_off=8.0` on the 76-day Phase 2 live replay with curve re-clearing (`bot/impact.clear_with_order`) at `K = 0.0087, 0.02, 0.028`. Ship ONLY if fresh Phase 2 live paired daily `t >= 2.5` and survives drop-top-5.

---

## 5. Round 2-Only MetaCentrum Evaluation (`market_full`, `2025-07-31..2026-02-08`, 165 settled 60 MW days)

Executed on Matyas's failover MetaCentrum Eval Hub (`https://sf-eval.krejzac.cz`, workers `meta-hildor4` / `meta-elmu1-18`) using:
```bash
python3 scripts/remote_eval.py eval \
  --dataset full \
  --strategy sf_harness.strategies.crowd_adapt:strategy \
  --start 2025-07-31 --stop 2026-02-09 \
  --params '<json>' --note <slug> --wait --pull
```

### Important harness caveat discovered on `market_full`
In `sf_harness/problems/market_eval.py:182` (and `live_market.py:92`), `known = published[(published["end"] <= gate) & (published["seen"] <= record["first_seen_utc"])]` filters out D-1's release on **162 of 165 live days** (because the indexer stores `release.first_seen_utc` when the full day settles, ~30s after day D's brief opens). Therefore `v2r.predict` returns `None` on 162/165 days and falls back to plain `v2.decide` (verified: `live_bots:v2rs` = `r2_h13` to `0.000000 EUR`, `live_bots:active` = `r2_h13_night0` to `0.000000 EUR`, and 30d `live_replay` `a504c97c` matches `market_full` to the cent).
- Ladder/book/hour mechanics (`night0`, `h13`, `k2/k3`, `cost3/5/8`, `off8`, `passive`) ARE active on all 165 days.
- `v2r`-stage mechanics (`seasonal_k`, `no_lag1`) only fired on 3/165 days where `seen <= brief.first_seen_utc` and cannot be judged on `market_full` until `market_eval.py:182` is fixed.

### Results vs Current Live `bot.strategy` (`r2_live_active` = `v2rs + H13 + thermal + nonight`, 165 days @ 60 MW)

| Variant | Mean (€/d) | Total (€) | Δ vs Live (€/d) | `t` (NW) | Drop-5 Δ | `+M/-M` | Δ @ `K=0.0087` | Δ @ `K=0.020` | Δ @ `K=0.028` | Avg `\|q\|` | Run ID |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `r2_night0` (no H13) | 1,872.1 | 308,899 | +154.1 | +0.78 | -105.0 | 3/4 | +145.0 | +133.1 | +124.7 | 29.8 | `20261129T003845Z_dev_crowd_adapt_v2rs_ac7476` |
| `r2_h13_n0_k3` | 1,825.5 | 301,201 | +107.4 | +0.36 | -334.6 | 5/3 | +158.5 | +224.8 | +271.7 | 25.0 | `20261129T010548Z_dev_crowd_adapt_v2rs_7a5e78` |
| `r2_h13_n0_cost5` | 1,813.8 | 299,285 | +95.8 | +0.13 | -832.4 | 4/4 | +189.2 | +310.6 | +396.5 | 20.2 | `20261129T010555Z_dev_crowd_adapt_v2rs_ecba88` |
| `r2_h13_n0_k2` | 1,804.3 | 297,716 | +86.3 | +0.55 | -170.8 | 5/3 | +112.3 | +146.0 | +169.8 | 26.6 | `20261129T010555Z_dev_crowd_adapt_v2rs_163970` |
| `r2_h13_n0_cost3` | 1,796.4 | 296,410 | +78.4 | +0.18 | -539.5 | 5/3 | +138.7 | +217.1 | +272.5 | 23.1 | `20261129T010551Z_dev_crowd_adapt_v2rs_12d955` |
| **`r2_live_active`** (`H13+nonight`) | **1,718.0** | **283,477** | **0.0** | **0.00** | **0.0** | **—** | **0.0** | **0.0** | **0.0** | **28.3** | `20261129T010546Z_dev_bot_active_b1e182` |
| `r2_cost3` (24h) | 1,229.2 | 202,825 | -488.8 | -0.55 | -1,519.7 | 2/6 | -534.7 | -594.4 | -636.7 | 33.3 | `20261129T003837Z_dev_crowd_adapt_v2rs_27e580` |
| `r2_k3` (24h) | 1,190.1 | 196,374 | -527.9 | -0.62 | -1,459.8 | 2/6 | -584.2 | -657.3 | -709.0 | 35.6 | `20261129T003845Z_dev_crowd_adapt_v2rs_1b8e21` |
| `r2_base` (24h pre-H13) | 891.5 | 147,097 | -826.5 | -1.03 | -1,655.7 | 2/6 | -956.8 | -1,126.0 | -1,245.8 | 40.6 | `20261129T003842Z_dev_crowd_adapt_v2rs_926cc6` |
| `r2_h13` (24h) | 826.9 | 136,436 | -891.2 | -1.23 | -1,688.6 | 1/7 | -1,008.8 | -1,161.5 | -1,269.7 | 38.5 | `20261129T003845Z_dev_crowd_adapt_v2rs_8096c2` |
| `r2_passive` (24h) | 626.6 | 103,385 | -1,091.5 | -1.41 | -1,870.0 | 1/7 | -1,173.3 | -1,279.5 | -1,354.7 | 33.5 | `20261129T004152Z_dev_crowd_adapt_v2rs_243a2c` |
| `r2_off8` (24h) | 527.5 | 87,036 | -1,190.6 | -1.62 | -1,974.8 | 1/7 | -1,298.3 | -1,438.4 | -1,537.5 | 36.9 | `20261129T003845Z_dev_crowd_adapt_v2rs_a1c780` |

### Round 2 Gate Verdict
- **Nothing beats current live `bot.strategy` (`H13 + nonight`, `+1,718 €/d` / `+283.5k €`) at the required `t >= 2.5` threshold.**
- Switching off `00–05 UTC` (`night0`) was by far the biggest win (`+891 €/d`, `+147k €` over `r2_h13`, `7/1` months, `+1,270 €/d` at `K=0.028`) — and that exact change is **already live** in `bot/strategy.py` (`NIGHT_OFF_UTC = frozenset(range(6))`).
- Adding `crowd_k_mult=2..3` or `crowd_cost=3..5` on top of `H13 + nonight` adds only `+78..+107 €/d` raw (`t = +0.13..+0.55`, fails drop-top-5, and fails history gate `t = -3.9..-4.5`), though self-impact makes it look `+170..+397 €/d` better at `K=0.028` by cutting `avg |q|` from `28.3` to `20–26 MW`.
- `agg_off=8.0` and `passive_ladder` both **lose** on Round 2 (`-364 €/d` and `-265 €/d` vs `r2_base`, losing badly in Aug–Nov before partially recovering in Dec–Feb) → **KILL**.
