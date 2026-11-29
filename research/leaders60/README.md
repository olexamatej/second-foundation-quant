# leaders60: what the top teams do differently at 60 MW (update, 29 Nov ~01:00 UTC)

This updates `REPORT.md` in this folder (32 days at 60 MW), `research/rivals_live/REPORT.md` and `research/rival_proxy/REPORT.md` to all **186 settled 60 MW days (2025-07-31..2026-03-01)**. It is read-only research: nothing was deployed and `bot/` is unchanged.

**Data** (GET-only failover `https://sf.krejzac.cz`, fetched 00:47 UTC, `fetch_failover.sh`, not in git):
- `teams?days=all`: 426 days. 239 at 20 MW and 186 complete days at 60 MW; the partial 03-02 is dropped.
- `market/range`: live hourly spreads and our net MWh.
- `data/market_index/live.sqlite3`, read-only: briefs, i.e. the gate outlook at D−1 12:00 UTC.
- Published team PnL is frictionless (net·spread). Rival hourly positions are not published, so all styles below are inferred from daily PnL against the dashboard benchmarks.

**Scripts** (`../../.venv/bin/python <script>`, outputs in `out_*.txt`):
- `an1.py`: team table.
- `an2.py`: gaps vs us by day type.
- `an3.py`: lag/DA proxies.
- `an5.py`: brief features.
- `an6.py`: leaders' implied side.
- `an7.py`, `an8.py`: anomaly sign checks.
- `an9.py`: 20 → 60 MW style change.
- `an10.py`: adaptive lean.

## 1. Team table, 60 MW (k€; 186 days)
| team | total | /day | hit | corr full-buy | corr hourly bias | corr us | full-side days | one-sided /day | mixed /day | H1 → H2 /day | €/MW/day 20 → 60 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gex | **974** | 5.24 | 0.60 | +0.26 | +0.24 | 0.60 | 12 % | **7.69** | 3.43 | 7.37 → 3.10 | 204 → 87 |
| Gaians | 878 | 4.72 | 0.58 | +0.15 | +0.18 | 0.69 | 10 % | 7.31 | 2.82 | 2.37 → **7.07** | 191 → 79 |
| fritézované opice | 847 | 4.63 | 0.56 | +0.28 | +0.28 | 0.53 | 8 % | 5.07 | 4.32 | 4.07 → 5.21 | 154 → 77 |
| Els Quantre Fantàstics | 795 | 4.27 | 0.58 | +0.33 | +0.29 | 0.71 | 6 % | 6.73 | 2.46 | 3.61 → 4.94 | 211 → 71 |
| aLLMighty aLLMonds | 741 | 3.98 | 0.55 | +0.15 | +0.14 | 0.47 | **28 %** | 3.92 | 4.03 | 7.01 → 0.95 | 203 → 66 |
| nahé op(i)ce | 726 | 3.90 | 0.54 | +0.15 | +0.15 | 0.63 | 20 % | 4.92 | 3.15 | 1.06 → 6.74 | 118 → 65 |
| 2Good2BeTrue | 668 | 3.61 | 0.60 | −0.08 | 0.00 | 0.36 | 0 % | 3.87 | 3.42 | 3.23 → 4.00 | 175 → 60 |
| Lambda Mačka | 492 | 2.83 | 0.52 | −0.04 | −0.03 | 0.53 | 13 % | 3.41 | 2.38 | 3.19 → 2.49 | 37 → 47 |
| **bahnaci.cz (us)** | **74** | 0.40 | 0.49 | +0.05 | +0.08 | 1 | 3 % | **−1.54** | 1.83 | −0.79 → 1.58 | **217 → 7** |
| Mixstars | −268 | −1.44 | 0.50 | −0.24 | −0.21 | 0.52 | 8 % | −2.20 | −0.88 | 0.24 → −3.13 | 194 → −24 |

Benchmarks per 60 MW day:
- full-buy: mean +2.4k, mean |full| 42.4k.
- hourly bias: +2.2k.
- Oracle: 61.0k.
- Regimes: 107 mixed, 42 `one_sided_buy`, 37 `one_sided_sell`.

**Who improved most.**
- By rank, nahé op(i)ce went from 14th to 6th and Lambda Mačka from 21st to 8th. Lambda Mačka is the only team whose €/MW/day rose (37 → 47).
- Among the leaders, gex (3rd → 1st), Gaians (6th → 2nd) and fritézované (8th → 3rd) kept 41–50 % of their 20 MW €/MW/day. Els and aLLMonds kept 33–34 %, and we kept 3 %.
- **The style change is visible in the data.** At 20 MW every leader's daily PnL was *negatively* correlated with full-buy, −0.15..−0.28: they were short-leaning, like the herd. At 60 MW it is **+0.15..+0.33** (long-leaning), and the correlation with hourly bias went from −0.09..−0.13 to +0.14..+0.29.
- Mixstars stayed short (−0.38 → −0.24) and collapsed. We were neutral in both phases (−0.01 → +0.05).
- The exact full-side share fell for Els (35 → 6 %) and aLLMonds (45 → 28 %). The leaders are less often all-in and more often leaning.

## 2. Where gex / Gaians / fritézované / Els gain on us (k€/day, gap = them − us)
| day type | n | gex | Gaians | fritéz. | Els | us |
|---|---|---|---|---|---|---|
| **one_sided_buy** | 42 | **+19.7** | +14.0 | +15.8 | +20.7 | −1.4 |
| one_sided_sell | 37 | −2.7 | +3.0 | −1.4 | −5.9 | −1.7 |
| mixed | 107 | +1.6 | +1.0 | +2.5 | +0.6 | +1.8 |
| driver load | 19 | +21.2 | +7.1 | +15.5 | +15.6 | −3.0 |
| driver wind | 128 | +3.4 | +4.3 | +3.7 | +2.7 | +0.4 |
| driver residual | 12 | −8.4 | −4.4 | −10.4 | −4.5 | −9.9 |
| Sun / Mon | 27 / 26 | +8.7 / +9.7 | +14.4 / +15.4 | +7.2 / +7.8 | +12.1 / +14.3 | −8.6 / −1.5 |
| Aug / Oct / Dec | 31 each | +9.5 / +10.9 / +7.7 | | | | |
| Jan / Feb | 31 / 28 | −1.3 / −2.3 | +3.1 / +4.2 | | | |

- **829k of gex's 900k lead comes from the 42 one-sided buy days.** On one-sided days the leaders' implied side (PnL / full-buy, about their mean position as a share of cap) is **+0.12..+0.20**. Ours is +0.01.
  - Buy days: they capture +18..+28 % of full-buy, and we capture −2 %.
  - Sell days: they give back 6–11 %, and we give back 2 %.
  - So they are long-leaning *and* discriminating. Our side has no daily-level skill: on one-sided days our net sign matches the realised side 46 % of the time, with corr(our net, full-buy) −0.10. `sf_factor_atlas` gets the same result hourly: corr(Ŝ, spread) is 0.03–0.05 since 07-31.
- The leaders' implied sides correlate with ours at 0.57–0.70. They are fundamental like us, plus something extra. **Regressed on our side, the extra loads on:**
  - am1 (D−1 00–11 spread), +0.27..+0.41. It does not predict the realised side (+0.05), so it is not where they make money.
  - The **load anomaly** (outlook vs trailing level), +0.31 / +0.33 for gex / Gaians. It predicts the realised side at +0.25.
  - The **solar anomaly**, −0.21 / −0.12. It predicts the realised side at −0.35.
  - Ours loads on neither (+0.02 / −0.23 raw).
- Weekday is not a gate-safe proxy. Saturday is short at 60 MW (t −2.1) and at 20 MW (−3.4) but long in history (+2.3), so it fails the history sign check.
- Lag proxies are dead at 60 MW: corr(am1, daily full-buy) is −0.01 and corr(D−2 full day) is −0.07. An adaptive lean, sign of the D−2..D−N mean spread for N = 10/30/60, has |t| ≤ 1.1 in history, live 20 MW and live 60 MW (`out_an10.txt`). So the leaders' short → long flip is not a trailing-mean rule we can copy.
- `regime` and `dominant_driver` are hindsight labels. The only gate-known proxy for "buy day" that agrees in sign across history, live 20 MW and live 60 MW is the load/solar anomaly below. It is weak: per-day corr 0.10–0.22.

## 3. Ideas for 180 MW
### Idea 1: `load-solar-anom` (pre-registered, FINDINGS `[00:56] HYPOTHESIS load-solar-anom`)
- **Signal (gate-known):** z = (L(D) − ½(L(D−7)+L(D−14)))/1500 − (S(D) − ½(S(D−7)+S(D−14)))/500. L and S are the day means of the gate outlook's 4-provider mean load and solar forecasts. Using the same weekday removes the weekly load cycle.
- **Effect:** Ŝ_h += 6·clip(z, ±2) in every hour.
- **Sign check on the raw daily mean spread** (`an8.py`, not controlled for Ŝ):

  | sample | corr(z) | slope (€/MWh per unit z) |
  |---|---|---|
  | history | +0.18 | 5.9 |
  | live 20 MW | +0.10 | 2.7 |
  | live 60 MW | +0.20 | 7.6 |

  The load and solar parts have the expected sign separately in all three samples.
- **Code:** `sf_harness/strategies/load_solar_anom.py`. `anom_c = 0` is `live_bots:active`.
- **Expected value at 180 MW** (before the runs, a rough proxy): if Ŝ ignores z, the shift flips the side only in hours with |Ŝ| < |δ| (|δ| sd ≈ 7). The rest of the effect is limit moves. Order of magnitude +1..3k €/day at 180 MW, with large uncertainty. The harness runs below replace this.
- **Results:** HOLD, live t 2.27. See §4.

### Idea 2: none worth gating before 03:00
- The leaders' long lean is already covered by `research/sf_r2_tl`. tilt1.5 / tilt3 are Tier B; this is a regime bet, the lead's call.
- Weekday (fails the history sign), lag-1 (KILLED) and the adaptive lean (|t| ≤ 1.1) do not qualify.
- Full-cap sizing on one-sided days (aLLMonds 28 % full days) is the `size-k-180` question, which is already open.

## 4. Runs (MetaCentrum, `SF_EVAL_HUB_URL=http://127.0.0.1:8768`, same bundle in both arms)
Both arms use one bundle: `sf_harness.strategies.load_solar_anom:strategy` with `anom_c` 6 vs 0, after `git pull` to e872150 (night-off included). The paired stats come from `paired.py`, with outputs in `out_hist180.txt` and `out_live60.txt`.

| sample | variant / base run | n | Δ €/day | t | ex-top-5 €/day | months + / − |
|---|---|---|---|---|---|---|
| live 60 MW (`market_full --start 2025-07-31`) | `20261129T005531Z_dev_load_solar_anom_fa5bbc` / `20261129T005810Z_dev_load_solar_anom_824cd7` | 201 | **+2,443** | **2.27** | +1,155 (t 1.24) | 7 / 2 |
| history 180 MW (`market_historical --limit-mw 180`) | `20261129T005530Z_dev_load_solar_anom_fc83cd` / `20261129T005530Z_dev_load_solar_anom_e50bbb` | 549 | +910 | 0.71 | −315 | 12 / 6 |

- Live monthly Δ (k€): Aug +199, Sep +67, Oct −12, Nov −2, Dec +15, Jan +64, Feb +116, Mar +33.
- Live best days: 08-24 +62k, 10-27 +58k, 02-09 +54k. Worst days: 08-09 −73k, 10-17 −47k.

**Decision: HOLD** (pre-registered rule). History is ≥ 0, but live t 2.27 < 2.5 and the ex-top-5 result is weak.
- Not covered: the three self-impact Ks (0.0087 / 0.02 / 0.028) and a `bot/impact.clear_with_order` re-clear on live curves.
- Rough expectation at 180 MW: history says +0.9k €/day. Live 60 MW × 3 would be about +7k €/day before extra impact, which is an upper bound.
- It is the only gate-known signal found that matches what the leaders add beyond our side. It is the lead's call whether to K-check it before 03:00.
