# wsf_oos_latest: wrong-side-fix online refit on data to 2026-04-06

**Verdict: KILL every arm.** The arms beat `active` only on the Aug–Sep window they were chosen on. On the 136 days from 2025-11-22 to 2026-04-06, which no earlier test used, every arm loses to `active`: Δ −52k to −786k, t −0.26 to −1.80, ex-top-5 Δ −280k to −1,162k. `soft_sizing` does not help. The Round 1 sign check is negative for pure_fast and fast, and flat for soft and full.

This extends `research/sf_oos_adaptive` (00daf84), which failed on 2025-10-01..11-21 with only 52 days.

## Pre-registered before the new runs
- Code: clean `origin/master` 40007f3. `bot/` is unchanged through d24e83b, apart from new strategy files.
- Arms: active, v2a_pure_fast, v2a_fast, v2a_resid, v2a_nowind, v2a_soft, v2a_full.
- Pass rule for the new window C (and for B+C pooled): paired daily t ≥ 2.0 against active, and ex-top-5 Δ > 0.
- Sign check: Round 1, 2025-01-15..07-14, at 20 MW with 1 order and fresh state. KILL an arm if its Δ < 0.

## Method
- `replay.py` copies `research/sf_oos_adaptive/replay.py` and changes only the cache directories, the output path, the extra arms and the CAP/NORD environment variables.
- Briefs come from GET-only caches of round data and gate feeds (`fetch_rd.py` and `fetch_fd.py` into `/tmp/wsf/cache`). Data was fetched on 2026-11-29 and is settled through 2026-04-07 11:00 UTC.
- `gate_inputs` drops forecasts created after the gate.
- Spreads are the archive plus live days up to D−2.
- Fills use the fixed-price rule from `live_market.orders_at_market`, with no impact.
- Round 2 is one continuous pass at 60 MW with 10 orders per side, although the real cap was 20 MW from 11-03 to 12-01.

## Results (Δ = arm − active, in k EUR)
| arm | A 07-31..09-28 (selection) | B 10-01..11-21 | **C 11-22..04-06 (new)** | B+C (188 d) | R1 @20 MW |
|---|---|---|---|---|---|
| active total | +18 | +24 | +915 | +939 | +532 |
| v2a_pure_fast | +606 (t 2.56) | +154 (t 0.51) | **−754 (t −1.68)** | −600 | −144 |
| v2a_fast | +597 | +163 | **−786 (t −1.78)** | −623 | −38 |
| v2a_resid | +591 | +111 | **−518 (t −1.67)** | −407 | +148 (t 1.22) |
| v2a_nowind | +213 | −140 | −52 (t −0.26) | −192 | +197 (t 2.43) |
| v2a_soft | +603 | +220 | **−744 (t −1.80)** | −524 | −3 |
| v2a_full | +630 | +209 | **−612 (t −1.40)** | −403 | −2 |

Hourly sign hit rate on C: active 0.547, arms 0.506–0.534. Full tables are in `out_r2_latest.txt`, `out_r2_B.txt` and `out_r1.txt`.

## Rerun
```
python research/wsf_oos_latest/fetch_rd.py 180
python research/wsf_oos_latest/fetch_fd.py 2025-01-01 <day>
for a in active v2a_pure_fast v2a_fast v2a_resid v2a_nowind v2a_soft v2a_full; do
  TAG=r2L python research/wsf_oos_latest/replay.py $a 2025-07-31 2026-04-07 &
done; wait
python research/wsf_oos_latest/eval.py r2L C=2025-11-22..2026-04-06
```
Each arm takes about a minute. Output goes to `/tmp/wsf/out`.
