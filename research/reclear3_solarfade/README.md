# reclear3_solarfade: solar forecast anomaly fade on released DA curves, as an increment over the master book

Research only. Nothing in `bot/` was edited. There were no game-API calls and no ssh, and `refresh.sh` and `fetch_curves.py` were not run.

**Data cutoff.** The local files from the 2026-11-29 04:25 UTC refresh:
- `r3.csv` is settled to **2027-08-05 11:00**.
- The DA curves end on **2027-07-30**, so the re-clear runs to 07-30.
- The rd frame runs to 2027-07-31.
- `base.parquet` was rebuilt with an unchanged copy of `prep.py` into `/tmp/sf_rc3_solar/`, because the shared copy ended on 07-03. The shared file was not touched.

## Baseline: master book (`bot/strategy.py` at 624be24)
The commit 2882f65 blend is **not** live on master. Commit 3b9cc6b set `RHAT_BLEND = False`. Master runs:
- shape 2 MW/EUR;
- jump 80/40 MW/z (day/night);
- β 0.025;
- execution through `RHAT_UNIFIED_ALPHA = 0.55`: the R_hat convex MM centred at R_hat + 0.55·q_live, all 24 h.

This is the `CUR` arm below (the same construction as `UNI55` in mm_blend/h2h4.py).

## Candidate (from research/opp180_ourpnl)
`c_h = clip(−G MW/GW × (provider-mean solar forecast for D h − mean of the same hour over D-15..D-2), ±40)`, hours 06-19, with G = 10 and G = 5.

Two ways to implement it:
- **`SF{G}c`, code path:** c is added to `tilt_mw`. q_live += c, so the unified centre moves by 0.55·c. The realised fill slope dq/c is 0.88 (corr 0.63).
- **`SF{G}m`, extra leg:** c is sent as a separate market order on top of the unified ladder. The fill slope is 1.00.
- **`PL10*`, placebo:** the same tilt built from the D-7 anomaly.

## Re-clear method
- Released curves are used, with our logged book stripped order by order and the candidate inserted. Own DA impact is included.
- PnL per hour is q·(rt − k·(q − q_own) − cp), summed over all 24 h.
- Self-check: re-clearing OWN reproduces DA in 100 % of 6,000 hours and the fill in 99.9 %.
- Code: `reclear.py`. Output: `out_reclear.txt`, with k 0.02, 0.0087 and 0.028; the conclusions are the same at each k.

### Δ vs CUR, k 0.02 (EUR/day)
| window | n | SF10c | SF5c | SF10m | SF5m | PL10m |
|---|---|---|---|---|---|---|
| **04-05..07-30** | 117 | +1,112 (t 1.13, ex5 −107, worst −36.3k 06-27) | +566 (t 1.12, ex5 −97) | +1,659 (t 1.83, ex5 +566, worst −27.6k 04-05) | +986 (t 2.01, ex5 +350, worst −13.8k) | −1,386 (t −1.40) |
| **OOS 07-01..07-30** | 30 | **−4,118 (t −2.74, ex5 −6,246, worst −28.0k 07-06)** | −2,058 (t −2.77) | **−1,668 (t −1.12, ex5 −4,352, worst −15.6k 07-06)** | −740 (t −0.94, ex5 −2,174) | −3,029 (t −1.41) |
| 04-05..06-30 (in the selection window) | 87 | +2,916 (t 2.52) | +1,472 (t 2.44) | +2,806 (t 2.60) | +1,581 (t 2.68) | −819 |
| r3 11-23..04-04 | 133 | +374 (t 0.58, ex5 −485) | +226 (t 0.64) | +339 (t 0.54) | +175 (t 0.55) | −142 |
| Apr (05..) / May / Jun / Jul | | +4.1k / +1.1k / +3.8k / −4.1k | +2.5k / +0.6k / +1.5k / −2.1k | +4.3k / +0.8k / +3.6k / −1.7k | +2.4k / +0.4k / +2.1k / −0.7k | |

CUR itself makes +8,360/day over 04-05..07-30 (t 1.60) and +9,537 in July.

## Linear proxy (`proxy.py`, `out_proxy.txt`)
The formula is the same as solar_tilt.py, run on the r2 CSVs plus the full r3 CSV to 08-05. Values are the paired increment on the realised book, G 10.

| period | K 0.0195 | K 0.03 |
|---|---|---|
| r2 60 MW (480 d) | +1,531 (t 4.08); standalone +1,626 (t 4.30) | +1,482 (t 3.96) |
| r3 11-23..04-04 | +491 (t 0.77) | +465 (t 0.73) |
| r3 04-05..06-30 | +3,064 (t 2.80) | +3,019 (t 2.76) |
| **r3 07-01..08-05 (OOS)** | **−2,634 (t −1.50), ex5 −4,976, worst −45.4k** | −2,773 (t −1.58) |
| r3 all (256 d) | +926 (t 1.64), ex5 +368 | +878 (t 1.55) |

r3 by month: Nov −0.2k, Dec −0.0k, Jan −0.2k, Feb +2.7k, Mar −0.2k, Apr +4.1k, May +0.9k, Jun +4.1k, Jul −1.6k, Aug (5 d) −9.1k. G 5 has the same t at half the size.

## Verdict: HOLD, do not deploy
- **Tier A fails for both variants.**
  - The history passes: the proxy gives t 4.3 on r2. The re-clear on r3 before April gives only t 0.5–0.6.
  - The out-of-sample window after every selection window is worse than the book: re-clear Δ −4.1k (t −2.74) for the code path and −1.7k (t −1.12) for the extra leg, with negative ex-top-5. The proxy is also negative on 07-01..08-05.
- **Tier B.** z = (t_hist 4.30 + t_live) / √2:
  - code path: 1.10, so it fails.
  - extra leg: 2.25 at G 10 and 2.45 at G 5. This passes only on paper, for three reasons:
    - The candidate is a new signal leg (about 9–12 MW, new code), not a small tweak, so Tier A applies.
    - The live t is negative.
    - With the re-clear history instead (t 0.54), z is negative.
- **Caveat.** The placebo also lost about 3k/day in July. Part of the July loss is variance in a roughly 10 MW day-hour tilt, not proof that the signal died. Re-check once August curves exist; the decision rule needs the OOS Δ > 0.

## Exact change if it is ever approved (not applied)
- `bot/strategy.py` has no such constant today. The change would be new code:
  - `SOLAR_FADE_MW_PER_GW = 10.0` (or 5.0), hours 6–19, clip ±40.
  - `c_h` is added to `tilt_mw[h]` in `decide()`.
  - The input is the brief's provider-mean solar forecast against the trailing D-15..D-2 per-hour mean.
- Rollback: `SOLAR_FADE_MW_PER_GW = 0.0`.
- It needs the user's explicit OK.
