# Kandidáti z origin/feat/live-round-inspector při 60/180 MW (2026-11-28, 21:40 UTC)

**Verdikt: nic nenasazovat před freeze.** Žádný kandidát nesplnil laťku (kladné @180 MW, t ≥ 2 na historii a nezáporné na live).

## Hypotézy s PASS/KEEP/HOLD/kladným výsledkem, které nejsou živě v masteru
| slug | výsledek ve větvi | stav |
|---|---|---|
| v2rs-channel-wind (coastal wind, 0840a2b) | HOLD: arch 20 MW +79 €/d t 2.28; live +208 €/d t 1.90 (winner's curse) | **fresh live (52 d) −99 €/d t −1.03 → KILL** (`v2rs-channel-wind-fresh`); response-search taky KILL |
| v2rb-hourly-da-bias | HOLD: live 20 MW +373 €/d t 1.86 (winner's curse); arch 20 MW −40 t −0.44; arch 180 MW (1 order) +47 t 0.07 | nenasazeno |
| swarm-two-sided | KEEP arch 180 MW +1311 €/d t 1.89 (93 % z 5 dnů), HOLD live +163 t 0.46, bez top-5 −291 €/d | nenasazeno |
| thermal-stack-fuel-price / -fresh | KEEP jako DA *forecast* (MAE live −8 €/MWh, t 7) — archiv NOISE/horší; exact-DA limit oracle +50 €/d t 0.05 | nemá obchodní edge v našem execution |
| v0-hour-mean, struct-all-v2, solar-geometry | už živě / nahrazeno (v2rs) | — |

## Měření @180/60/20 MW, 10 orderů/stranu, proti v2rs (agg20_0.5)
Engine `research/aggr/h1_hist` (re-clear zero-team křivek + realised − K·net), zaznamenané v2rb predikce, kandidát = přičtená delta
vydumpovaná z harnessu větve (`dump_coastal.py`, `dump_hourly_da.py`). **Okno jen 183 dní 2024-04-01..2024-09-30**
(harness `market_archive` dev panel), ne 550 d. Párový t denních rozdílů:

| kandidát | MW | 30 d €/d (t) | 90 d €/d (t) | celkem €/d (t) | nejhorší den |
|---|---|---|---|---|---|
| coastal wind | 180 | +19 (0.03) | +70 (0.25) | **−59 (−0.34)**, Σ −10.7k | −10.2k (2024-09-12) |
| coastal wind | 60 | +264 (1.20) | +117 (1.27) | +26 (0.38) | −5.3k |
| coastal wind | 20 | +89 (0.62) | +50 (0.94) | +55 (1.62) | −1.0k |
| hourly DA bias | 180 | +884 (0.90) | −466 (−0.95) | **+10 (0.03)** | −11.1k (2024-09-27) |
| hourly DA bias | 60 | +438 (1.12) | −200 (−0.90) | −21 (−0.14) | −6.8k |

Kontrola harnessem (1 order, 180 MW, `market_archive`): coastal on−off −167 €/d, t −0.92.
Base v2rs v okně: 36.0k €/d @180 MW.

## Co by se muselo přenést (kdyby) 
- coastal: `bot/coastal_wind.py` z větve + v `strategy_v2rb` přičíst `(adjusted−original)·price_per_gw/1000` ke spreadu (viz `sf_harness/strategies/coastal_wind.py:V2RSCoastalWind.adjust_spread`).
- hourly DA: `hourly_bias()` z `sf_harness/strategies/v2rb_replay.py` místo společného v2rd biasu v limitu.
Nedoporučeno.

Reprodukce: `nice -n 19 .venv/bin/python research/cand180/run.py` (daily_*.csv, summary.csv).
