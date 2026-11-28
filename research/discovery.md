# Discovery: generátor ceny a signály k gate

Data: `data/history/bf318d54…/` (zero-team), 2023-01-01 až 2024-12-31 UTC, 731 dní. Skripty: `/tmp/sfd/*.py` (dočasné),
znovupoužitelné funkce: `bot/features.py`. Všechna EUR čísla: walk-forward (měsíční refit na všech předchozích měsících),
test 2023-04-01 až 2024-12-31 (641 dní), obchod 180 MW v každé hodině podle znaménka predikce, PnL = 180 · sign · spread.

## TL;DR

- **DA** = clearing aukce, jejíž obnovitelné a inflexibilní nabídky jsou **pevný vážený blend providerů** (R² 1,0000).
- **Realised** = DA + **lineární imbalance cena**: `spread ≈ −0,0195·ΔSolar −0,0191·ΔWind +0,0211·ΔLoad −0,0100·ΔThermal − 0,8`
  (Δ = skutečnost − DA pohled, MW). 15min R² 0,909, hodinově 0,930. **Není** to merit-order re-clearing (to dá rmse 30 vs 13).
- Spread je tedy jen chyba DA pohledu × ~0,02 €/MWh/MW. Chyba je ex ante málo předvídatelná (OOS R² wind 0,04), ale **biasy** a
  **revize běhů** stačí: kombinovaný strukturální signál **35,4k EUR/den, t = 8,6, 20/21 měsíců v plusu** (oracle 168k/den).
- Po nákladech (DA impact 1,56 €/MWh @180 MW + hypotéza vlastního imbalance vlivu 3,5 €/MWh) a proporčním sizingu: **19,4k EUR/den, t = 5,3**.

## 1. Inventura

| Kategorie | Řádky | Na den | Obsah | K gate (12:00 UTC D−1)? |
|---|---|---|---|---|
| forecasts | 2 526 336 | 3 456 (3 tech × 4 prov × 3 běhy × 96 qh) | všechny běhy, `create_date_utc` = gate −17/−9/−1 h | **ano**, kompletní, žádný chybějící běh v historii |
| outlook_15m / _hourly | 70 176 / 17 544 | 96 / 24 | poslední běh každého providera, installed, `thermal_announced_mw` | **ano** (= běh l1, ověřeno 0,0 diff) |
| prices_hourly | 17 544 | 24 | DA, realised, spread, volume + outlook + skutečné fundamenty | DA/realised D **ne**; outlook ano |
| prices_15m | 70 128 | 96 | DA (hodinová, ×4), realised 15m | ne (ex post) |
| day_ahead_curves | 12 894 935 | ~17 640 (~735 bodů/h) | supply/demand schody, cena −89,8 až 1200 | jen minulé dny |
| base_truth_15m | 70 128 | 96 | solar, wind, demand, thermal_available | **ne** (ex post) |
| thermal_notices | 1 886 verzí, 693 událostí | – | jednotky CCG/COA/LIG/NUC/OCG, verze 1–7 | ano, filtr `published_utc ≤ gate`, poslední verze |
| commodity_quotes | 801 540 | 1 run/den × 3 × 365 splatností | gas, coal (€/MWh_th), co2 (€/t) | ano, `trade_date ≤ gate` |

Konec historie: realised null pro 12 posledních hodin (2024-12-31 12–23 UTC). Mean DA 104,4 €/MWh (sd 44,6),
realised 103,1 (sd 68,2), spread −1,29 (sd 50,6).

## 2. Generátor realised ceny

**Re-clearing DA křivek se skutečností nesedí:** posunutí supply o ΔR, demand o ΔL a termiky o ΔT a nové protnutí dává
corr 0,908, rmse 30,1 €/MWh. Lineární model nerovnováhy je o polovinu přesnější:

| Model (spread, 15 min) | R² | rmse €/MWh |
|---|---|---|
| `imb = ΔS+ΔW−ΔL+ΔT`, jeden koeficient (−0,0184) | 0,886 | 18,5 |
| zvlášť ΔS, ΔW, ΔL, ΔT (koef. výše) | **0,909** | **16,6** |
| + imb², imb³, imb⁺ | 0,887 | 18,4 (nelinearita zanedbatelná) |
| + imb × DA, imb × gas | beze změny (koef. 0,0000) | |
| hodinově, ΔR, ΔT | 0,930 | 13,4 |

- Sklon je **stejný ve všech režimech** reziduální poptávky: renew 0,018–0,021, thermal 0,009–0,012 (DA 55 → 158 €/MWh).
- Termika má poloviční váhu (0,010 vs 0,0195). Interpretace: výpadek jednotky, která by stejně nejela, nic nestojí.
- **Komodity spread nevysvětlují** (rezidua na gas/coal/co2: R² 0,004). Komodity řídí **úroveň** DA:
  `DA ≈ 63 + 0,009·resid_load − 0,005·thermal_ann + 1,30·gas + 0,15·coal + 0,44·co2`, R² 0,91. Marginální palivo je nejspíš plyn
  (s předpokládanou účinností CCGT 55 % a 0,37 t CO2/MWh: gas/0,55 + 0,37·co2 ≈ 85 €/MWh vs medián DA 96; účinnosti nejsou z dat).
- Scarcity: v DA křivkách až 1200 €/MWh, ale realised max 398, min −231; extrémy jsou jen extrémní nerovnováhy (bin |imb| > 4,4 GW:
  spread +98 / −112).
- Rezidua (sd 16,6) mají autokorelaci 0,36 (lag 1 qh), 0,13 (lag 1 den) a malý hodinový tvar (±2,5 €). K gate nepředvídatelná.

## 3. Generátor DA a provideři

DA clearing z historických křivek reprodukován přesně (medián chyby 0, max 5,3 €/MWh). Supply bid ≤ 0 € = obnovitelné, OLS na
provider forecasty:

| Tech | Váhy F1 / F2 / F3 / F4 (DA pohled) | Fit |
|---|---|---|
| solar | 0,366 / 0,069 / 0,377 / 0,188 | supply≤0 vs blend: R² 1,0000, rmse 13 MW |
| wind | **0,664** / 0,212 / 0,054 / 0,070 | (dtto, společně se solar) |
| load | 0,25 / 0,25 / 0,25 / 0,25 | min demand vs průměr: rmse 49 MW |
| thermal | `thermal_announced_mw` = 33 925 − ohlášené výpadky k gate | supply nad 0 € přesně = announced |

Nukleární blok 4,7–9,2 GW za 0–20 €/MWh, zbytek termiky dle paliva.

**Přesnost (15 min, skutečnost − forecast, poslední běh):**

| Tech | Provider | bias MW | RMSE MW | poznámka |
|---|---|---|---|---|
| solar | F1 / F2 / F3 / F4 | −138 / −129 / −166 / −24 | **1891** / 1957 / 1920 / 1983 | F4 tvar: podstřel ráno, přestřel odpoledne (+257 v 16 h) |
| solar | DA blend | −127 | 1771 | |
| wind | F1 / F2 / F3 / F4 | +672 / **+212** / +664 / +317 | 2131 / **2071** / 2235 / 2118 | všichni podstřelují, bias roste přes den (F1 +530 → +800) |
| wind | DA blend | **+549** | 2006 | DA převáží F1 → systematicky moc nízký wind → spread −10,5 € v průměru |
| load | F1 / F2 / F3 / F4 | +73 / +76 / +73 / +55 | 1158 / 1234 / **1157** / 1187 | F4 hodinový tvar: +993 v 07 h, −471 v 23 h |
| load | DA blend | +69 | 1059 | F4/4 ≈ ±250 MW → ±5 € hodinový spread |

Chyby providerů korelují 0,68–0,84, takže průměr pomáhá jen málo. Walk-forward OOS R² predikce (skutečnost − DA pohled) z gate dat:
wind 0,040 (l1+l9), load 0,024 (l1+l9+hodina), solar 0,006. **Revize běhů nesou informaci:** změna DA pohledu z běhu −9 h na −1 h
predikuje další pohyb stejným směrem (forecasty nedoreagují), sám signál `wind_rev` = 18,1k EUR/den.

## 4. Thermal notices

- `thermal_announced_mw` = 33 925 − výpadky ohlášené k gate (reziduum medián 0, mean −51 MW).
- Skutečnost je v průměru **o 727 MW níž** než ohlášeno: −379 MW z notices publikovaných po gate, −298 MW nikdy neohlášeno.
- 32 % událostí je ohlášeno až po začátku výpadku (NUC 40 %). 78 % revizí **prodlužuje** konec (mean +7,5 h), MW se nemění.
- Gate-known prediktor: `returning_outage_mw` = MW výpadků, které podle notice skončí mezi gate a koncem dané hodiny
  (počítají se jako zpět). Korelace s post-gate dodatečným výpadkem −0,49:

| returning_outage_mw | hodin | ΔT (skut. − ohlášeno) | post-gate notices | spread €/MWh |
|---|---|---|---|---|
| 0 | 6 156 | −494 | −103 | −2,3 |
| 0–500 | 3 459 | −624 | −262 | −8,2 |
| 500–1000 | 3 442 | −712 | −358 | −0,7 |
| 1000–2000 | 3 350 | −1 015 | −702 | +1,5 |
| > 2000 | 1 125 | −1 509 | −1 347 | **+15,3** |

## 5. Signály k gate, walk-forward (180 MW, sign, bez impactu)

`struct_*` = `SPREAD_PER_MW[tech] · E[skutečnost − DA pohled | gate]`, E[...] z ridge na všech 12 bězích (load + hodinové dummies,
thermal = returning_outage + hodina). Samostatné signály = jednorozměrná OLS na trénovacích datech, obchod podle znaménka.

| Signál | corr | hit | EUR/den | EUR/den 2024 | t | posl. 90 d | po nákladech, prop. sizing |
|---|---|---|---|---|---|---|---|
| **struct_all** (vše) | 0,198 | 57,2 % | **35 354** | 33 237 | **8,6** | 32 726 | **19 403** (t 5,3) |
| ridge_all (všechny gate sloupce) | 0,145 | 55,7 % | 30 542 | 31 550 | 6,2 | 23 035 | 11 903 |
| wind_rev (l1 − l9 DA pohledu) | 0,119 | 53,1 % | 18 079 | 21 287 | 3,7 | 26 677 | 7 402 |
| struct_load | 0,103 | 53,2 % | 16 206 | 14 729 | 4,1 | 11 513 | 5 588 |
| solar_rev | 0,077 | 52,1 % | 15 838 | 18 227 | 3,2 | −17 898 | – |
| returning_outage | 0,044 | 53,0 % | 15 402 | 22 548 | 2,7 | 19 383 | 1 595 |
| struct_wind | 0,119 | 51,4 % | 11 001 | 12 836 | 2,1 | −34 889 | – |
| hour_mean (≈ strategie v0) | 0,051 | 51,2 % | 8 778 | 5 478 | 2,9 | −12 196 | 485 |
| wind F2 − F1 | 0,018 | 49,5 % | 4 541 | 5 245 | 0,9 | −52 840 | – |

Ablace `struct_all` (EUR/den bez dané složky): bez wind 13 715 (wind přidává **+21,6k**), bez thermal 24 687 (+10,7k, z toho
returning_outage +3,3k), bez load 31 246 (+4,1k), bez solar 31 932 (+3,4k). Wind jen z posledního běhu: 35 739 (revize už zachytí
re-vážení providerů); solar jen z posledního běhu 31 870 (solar revize přidávají +3,5k).

Měsíčně `struct_all` (kEUR): 20 z 21 měsíců kladných, nejhorší 2024-12 −192k, nejlepší 2024-11 +1 970k. Edge je rovnoměrně
přes hodiny (945–1 963 EUR/den na hodinu).

**Náklady.** DA impact z křivek (price taker, zero-team): buy 180 MW +1,56 €/MWh (medián 0,58, p75 1,46, max 33), 60 MW +0,51.
Hypotéza (neověřená, zero-team data to neukáží): naše nedodané MWh jsou systémová nerovnováha, takže 180 MW long posune realised o
−0,0195·180 = −3,5 €/MWh. Při lineárním nákladu k = 0,028 €/MWh/MW je optimum `q = clip(spread_hat / (2k), ±180)`.

| struct_all | EUR/den | t | ø |MW| |
|---|---|---|---|
| sign, bez nákladů | 35 354 | 8,6 | 180 |
| sign, jen DA impact | 28 621 | 6,9 | 180 |
| sign, plné náklady | 13 469 | 3,3 | 180 |
| sign jen když |pred| > 5 €, plné náklady | 18 728 | 5,0 | 126 |
| proporční, plné náklady | **19 403** | 5,3 | 127 |
| proporční, jen DA impact | 29 654 | 7,4 | 162 |

## Top 5 signálů (EUR odhad, walk-forward 641 dní, 180 MW)

1. **Wind bias + revize vůči DA pohledu** (DA váží F1 0,664, F1 podstřeluje o 672 MW): marginálně **+21,6k EUR/den** ve struct_all;
   samotná revize `wind_rev` 18,1k/den (t 3,7).
2. **Neohlášené a prodloužené výpadky termiky** (−727 MW průměr, `returning_outage_mw`): marginálně **+10,7k/den**; samotný
   returning_outage 15,4k/den (t 2,7), spread +15 €/MWh když > 2 GW.
3. **Load: hodinový tvar F4 + revize** (průměr 4 providerů v DA, F4 ±1 GW tvar): samostatně **16,2k/den** (t 4,1), marginálně +4,1k.
4. **Solar revize běhů** (−9 h → −1 h): samostatně **15,8k/den** (t 3,2), marginálně +3,4k; posledních 90 dní záporné.
5. **Hodinový průměr spreadu** (v0): **8,8k/den** (t 2,9), ve struct_all plně obsažen, po nákladech ~0.

Kombinace = **struct_all 35,4k EUR/den bez nákladů, ~19k EUR/den po nákladech** při proporčním sizingu.

## Rizika a otevřené otázky

- Live realised obsahuje impact týmů; pokud všichni obchodují stejný wind bias, jejich nerovnováha ho sama vymaže (sklon 0,0195 €/MW).
- Hypotéza vlastního imbalance impactu −3,5 €/MWh @180 MW: ověřit na prvních live výsledcích (`own_results`, realised vs model).
- Prosinec 2024 je jediný záporný měsíc (−192k). Live data začínají 2025-01-01, hned po něm.
- Koeficienty `SPREAD_PER_MW` a `DA_WEIGHTS` jsou konstanty z celé historie (in-sample), ve walk-forwardu nebyly refitované.
  Jsou ale strukturální (R² 1,0 a 0,91), drift v čase jsem nepozoroval (měsíční rezidua ±4 €).

## Použití v bot/features.py

```python
from bot.features import gate_frame, fit_struct_model, gate_inputs, predict_spread
model = fit_struct_model(gate_frame(HISTORY_DIR))                 # jednou při startu, ~2 s
X = gate_inputs(brief["products"], forecasts["rows"], notices["rows"])  # k gate, ~0,03 s
pred = predict_spread(model, X)   # spread_hat €/MWh + složky spread_solar/wind/load/thermal
```

Ověřeno: walk-forward přes `fit_struct_model`/`predict_spread` reprodukuje výzkumný signál (max diff 6e-10, 35 354 EUR/den);
`gate_inputs` z feed řádků (stringové timestampy jako z API) dává stejné featury jako historie (diff 0) na 3 dnech;
chybějící běh providera spadne na předchozí běh.
