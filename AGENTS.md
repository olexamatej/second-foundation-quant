# AGENTS.md — Operating Rules (180 MW Endgame)

Read [STATE.md](STATE.md) first for the live bot, current standings, verified physics, and confirmed dead-ends. Historical logs live in [docs/FINDINGS_ARCHIVE.md](docs/FINDINGS_ARCHIVE.md).

## 4 Hard Safety Rules (Never Break)
1. **Strict gate causality.** Every feature, weight, bias, and training row for delivery day `D` (gate `D−1 12:00 UTC`) may use only data released before that gate (`delivery_end <= gate`, `published_utc <= gate`, `create_date_utc <= gate`).
2. **Single live order writer.** Only the team's designated live bot (currently ramsay's machine) sends orders. Never start `bot/run.py` or call `PUT /api/game/orders` elsewhere. Keep `.env` and API tokens out of git and tool output.
3. **Human sign-off + instant rollback.** Never edit `bot/strategy.py` without explicit user approval and a tested 1-line rollback. Put prototypes in standalone modules (e.g., `bot/strategy_v3_*.py`).
4. **Impact-aware evaluation.** Any sizing, ladder, or multi-player change must be scored by re-clearing on released DA curves (`bot/impact.py` / `clear_book`) plus realised self-impact `k_RT ∈ {0.0087, 0.02, 0.028}` EUR/MWh/MW. Fixed-price replay is diagnostic only.

## Evaluation Gates (Multi-Player Reality, Not Zero-Team History)
**Score = cumulative EUR PnL.** ~80% of total MW-rounds occur in the 180 MW phase (`03:00–07:00 UTC / 04:00–08:00 CET`).

Do **not** require `2023–24 history Δ ≥ 0` for multi-player, adaptive, sizing, or execution strategies — the 2023–24 archive has zero competing teams, so crowd-aware defenses and live-2026 recalibrations naturally lose there. Use two separate gates instead:

1. **Physics / Signal Gate (crowd-free):**
   - Measure physical imbalance prediction (`actual_tech - DA_live_view`, or implied fundamental spread) walk-forward across archive + all live days (`data/canonical/live_hourly.parquet`).
   - Require positive OOS skill improvement in both 2025 and 2026 live halves (and lower MW MAE / higher correlation with physical imbalance).
2. **Trading / 180 MW Gate (multi-player):**
   - Re-clear on actual live 60 MW curves (`data/orders_decode/curves/`) split into **2025** vs **2026** OOS, plus **180 MW crowd-scaling stress worlds** (`crowd ×1.0`, `×1.7`, `×2.5`) across `k_RT ∈ {0.0087, 0.02, 0.028}`.
   - Ship / propose if the candidate beats the live baseline on live 60 MW (positive in both halves or `t ≥ 1.8`, surviving ex-top-5) **or** strongly dominates worst-case 180 MW crowd-overshoot regret without sacrificing base EV.
   - Report: mean EUR/day, paired Δ, t-stat, ex-top-5, positive/negative month counts, Sharpe, and MaxDD.
3. **Live 180 MW Mechanism Trigger (first 10–30 rounds):**
   - Do not wait for noisy daily-PnL `t ≥ 3.0` on N=10 days (SD ≈ 100k EUR/day). Monitor high-SNR hourly mechanism metrics: `tax_share = K_br · slope(crowd_net ~ Ŝ)` and `corr(Ŝ, realised_spread)` over settled 180 MW hours. If `tax_share > 0.9` and `corr(Ŝ, spread) ≤ 0`, propose an immediate pivot to passive two-sided fair-value ladders / uncrowded `s_alpha`.

## Architecture & Workflow Rules
- **Clean-slate strategies are encouraged.** Do not force every idea to be a 1-parameter flag patched onto frozen 2023 `v2`. Build standalone candidates (`bot/strategy_v3_*.py`, nonlinear/GBDT/quantile models, two-sided `R̂` ladders) and benchmark them directly against `bot/strategy.py`.
- **One canonical live dataset.** Refresh and read `data/canonical/live_hourly.parquet` via `.venv/bin/python scripts/build_canonical_live.py` (opens `data/market_index/live.sqlite3` read-only `?mode=ro`). Do not build new ad-hoc scrapers into `/tmp/`.
- **Fast local curve evals & VM/MetaCentrum runs.** Running focused local walk-forward + live-curve re-clear scripts on `data/market_index/live.sqlite3` (`mode=ro`) and `data/orders_decode/curves/` is allowed for fast iteration. For shared canonical runs, full harness evals, and large sweeps, **prefer the Lufy VM (`10.77.42.1`) and its MetaCentrum Eval Hub (`http://10.77.42.1/eval-hub/`)**.
- **Own path.** Parallel agents write only to their own new folder (`research/<topic>/`) or standalone module (`bot/strategy_<name>.py`). Never mutate shared files while another agent is running.
- **Keep `FINDINGS.md` concise and append-only.** Log new 180 MW hypotheses/decisions in `FINDINGS.md` and update `STATE.md` when the live bot or standings regime changes.
- **Conventional Commits.** `type(scope): imperative summary`. Keep throwaway test scripts out of git.

## Infrastructure (Lufy VM Primary)
- **Lufy VM (`sf-hackathon` at `10.77.42.1` over WireGuard — PRIMARY, use it!):**
  - **SSH / canonical evaluator:** `10.77.42.1` in `/srv/hackathon/apps/second-foundation-quant` (canonical `data/`, `runs/`, and `--zone select`).
  - **Strategy Lab & Agent API:** `http://10.77.42.1/dashboard/` and `http://10.77.42.1/dashboard/api/agent/v1` (includes our own orders, fills, execution reconciliation, and Oracle breakdowns).
  - **MetaCentrum Eval Hub:** `http://10.77.42.1/eval-hub/` (or via Dashboard UI / `scripts/remote_eval.py`).
- **Live game & public standings:** `https://hackathon.ana.secfo.dev/screen/data` (read-only GET, real-time).
- **Local live data:** `data/market_index/live.sqlite3` (always open read-only `mode=ro`), `data/orders_decode/curves/` (live DA curves), `data/history/` (2023–24 archive).
- **Public backup mirror:** `https://sf.krejzac.cz` (read-only mirror, no VPN) and `https://sf-eval.krejzac.cz` (backup MetaCentrum hub). See [docs/INFRASTRUCTURE.md](docs/INFRASTRUCTURE.md).
