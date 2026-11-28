# Price impact v DA aukci a sizing (28. 11. 2026)

Kód: `bot/impact.py` (čisté funkce, bez I/O při importu; import 2 ms, 24 h × 8 clearingů 6 ms).
Data: `data/history/bf318d54…/day_ahead_curves` + `prices_hourly`, 2023-01-01 až 2024-12-31, 17 544 hodin, UTC (= market_tz).

> **Pozor: zero-team historie.** Všechna čísla jsou bez ostatních týmů. Na živém trhu jsou v křivkách i jejich ordery. Pokud obchodují stejným směrem (např. tentýž zjevný hodinový bias), posunou DA pro všechny, a to o celkový objem, ne jen o náš. **Historický impact je proto dolní mez.** Scénáře s ostatními týmy jsou v oddílech 2b a 3.

## 1. Rekonstrukce clearingu: 100 %

Pravidlo z `kit/05_data-reference.md`: i = první index, kde `supply >= demand`. Pokud `supply[i-1] >= demand[i]`, crossing leží na schodu kupujících, takže cena je `price[i-1]` a objem `min(S[i-1], D[i-1])`. Jinak cena `price[i]` a objem `min(S[i], D[i])`.

| varianta | přesná shoda ceny (<1e-3) | max chyba |
|---|---:|---:|
| jen „první cena, kde S ≥ D“ | 91,15 % | 5,30 EUR/MWh |
| + pravidlo schodu kupujících (`bot/impact.py:clear`) | **100,00 %** (17 544/17 544) | 0 |
| objem (`day_ahead_volume_mw`) | **100,00 %** | 8e-11 MW |

## 2. Impact podle objemu (price-taker, nepříznivý posun DA v EUR/MWh)

Buy přičte v ke všem cenám poptávky, sell přičte v k nabídce. Buy a sell jsou téměř symetrické. Tabulka ukazuje buy, sell se liší o ≤ 0,05.

| v [MW] | P(impact = 0) | medián | průměr | p75 | p90 | p95 | p99 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 | 82 % | 0,00 | **0,17** | 0,00 | 0,47 | 1,00 | 3,0 |
| 60 | 57 % | 0,00 | **0,52** | 0,46 | 1,35 | 2,22 | 7,9 |
| 120 | 30 % | 0,29 | **1,03** | 0,98 | 2,12 | 4,40 | 13,5 |
| 180 | 13 % | 0,58 | **1,56** | 1,45 | 3,00 | 6,97 | 19,1 |
| 360 | 1 % | 1,32 | 3,08 | 2,81 | 6,15 | – | – |

- **Průměr je lineární:** 8,6 EUR/MWh na GW (k = 0,0086 EUR/MWh/MW), stejně od 20 MW do 3 GW. Medián je do 60 MW nulový. Náklad nesou vzácné skoky přes mezery v merit orderu, proto sizing používá průměr (PnL je v impactu lineární).
- **Podle hodiny:** průměr při 180 MW je 1,25–1,87 (buy) a 1,27–1,80 (sell). Hodina vysvětluje do ±15 %, což je na úrovni šumu. Hodinový profil je v `PROFILE`, prakticky ale stačí konstantní k.
- **Podle režimu** (decily forecastu residual load = load − solar − wind, průměr b180 / p90):
  - nejnižší decil (přebytek OZE, DA ~35): **2,9 / 13,0**, skok mezi OZE a konvenčními zdroji,
  - decily 2–4 (DA 75–85): 0,5–0,9 / 1,2–1,5,
  - decily 6–7 (DA 100–120, přechod mezi palivy): 2,3–2,9 / 5,5–7,9,
  - nejvyšší decily: 0,9–1,5.
  - Podle hladiny DA: > 200 EUR má 29 % hodin b180 > 5, pásmo 60–90 jen 3 %.
- **Den předem impact nepředpovídá:** korelace impactu stejné hodiny d vs d−1 je 0,01 (Spearman 0,07). Lokální tvar křivky u clearingu je idiosynkratický. Včerejší uvolněná křivka proto nepomůže víc než průměr. Pomůže jen k odhadu toho, kolik objemu přidávají ostatní týmy (v živých křivkách jsou jejich ordery).

### 2b. Herding: ostatní týmy na stejné straně (přidáno k zero-team křivkám)

| celkový objem na straně [MW] | medián | průměr | p90 | p99 |
|---:|---:|---:|---:|---:|
| 500 | 1,97 | 4,27 | 9,4 | 35,8 |
| 1 000 | 4,36 | 8,65 | 26,1 | 53,9 |
| 2 000 | 9,54 | 17,7 | 42,5 | 68,0 |
| 3 000 | 18,2 | 27,1 | 53,1 | 78,9 |
| 5 000 | 49,5 | 46,7 | 74,9 | 96,9 |

Pro srovnání: medián |spread| je 30 EUR/MWh, ale *očekávaná* hrana hodinového biasu je jen 3–9 EUR/MWh (FINDINGS, `sf-live-status`). Už 500–1 000 MW stejnosměrného toku od ostatních (např. 5 týmů × 180 MW) sní celý edge v0.

## 3. Sizing a limitní cena

**Optimum:** PnL(v) = v · (s − k·(W + v)), kde W je stejnosměrný tok ostatních. Odtud v\* = (|s| − k·W) / (2k).
- Bez ostatních (W = 0, k = 0,0086): v\* = 58 · |s| MW, takže **plný cap 180 MW od |s| ≥ 3,1 EUR/MWh**.
  `optimal_volume(s, 12, 180)` vrací: s = 0,5 → 29 MW, 1 → 60, 2 → 108, 3 → 161, ≥ 4 → 180.
- S W = 1 000 MW se vyplatí obchodovat až od |s| > 8,6. Při s = 10 vychází 62 MW.
- Při capu 20 a 60 MW (do 04:00) je plný cap optimální už od |s| ≥ 0,35, resp. 1,0. **Do 04:00 impact sizing prakticky neomezuje, rozhoduje znaménko a síla signálu.**

**Limit místo cap/floor** (`/tmp/impact/limit2.py`): 13 208 hodin, kauzální signál = trailing 60denní průměr spreadu dané hodiny (lag 2 dny, |ŝ| > 3, medián |ŝ| = 9,1, realizovaná hrana 4,3 EUR/MWh), objem 180 MW. Limit je L = DA0 + frac·ŝ, kde DA0 je zero-team DA, idealizace odhadu DA. Výsledky v tis. EUR za 2 roky:

| tok ostatních W | taker (cap/floor) | L = DA0 ± 3 | **L = DA0 + 0,25·ŝ** | L = DA0 + 0,5·ŝ | L = DA0 + 1·ŝ |
|---:|---:|---:|---:|---:|---:|
| 0 | 6 511 | 7 553 | **7 864 (+21 %)** | 7 605 | 7 360 |
| 500 | −3 568 | 2 887 | **3 593** | 3 117 | 2 199 |
| 1 000 | −13 698 | 57 | **988** | 781 | −1 442 |
| 3 000 (δ = 1/3/10) | −55 714 | −434 | – | – | – |

- Taker při 180 MW platí vlastní impact 1,53 EUR/MWh, tj. ~36 % hrubé hrany tohoto slabého signálu. Limit se vyhne hodinám se skokem a i bez ostatních týmů přidá +21 %.
- S herdingem je rozdíl řádový: limit zabrání nákupu nad hranou. Při W = 1 000 MW plníme jen ~42 MW z 180, ale ve zbylých hodinách nepřiplácíme.
- **Limit chrání jen tak dobře, jak dobrý je odhad DA.** Live DA0 neznáme. Prakticky L = DA_hat + 0,25·ŝ, kde DA_hat je forecast DA. Ekvivalentně pro buy L = r_hat − 0,75·ŝ. Chyba DA_hat přidá šum do fillu. Netestováno, je to další krok.
- Herd v simulaci mění jen DA, realised ne. Hra ale uvádí, že nedodané ordery můžou ovlivnit settlement (balancing). Zero-team historie to neukáže.

### 3b. Impact na realised (odvozený, neměřený)

Discovery (`research/discovery.md`) zjistilo, že realised je lineární imbalance cena: zhruba −0,0195 EUR/MWh na MW přebytku. Náš DA buy se fyzicky nedodá, takže v reálném čase vznikne přebytek a realised klesne. U sell je to symetricky: nedostatek, realised vzroste. Oba směry jdou proti nám. V zero-team historii to ověřit nejde, efekt je **odvozený z regrese**.

Kdyby platil, celkové k = 0,0086 (DA) + 0,0195 (realised) = **0,028 EUR/MWh na MW**. Pak v\* = 17,6·|ŝ| a plný cap vychází takto:

| cap | plný cap od \|ŝ\| ≥ | `optimal_volume(ŝ, h, cap, realised_k=0.0195)` |
|---:|---:|---|
| 20 MW | 1,1 | ŝ = 1 → 17 MW |
| 60 MW | 3,4 | ŝ = 2 → 36, 3 → 54 |
| 180 MW | **10** | ŝ = 3 → 54, 5 → 87, 7 → 122, 10 → 173 |
| 180 MW, W = 1 000 | 40 | ŝ = 30 → 27 MW |

Realised impact v herd scénáři nesou i ostatní týmy (W + v), takže stejnosměrný herding je ještě dražší, než ukazuje oddíl 2b. Limitní cena tuto složku **nechrání**, protože se týká realised, ne DA. Chrání před ní jen menší objem.

### 3c. Ověření realised koeficientu (`/tmp/impact/rt.py`)

Spread jsem regresoval na nerovnováhu vůči DA rozvrhu odvozenému přímo z křivek: OZE = supply při ceně ≤ 0, inflexibilní load = demand na max ceně. 17 532 h, R² 0,931, rezidua 13,3 EUR/MWh.

| člen | koeficient (EUR/MWh na MW) |
|---|---:|
| OZE (skutečnost − rozvrh) | −0,0192 |
| load (skutečnost − rozvrh) | +0,0210 |
| **čistá long pozice systému** | **−0,0196 ± 0,00004** |
| termika (dostupná − ohlášená) | −0,0109 |
| volná termika vs DA rozvrh | −0,0005 (zanedbatelné) |

- Cena reaguje na čisté MW nerovnováhy, ze kterého zdroje pochází, nehraje roli.
- Je stabilní po hodinách (−0,0191 až −0,0200), letech (−0,0195 / −0,0196) i znaménku (long −0,0194, short −0,0190).
- Lokálně u nuly je sklon strmější (|net| < 200 MW: −0,030), takže 0,0195 je spíš dolní odhad.

**Potvrzeno:** koeficient ≈ 0,0195 na MW, pokud se naše pozice počítá jako nerovnováha.

**Neověřitelné z historie:** zda se naše pozice jako nerovnováha opravdu počítá. Bez týmů je DA rozvrh přesně roven DA view, takže obě vysvětlení dávají stejná data. Opora je jen v pravidlech hry. Live test: residuum realised oproti modelu z fundamentů regresovat na čistý tok týmů z živých křivek.

## Doporučené pravidlo

1. **Velikost:** `v = optimal_volume(ŝ, hour, cap, others_mw=W, realised_k=REALISED_K_IMBALANCE)`. S realised složkou: plný cap 20 MW od |ŝ| ≈ 1, 60 MW od 3,4, 180 MW od 10. Pod tím platí v ≈ 17,6·|ŝ|. Jen s měřenou DA složkou (realised_k = 0) by to bylo 58·|ŝ| a plný cap od 3,1. Dokud živé výsledky (`own_results` vs. realised bez nás) realised složku nevyvrátí, doporučuji ji zapnout, protože chyba na opačnou stranu je dražší. V 04–08 fázi nastav W podle toku týmů z živých křivek.
2. **Cena:** nikdy cap/floor. `price = limit_price(DA_hat, ŝ, frac=0.25)`. Od 04:00 lze použít 10 orderů na stranu jako žebřík (víc MW na limitech blíž DA_hat), který z limitu udělá vlastní poptávkovou křivku.
3. **Kalibrace live:** z uvolněných živých křivek (`GET /api/game/day-ahead-curves`, obsahují ordery týmů) spočítej `impact_taker` a porovnej s historickým rozdělením. Poměr nastav jako `scale` v `impact_mw` / `optimal_volume`.

## API (`bot/impact.py`)
- `clear(price, supply, demand) -> (price, volume)`: přesný clearing.
- `clear_with_order(p, S, D, side, volume, limit=None) -> (clearing_price, fill_mw)`, `impact(...)`, `impact_taker(p, S, D, side, volumes)` (vektorově).
- `impact_mw(hour, side, volume, others_mw=0, scale=1)`: historický průměrný nepříznivý posun.
- `optimal_volume(expected_spread, hour, cap, side=None, others_mw=0, scale=1)`.
- `limit_price(expected_da, expected_spread, frac=0.25)`.

Analytické skripty jsou dočasně v `/tmp/impact/` (`recon.py`, `calc.py`, `big.py`, `pred.py`, `limit2.py`, `check.py`).
