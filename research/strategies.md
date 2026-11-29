# SF hackathon: strategie, gate a live výsledky

Stav k 28. 11. 2026, ~20:45 CET. Rozhodnutí se zapisují do [../FINDINGS.md](../FINDINGS.md). Průběžný stav je v note-mcp `sf-live-status` (od 2026-11-28 23:45 UTC nedostupné spolu s VM).

## Gate @20 MW (`bot/_v2_backtest.py`, walk-forward 2023-07-01..2024-12-31)

Backtest se self-impactem: ordery se vloží do DA křivek, proběhne re-clear přes `bot/impact.clear` a realised se posune o −0,0195·net.
Model se refituje denně a trénuje jen na datech před gate. Jeden order na stranu a produkt.

| Strategie | 30 d | 90 d | 180 d | Celkem | Obch. hodin | Sharpe (denní) |
|---|---|---|---|---|---|---|
| v0 `strategy_v0.py` (hodinový průměr) | 21,9k | 113k | 117k | 257k | 1 083 | 3,6 |
| v1 `strategy_v1.py` | 8,9k | 401k | 782k | 1,81M | 9 026 | 6,1 |
| **v2 s feeds** | **54,0k** | **559k** | **1,01M** | **2,60M** | 9 456 | **8,4** |
| v2 bez feeds (jen brief outlook), **live** | 27,1k | 449k | 866k | 2,03M | 9 162 | 6,7 |
| v2 s Ŝ jen z discovery `predict_spread` | −14,6k | 414k | 724k | 2,20M | 8 805 | 7,8 |

Hodnoty jsou EUR za okno, ne za den.
v2 = v1 featury + strukturální spread (imbalance ridge podle technologie) + `q = min(limit, |Ŝ|/(2·0,0195))` + limitní ceny (bez cap/floor).

## Live (sim. dny 2025-01-01..01-13, `runs/live/pnl.jsonl`)

| Sim. den | Strategie | PnL EUR | MWh | Fill | Hit |
|---|---|---|---|---|---|
| 01-01 | v0 | −2 076 | 40 | 1,00 | 0,00 |
| 01-02 | v0 | 1 098 | 40 | 1,00 | 1,00 |
| 01-03 | v0 | 2 385 | 40 | 1,00 | 1,00 |
| 01-04 | v0 | 441 | 60 | 1,00 | 1,00 |
| 01-05 | v2 | 10 972 | 480 | 1,00 | 0,92 |
| 01-06 | v2 | 2 691 | 260 | 0,54 | 0,69 |
| 01-07 | v2 | 25 150 | 352 | 0,77 | 0,83 |
| 01-08 | v2 | 19 284 | 440 | 0,92 | 0,95 |
| 01-09 | v2 | 16 972 | 396 | 0,83 | 0,70 |
| 01-10 | v2 | −2 689 | 385 | 0,85 | 0,40 |
| 01-11 | v2 | −8 831 | 380 | 0,79 | 0,37 |
| 01-12 | v2 | 16 077 | 460 | 0,96 | 0,96 |
| 01-13 | v2 | 15 939 | 480 | 1,00 | 0,92 |

- Součet: v0 +1 848 EUR za 4 dny, v2 +95 565 EUR za 9 dní (~10,6k/den).
- Leaderboard ve 20:41 CET (as of 2025-01-12 12:00): **rank 2/21, +75 311**. Před námi je aLLMighty aLLMonds s 83 765.
- Live v2 vydělává řádově víc než backtest v2 bez feeds za posledních 30 dní (~0,9k/den). Možné příčiny: lednová volatilita,
  nižší DA impact v live (0,0041/MW proti 0,0087) a šum z 9 dní. Porovnání se z-skóre dělá monitor (`research/live_monitor.md`).

## Rozpracované (fan-out 21:00 CET)

| Úkol | Vlastník | Výstup |
|---|---|---|
| Feeds patch `run.py` + restart před 00:00 | c90498d0 (jediný s klíčem) | v2 s feeds live |
| Gate v2 vs v3 (kalendář) při 60/180 MW, žebříček, β, K ∈ {0,0195; 0,0236; 0,028} | fanout:1 | verdikt do 22:00 v `sf-live-status` |
| Živý test realised self-impactu | delegát (read-only) | `research/live_impact.md`, REALISED_K do 23:30 |
| Rollback pravidlo v2→v0 + monitor | delegát (read-only) | `research/live_monitor.md`, `research/scripts/live_monitor/check.py` |

`bot/strategy_v3.py` a `bot/_v3_core.py` (v2 + víkend×hodina a den v týdnu, podle diag B) existují, ale nejsou commitnuté ani gated.
