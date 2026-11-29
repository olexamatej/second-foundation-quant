# sim_realised — jak simulátor tvoří realised cenu (úkol 2a)

**Verdikt 180 MW: KILL** (kandidát `curve_p2`, merit-order re-clear term v Ŝ).
Kritérium: OOS t ≥ 2 v gate enginu (550 dní) **a** kladný live replay. Nesplněno: hist t 1.62, live −1 255 €/d (t −0.93).

`[V]` = ověřeno na datech, `[O]` = odhad/interpretace.

## 1. Fundamenty → realised
- `[V]` Hodinová lineární mapa `spread = bS·dS + bW·dW + bL·dL + bT·dT + c` (d* = realised − DA blend/announced):
  R² 0.931 historie, 0.931 live se **stejnými koeficienty** (≈ −0.0195/−0.0191/+0.0211/−0.0108 €/MWh per MW). Shoda s discovery.md.
- `[V]` 15min spread má diskrétní stupně: |spread| = 14.74342 (2 788×), 23.41641 (523×), 34.64752 (156×), 47.94733 (62×); přesně opakované hodnoty ≈ 7 % čtvrthodin. sign/tanh člen přidá jen ~0.001 R².
- `[O]` Stupně = prémie/deadband (dual pricing) na nepozorované „pravé“ imbalanci; parametry neidentifikovány.
- `[V]` Re-clear zero-team křivek o realised short vysvětlí ~27 % reziduální variance (hodinové rmse 13.45 → 11.22, R² 0.930 → 0.951, t 87).
- `[O]` Zbytek ≈ AR šum (autokorelace lag 1 h 0.43, lag 24 h 0.10), ne chybějící fundament.

## 2. Závislost na net pozici týmů
- `[V]` Live reziduum mapy vs Ŝ: sklon **−0.223 (t −16)**, v zero-team historii +0.054. Roste v čase (Jul −0.29, Aug −0.31). Vlastní net po kontrole Ŝ vypadne.
- `[O]` Crowd herding na stejný signál ubírá ~22–30 % predikovaného spreadu. Nejde přes realised fundamenty (mapa beze změny), ale jako separátní imbalance/DA impact. → relevantní pro crowd180 / crowd_mech.

## 3. Dekompozice live chyby Ŝ (sd 56.3 €/MWh)
- `[V]` 92.6 % variance = chyba předpovědi fundamentů (neodstranitelná mapou), 7.4 % = chyba mapy, kovariance ≈ 0.
- Bias: fundamenty −8.4, mapa +3.9 €/MWh. Perfektní mapa sníží MSE max o ~7 %.
- Pozn.: „R² 0.91“ ze zadání je hindsight R² mapy; live Ŝ má corr jen 0.15 s realised spreadem.

## 4. Kandidát a backtest (gate engine `thermal_feeds/evaluate.settle`, agg20_0.5, 10 obj./stranu)
| varianta | MW | Δ €/d hist (550 d) | t | holdout30 Δ / t | live Δ €/d (139 d) | t |
|---|---|---|---|---|---|---|
| curve_p2 | 180 | +774 | 1.62 | +1 591 / 1.64 | −1 255 | −0.93 |
| curve_p2 | 60 | +325 | 1.66 | +328 / 0.83 | −635 | −1.27 |
| curve_true (hindsight σ) | 60 | +698 | 2.22 | +682 / 1.15 | – | – |

Base 180 MW = 31 043.8 €/d (shoda s thermal_feeds baseline). Kandidát se nedeployuje, žádný strategy soubor.
`curve_true` t 2.22 na 60 MW → podnět pro 2b (rekonstrukce křivek), ne pro 180 MW.

## Reprodukce
```
uv run python -I research/sim_realised/build.py          # out/hist15.parquet
uv run python -I research/sim_realised/curve_term.py     # out/reclear_h, exante_hist
uv run python -I research/sim_realised/backtest.py       # out/summary_hist.csv
uv run python -I research/sim_realised/live_frame.py     # out/live_h.parquet (cache /tmp/sr z API + VM runs/live)
uv run python -I research/sim_realised/live_replay.py    # out/summary_live.csv
uv run python -I research/sim_realised/realised_model.py --self-check   # 9/9 PASS
```
Data v `out/` se necommitují.
