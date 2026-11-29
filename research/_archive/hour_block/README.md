# Hour-block lag-1 overlay and drift shift vs v2rs

**Verdict: DON'T SHIP.** None of the 4 variants clears noise in any window (best |t| = 1.9). They also don't fix
the diagnosed failure, which is a single daily direction on mixed days: side flips vs v2rs affect only 3–6 % of hours
and are right 43–58 % of the time, about a coin flip. On the 04-02..04-13 loss window every variant is ≈ 0
(d_blend +14k on 1.02M at 180 MW, t 1.0).

## Setup
- **Hours are UTC.** The `market_tz` in `data/history/*/manifest.json` is UTC, bot/ keys everything on `delivery_utc`,
  and the live `pnl.jsonl` "hour" field is UTC. Blocks: night 19–05, morning 06–09, solar 10–15, evening 16–18.
- Variant = weight on the block value vs the daily value: `Ŝ = Ŝ_v2 + (1−w_ov)·ov_day + w_ov·ov_blk +
  (1−w_dr)·shift_day + w_dr·shift_blk` (`hb.py`). Variants: a_lag (1,0), b_drift (0,1), c_both (1,1), d_blend (.5,.5).
  base (0,0) = v2rs exactly.
  - `ov_blk`: `_v2r_core`'s overlay OLS (residual of v2 on [1, recent_y12]), fitted separately on each block's
    training rows. The regressor stays y12, because the gate releases only D−1 00–11, so the evening block has no
    D−1 data of its own. The fitted block γ are close to the daily ones (slope 0.13–0.21 vs 0.16), so (a) barely moves Ŝ.
  - `shift_blk`: `_v2rb_core.shift`'s EWMA (k 0.5, hl 10, cap 15, ≥ 5 days, days ≤ D−2) on each block's daily mean
    residual. A block falls back to the daily shift when it has too little history. Each variant runs the drift on
    its own pre-shift Ŝ store, so (c) does not count the block overlay twice.
- Everything else is v2rs: v2rd D̂ bias, 20 MW n=1 (= v2.ladder, as live), 60/180 MW n=10 split ladder (OFF 20, FRAC 0.5).
- History (`hist.py`): the H3 walk-forward engine (v2r.predict per gate, DA-curve clearing, realised self-impact),
  plus v2rd bias from the engine's own D̂ store, 2023-07-01..2025-01-01 (550 days, 20-day store warm-up per chunk).
- Live (`live.py`): the decide_drift/part4 engine (seed + live Ŝ/D̂ stores, own impact removed, K_DA 0.0087 /
  K_REAL 0.0195). **Only 65 of the live days can be replayed** (01-05..04-13). Days without stored Ŝ/D̂ are skipped,
  including 03-25..03-28, which part4 recovered by inverting D̂. So the 91-day set was not available.
- No parameters were tuned. These are the 4 pre-registered variants only.

## Key numbers (Δ vs v2rs, k EUR, paired per-day t)

| window | MW | a_lag | b_drift | c_both | d_blend |
|---|---|---|---|---|---|
| live all (65 d) | 20 | −9 (−1.1) | +20 (1.0) | +19 (1.0) | +18 (1.1) |
| live all | 60 | −12 (−0.5) | +82 (1.2) | +76 (1.1) | +50 (1.0) |
| live all | 180 | +34 (0.6) | +226 (1.3) | +272 (1.4) | +205 (1.8) |
| live Mar+ (26 d) | 180 | +77 (1.3) | +48 (0.4) | +83 (0.7) | +81 (1.0) |
| live 04-02..04-13 | 180 | +6 (1.0) | +20 (0.7) | +18 (0.6) | +14 (1.0) |
| hist all (550 d) | 20 | +21 (0.8) | −10 (−0.2) | +3 (0.1) | +14 (0.5) |
| hist all | 60 | +94 (1.6) | +4 (0.0) | +55 (0.4) | +33 (0.4) |
| hist all | 180 | +157 (1.3) | +296 (0.9) | +448 (1.3) | +328 (1.9) |
| hist spring24 MAM | 180 | +1 (0.0) | +18 (0.1) | +25 (0.1) | +54 (0.6) |
| hist recent 90 d | 180 | +35 (0.6) | +140 (1.5) | +181 (1.7) | +90 (1.7) |

Base totals at 180 MW: live 3.89M, hist 18.8M. All deltas are ≤ 2.4 % of base. Worst day improves only marginally
(hist 180: −252k → −231k for c_both; live 180: −270k → −259..−268k). The full table, with per-block deltas and
worst days for every window and MW, is in `out/results.md` / `out/results.csv`.

## Why not
- **Below the significance bar.** Every t is < 2. With 4 variants × 3 sizes × several windows, the multiple-testing
  bar used in research/decide_drift (req_t ≈ 2.5–3) is far away.
- **Per-block deltas look like noise trading off.** For b/c on hist 180, solar +250..+410k is paid for by evening
  −114..−142k and night −9..−70k. On spring24 the solar gain is +188k and night is −138k. Live Jan–Feb has night
  carrying it while solar is negative. Live Mar+ is the reverse.
- **The mechanism doesn't happen.** The hypothesis needs block levels to flip the side on mixed days. In practice
  |ΔŜ| is 1–5 EUR/MWh, flips are rare, and flips are not right more often than chance. The ~+0.5k/day at 180 MW
  comes from small size and limit changes, not from direction.
- d_blend is the most uniform (positive at 180 MW in every window). It is a candidate for re-testing as more live
  days accrue, but not a reason to deploy tonight.

## Files
- `hb.py`: variant logic (blocks, per-block γ, per-block EWMA shift).
- `hist.py`: history walk-forward → `out/h_{a,b,c}.parquet`. `live.py`: live replay → `out/live.parquet`.
- `analyze.py`: → `out/results.md`, `out/results.csv`.
