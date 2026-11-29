# r2verify R2V4: seasonal_k=2, agg_off=8, extras+feeds ON/OFF, thermal overlay, load-solar-anom (R2 only)

All numbers are **REPLAY** (live-curve re-clear, E3), unless marked otherwise. They cover R2 from 2025-07-31 to 2026-04-25: **253 days, 4,484 hours** (06–23 UTC, only hours with a full logged 10-order book).
Δ = candidate − baseline, at K_self 0.0195. The t is a Newey-West HAC t on daily Δ (harness bandwidth, no HLN adjustment). Blocks: A = Aug–Oct 2025 (91 d), B = Nov 2025–Jan 2026 (84 d), C = Feb–Apr 2026 (78 d). The data ends 2026-04-25, so there is no May–Jun block.

## Headline table

| candidate | cap | mean €/d | t | total | ex-top-5 €/d | days Δ>0 | blocks A / B / C (€/d) | same sign | t at K .0087 / .028 |
|---|---|---:|---:|---:|---:|---:|---|---:|---|
| seasonal_k=2 | 60 | −364 | −0.57 | −92k | −817 | 0.45 | +317 / +452 / −2,036 | 1/3 | −0.52 / −0.61 |
| seasonal_k=2 | 180 | −643 | −0.39 | −163k | −1,744 | 0.49 | +261 / +1,983 / −4,526 | 1/3 | −0.29 / −0.47 |
| agg_off=8 | 60 | +3 | +0.03 | +1k | −111 | 0.19 (96 d differ) | +64 / +6 / −69 | 2/3 | +0.03 / +0.04 |
| agg_off=8 | 180 | +3 | +0.01 | +1k | −369 | 0.23 | +104 / −149 / +47 | 2/3 | −0.13 / +0.12 |
| seasonal_k=2 + agg_off=8 | 60 | −305 | −0.49 | −77k | −764 | 0.48 | +488 / +548 / −2,150 | 1/3 | −0.43 / −0.53 |
| seasonal_k=2 + agg_off=8 | 180 | −402 | −0.25 | −102k | −1,529 | 0.52 | +697 / +2,279 / −4,573 | 1/3 | −0.18 / −0.31 |
| **extras+feeds ON − OFF** | 60 | **+1,542** | **+1.34** | +390k | **−62** | 0.52 | −1,463 / +1,306 / **+5,303 (t 2.80)** | 2/3 | +1.26 / +1.40 |
| **extras+feeds ON − OFF** | 180 | **+3,839** | **+1.22** | +971k | **−357** | 0.55 | −3,795 / +2,702 / **+13,968 (t 2.78)** | 2/3 | +1.22 / +1.23 |
| thermal NUC overlay ON − OFF (feeds on) | 60 | +151 | +1.35 | +38k | −57 | 0.03 (15 d differ) | +321 / +194 / −92 | 2/3 | +1.34 / +1.36 |
| thermal NUC overlay ON − OFF | 180 | +332 | +1.08 | +84k | −241 | 0.04 (21 d) | +612 / +437 / −106 | 2/3 | +1.15 / +1.02 |
| load-solar-anom c=3 | 60 | +197 | +0.41 | +50k | −395 | 0.47 | +1,260 / −204 / −611 | 1/3 | +0.45 / +0.38 |
| load-solar-anom c=3 | 180 | +1,413 | +0.98 | +357k | −256 | 0.52 | +4,751 / −113 / −839 | 1/3 | +1.06 / +0.91 |
| load-solar-anom c=6 | 60 | +794 | +0.85 | +201k | −396 | 0.50 | +3,764 / −350 / −1,438 | 1/3 | +0.91 / +0.81 |
| load-solar-anom c=6 | 180 | +2,055 | +0.77 | +520k | −1,034 | 0.49 | +8,460 / −432 / −2,740 | 1/3 | +0.88 / +0.69 |

Baseline (live H13, nonight, thermal on, feeds on), re-cleared: at 60 MW, +3,474 / +3,460 / +3,448 €/d at K .0087 / .0195 / .028. At 180 MW, +6,685 / +4,117 / +2,095 €/d.
**No candidate reaches the R2 bar** (t ≥ 2 with the same sign in at least 2 of 3 blocks). None has ex-top-5 > 0 over the full R2 window.

## Feeds and extras attachment (the harness bug check)

- I did not use the harness. `sf_harness/problems/market_eval.py:182` and `live_market.py:92` were not edited, and no copy was needed. Ŝ is recomputed by a copy of `research/sf_r5_nh/recompute.py` (`r2v_R2V4/recompute.py`), which builds the brief the way `bot/run.py` does. It attaches `_forecasts`/`_notices` from `data/live_forecasts/<day>.json`.
- A spy on `_v2r_core.fitted(cutoff, extras, lam)` records which model branch ran each day:
  - **base arm (production):** full extras branch on **262/264** R2 days, and on **251/253** of the days that were re-cleared. The thermal overlay is non-zero on 29 days.
  - **nofeeds arm:** extras branch on 0/253 days, thermal non-zero on 0 days.
  - **seas2 and nothermal arms:** 262/264 days, the same as base.
- The base-arm recompute matches `research/sf_r5_nh/out/shat_full.parquet` s_final exactly (max |Δ| 0.0000). The baseline re-clear at 60 MW (+3,460/d) reproduces sf_r5_nh/sf_r6_180 (+3,462/d).
- Each arm keeps its own drift store, warmed from 2025-01-01. So drift reacts to each arm's own Ŝ, as it would live.

## Candidate notes

**(1) seasonal_k=2 and agg_off=8** (history `market_historical` 549 d at 60 MW, harness: seas2 +408/d t 1.14; off8 +13/d t 0.11; both +427/d t 1.21).
- The R2 Round-2 harness run (`FINDINGS.md:618-621`) differed on only 3/165 days because of the fallback bug. This is the first R2 test with the full branch.
- seas2 helps in blocks A and B (+317, +452 at 60 MW), then loses heavily in Feb–Apr (−2,036/d). The full-window sign is negative. A scale change cannot rescue it, because the sign flips across blocks.
- Tier B, seas2 at 60 MW: z = (1.14 − 0.57)/√2 = 0.40, with the history and R2 signs disagreeing. **Fail.**
- agg_off=8 changes the book on only 96/253 days (it touches only |Ŝ| ≥ 13, where H13 does not apply). The effect is ≈ 0 at both caps and all K. The earlier harness R2 KILL (−364/d) was a fallback-book result; on the true book it is simply null.

**(2) extras + feeds ON vs OFF** (KEEP claim: +7,486/d on 74 days, t 2.69, observed-price E4).
- The direction is confirmed: ON beats OFF on R2 at both caps and all three K. The size and the significance are not.
  - On full R2 the gain is +1,542/d (t 1.34) at 60 MW.
  - On the KEEP window 02-10..04-24 (68 days in the re-clear), the re-clear gives **+5,689/d** at 60 MW (ex-top-2 +3,445, ex-top-5 +1,699). That is below the observed-price +7,486 but in the same range.
  - Aug–Oct 2025 is negative (−1,463/d at 60 MW, t −0.80).
- The gain is heavy-tailed:
  - Top days at 60 MW: 2026-03-23 +115k, 2025-11-30 +95k, 2026-01-09 +92k.
  - Bottom days: 2026-01-22 −91k, 2025-08-19 −75k, 2025-10-05 −72k.
  - Ex-top-5 over full R2 is −62/d at 60 MW and −357/d at 180 MW.
- R2 verdict: not t ≥ 2 (only block C is). Production already runs extras ON, so the decision is only whether to remove them, and R2 does not support removal. Keep as is.
- Caveat: the nofeeds arm changes Ŝ only. D̂ is held at the anchor inferred from production's logged book, and in reality extras also move D̂ (`core.predict`). This partial OFF arm probably understates the full ON/OFF difference in either direction.

**(3) Other cheap HOLDs.**
- *Thermal NUC overlay* (`thermal-nuc-*`, live via `THERMAL_MERIT`): it acts on only 15–21 days. The effect is +151/d at 60 MW (t 1.35, positive in A and B, slightly negative in C) and ex-top-5 is negative. It is not harmful on R2. Keep as is.
- *load-solar-anom* (HOLD, harness live t 2.27 at c=6, measured on the no-extras fallback panel, so the earlier result was panel-sensitive): on the true book in the re-clear, t is 0.41–0.98. The whole gain sits in Aug–Oct, and B and C are negative. Tier B at 180 MW, c=3: z = (0.71 + 0.98)/√2 = 1.19. **Fail.**
- I did not re-clear `direct-ridge-shape` (its wrapper is not in the repo), `wrong-side-fix` (already killed on its own pipeline) or `da-ref` (6–8 days change).

## Variant count and caveats

- **Variants tried:** 7 Ŝ/ladder arms (seas2, off8, seas2+off8, nofeeds, nothermal, anom c3, anom c6) × 2 caps × 3 K. That is 7 independent hypotheses, so the Bonferroni one-sided bar is t ≈ 2.45. Nothing comes close.
- **180 MW is an extrapolation.** It uses the same captured 60 MW curves with the cap raised, and the crowd is static (no reaction of other teams to our book). The 180 MW Δs scale roughly ×2.5 the 60 MW Δs with similar t.
- **Coverage gaps:** night hours (off live anyway) and partial-book hours are excluded. There is no data after 2026-04-25.
- **History legs** (seas2 and off8 from the harness, load-solar-anom at 180 MW) are taken from FINDINGS. They were not re-run.

Files: scripts in `research/deep_audit/r2v_R2V4/` (`recompute.py`, `reclear.py`, `anom.py`); raw output in `/tmp/r2v_R2V4/` (`reclear_out.txt`, `reclear_anom.txt`, `daily_*.csv`, `summary.csv`).

seasonal_k=2: NOTHING · agg_off=8: NOTHING · seasonal_k=2+agg_off=8: NOTHING · extras+feeds OFF (removal): NOTHING (keep ON as live) · thermal overlay OFF: NOTHING (keep ON) · load-solar-anom c=3/6: NOTHING
