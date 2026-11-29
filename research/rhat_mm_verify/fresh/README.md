# Independent R3 curve re-clear: BOOK vs UNI vs BL_c120_mJ60

This is a **curve re-clear** on released DA curves with our own orders stripped. It is not a proxy.

- **Window:** all of R3, 2026-11-23 .. 2027-07-30. That is 250 days at 180 MW, ending on the last day that has curves and all 24 h settled.
- **Data:** the fresh-data refresh at 2026-11-29 04:25Z.
- **Independence:** the code is my own. The only things reused from `../reclear.py` are `strip`, `reclear` and `curves`, which are pure curve maths and file globbing. Nothing comes from the blend thread's scripts.

Run:

```bash
bash research/fresh_data/refresh.sh                                   # once
research/rhat_mm_verify/fresh/export_briefs.sh                        # gate-known briefs from the VM sqlite snapshot (read-only)
(cd /tmp/sf_dh_fresh/h && cp /tmp/sf_r3x/fresh/h/prep.py . && ~/projects/personal/second-foundation-quant/.venv/bin/python prep.py)
.venv/bin/python -I -W ignore research/rhat_mm_verify/fresh/duel.py > research/rhat_mm_verify/fresh/duel.out
.venv/bin/python -I research/rhat_mm_verify/fresh/analyze.py > research/rhat_mm_verify/fresh/results.txt
```

## Variants

All variants are capped at 180 MW and use the brief's limits: floor −500, cap 1200, 10 orders per side.

- **BOOK** is 8f4436b as market orders.
  - At 06–23 h: q = 0.025·Ŝ/0.039 + 2·sh + 80·jz·w.
  - At 00–05 h: q = 40·jz.
  - Ŝ is the pre-tilt live Ŝ from the harness base.
- **UNI** is 1dc4ceb `decide_unified`: `convex_mm_ladder(R̂ + 0.55·q_BOOK)`.
  - R̂ = 0.5·(v2 + b_v2) + 0.5·(arch + b_arch). `v2.predict`, `_arch_model`, `_causal_r_bias` and `convex_mm_ladder` are loaded from git 1dc4ceb.
  - It uses the bld/v2/arch fallback, and falls back to BOOK when there is no R̂. All 250 days were "bld".
- **BL** (BL_c120_mJ60) = 0.5·book with jump 120/60 + 0.5·`convex_mm_ladder(R̂ + 60·jz·jump_weight(h))`.
- **BOOK120** and **MMJ60** are BL's two legs alone, included for decomposition.
- **UNI1.0** is alpha 1.0.

PnL per hour is q·(rt − k·(q − q_own) − cp).

## Validations (results.txt)

- **Stripping.** Re-clearing our own logged book on the stripped curves reproduces the actual DA price and our net fill in 100 % of hours.
  - This holds on old days (≤ 04-04, from the local pnl.jsonl) and new days (from the VM pnl.jsonl).
- **q_live.** Harness q_live with jump 80/40 vs the live net fill on the 13 days the live book was exactly jump80-njump40: corr 0.996, MAE 1.1 MW.

## Caveats

- **R̂ uses steady-state caches.** Every past hour's raw prediction is available, so there is no 3-day warm-up. v2 runs without the forecast/notice extras, while live injects `_forecasts`, so v2_raw can differ slightly from the live one.
- **Holiday-load is in Ŝ only from its deploy day.** Before that, BOOK lacks it.
- **90 day-hours have no live Ŝ** (May). There S = 0.

## Result at k = 0.02: Δ/day vs BOOK

| variant | R3 all (250) | old ≤04-04 (133) | **04-05..07-03 (90)** | 07-04..07-30 (27) | H1 / H2 (125/125) |
|---|---|---|---|---|---|
| UNI .55 | +3.0k t1.15 ex5 +0.4k | +4.8k t1.38 | **+1.2k t0.26 ex5 −4.8k** | +0.4k t0.05 | +5.9k / +0.2k (t0.05) |
| BL_c120_mJ60 | **+5.1k t3.50 ex5 +3.7k** | +6.6k t2.93 | **+4.5k t2.29 ex5 +2.1k** | −0.1k t−0.02 | +7.5k / +2.7k (t1.60) |
| BOOK120 | +3.1k t2.64 | +3.8k t2.13 | +2.7k t1.59 | +1.0k t0.32 | +4.3k / +2.0k |
| BL − BOOK120 | +2.0k t1.84 | +2.8k t2.11 | +1.8k t0.93 | −1.1k t−0.24 | +3.3k / +0.7k |

The sign and ranking are the same at k = 0.0087 and 0.028. See results.txt.

## Verdict (Tier A: positive in both halves and t ≥ 2 overall)

- **UNI 0.55 fails.** H2 is +0.2k with t 0.05, and ex5 is negative in the new window.
- **BL_c120_mJ60 passes at every k.** It is positive in both halves (H2 +2.7k, t 1.6) with overall t 3.5.
  - In the out-of-sample window 04-05..07-03 it gives +4.5k (t 2.3).
  - In the last 27 days, 07-04..07-30, it is flat (−0.1k).
- **About 60 % of BL's gain comes from the bigger jump alone (BOOK120).** The MM half on top adds +2.0k (t 1.8), and that part fades in H2.

## Drawdown 07-01..09-10 (live = rhatu0.55): UNI or market? — `crash.py`

Curves fetched through 2027-09-21 with `fetch_curves_from.py` (54 GETs, 2.1 s apart, hard stop on 429; none hit).
`duel.py` rerun through 09-21 (adds MM0 = ladder at alpha 0). `crash.py [k]` → `crash.txt` (k=0.02), `crash_k.txt` (k 0.0087/0.028; k barely matters).

- UNI re-clear reproduces live: daily corr 0.985, MAE 7.3k (mean |day| 40k); hourly q corr 0.974, MAE 8.5 MW.
- 72 days cum / maxDD: ACTUAL +155k / −629k; UNI +126k / −664k; BOOK −96k / −465k; BL −258k / −664k; MM0 −14k / −363k.
- maxDD span 08-31..09-07: ACTUAL −629k, BOOK −308k (lost 6/8 days), UNI−BOOK −356k, MM0 −363k. Losses in 06-17 blocks.
  RT came in 28.5 EUR/MWh below DA on average; R̂ was 14 above DA, so UNI ran long (mean q 30 vs BOOK 8).
- Verdict: market-driven week (BOOK and the pure ladder both lost), amplified roughly 2× by UNI's long-biased ladder; over the whole window UNI still beat BOOK (+222k, t 0.6) and BL would have been worse.
