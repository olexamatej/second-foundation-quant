# Analýza historických a živých dát trhu

Historický archív obsahuje simulovaný trh bez príkazov súťažných tímov. Live index na VM naň nadväzuje
hodinovými vstupmi, výsledkami trhu a výsledkami nášho tímu. Predmet predikcie je hodinový
`spread_eur_mwh = zúčtovacia cena − cena day-ahead aukcie`. Výsledok tímu preberáme zo zverejneného
`pnl_eur`. Pri vysvetľovaní ho porovnávame so súčinom čistej vyplnenej energie a spreadu.

## Pokrytie VM

Snapshot `57f09524a8884085a2d9e013f234393e`, posledný záznam watchera **28. 11. 2026 20:36:04 UTC**.
Dátumy dodávky v tabuľke sú v simulačnom čase. Priebežné údaje sa menia po zverejnení ďalších hodín.

| Zdroj | Rozsah dodávky UTC | Pokrytie |
| --- | --- | --- |
| Historický archív | 2023-01-01 až 2024-12-31 | 731 dní a 17 544 hodinových produktov. Archív vychádza zo stavu 2024-12-31 o 12:00 UTC. |
| Hraničný deň v API | 2024-12-31 | API má už 24 zúčtovaných hodín. Pri spájaní nahradí chýbajúce hodinové výsledky po poludní. |
| Live trh | 2025-01-01 až 2025-03-09 | 68 dní bez medzery, 1 632 hodinových produktov, 1 608 aukčných cien, 1 596 spreadov a 1 509 hodín so zverejneným tímovým PnL. |
| Zúčtované live dni | Do 2025-03-07 vrátane | 66 kompletných dní. |
| Čiastočne zúčtovaný deň | 2025-03-08 | 24 aukčných cien a 12 spreadov, posledná zúčtovaná hodina začína o 11:00 UTC. |
| Najnovší deň v indexe | 2025-03-09 | Brief a 24 hodinových výhľadov. Aukčné a zúčtovacie ceny sú zatiaľ prázdne. |

Live export obsahuje **270 verzií denných odpovedí**, **6 456 hodinových riadkov naprieč verziami** a
**68 briefov**. Každý aktuálny live deň má brief s rovnakým ID kola a revíziou histórie. Riadky
s nulovou hodnotou zachovávame. Prázdne polia a nezverejnené výsledky nechávame prázdne.

## Surové zdroje

| Zdroj | Riadky | Obsah |
| --- | ---: | --- |
| Historické `outlook_hourly` / `outlook_15m` | 17 544 / 70 176 | Otvárací výhľad po hodinách a štvrťhodinách. |
| Historické `forecasts` | 2 526 336 | Štvrťhodinová predpoveď soláru, vetra a spotreby. Štyria provideri a tri vydania vzhľadom na gate. |
| Historické `prices_hourly` / `prices_15m` | 17 544 / 70 128 | Aukčné a zúčtovacie ceny, objemy a spread. |
| Historické `base_truth_15m` | 70 128 | Skutočná výroba, spotreba a dostupnosť termiky. |
| Historické `thermal_notices` | 1 886 | Revízie oznámených odstávok. |
| Historické `commodity_quotes` | 801 540 | Kotácie plynu, uhlia a CO₂ podľa splatnosti. |
| Historické `day_ahead_curves` | 12 894 935 | Ponukové a dopytové kroky aukcie bez tímov. |
| Live `briefs.parquet` | 68 | Pôvodný brief s výhľadom, hranicami produktov, časom uzávierky a limitmi príkazov. |
| Live `releases.parquet` | 270 | Verzie odpovedí s poľami `outlook`, `market`, `realised_fundamentals` a `own_results`. |
| Live `hourly.parquet` | 6 456 | Normalizovaná aukčná cena a objem, zúčtovacia cena a spread s príznakom zverejnenia. |

Live indexer archivuje briefy a hodinové `/data`. Detailné revízie predpovedí a odstávok, komoditné
kotácie a živé aukčné krivky sú samostatné dostupné feedy hry. Replay z indexu má k dispozícii hodinový
výhľad, skutočnosti a čistú pozíciu tímu. Na reprodukciu pôvodného rozhodnutia bota by potreboval aj
jeho predikciu a odoslanú knihu príkazov. [Referenčný popis dát](../kit/05_data-reference.md) · [VM indexer](../bot/index_market.py)

## Dostupnosť vstupov pri uzávierke

Uzávierka pre deň dodávky D je **D−1 o 12:00 UTC**. `first_seen_utc` vyjadruje reálny čas záznamu
watchera. Na replay konkrétnej verzie podľa času pozorovania použite `seen_by` vo wall-clock UTC.

| Polia | Použitie pri rozhodovaní pre deň D |
| --- | --- |
| `delivery_utc`, `delivery_day`, `gate_utc`, `day`, hranice produktu, limity príkazov | Známe pre deň D. Limity berte z briefu toho istého kola a revízie. |
| `solar_forecaster_1..4`, `wind_forecaster_1..4`, `load_forecaster_1..4`, `solar_installed_mw`, `wind_installed_mw`, `thermal_announced_mw` | Výhľad pri uzávierke pre D. Použiteľný aj výhľad z `/data`, keď chýba zachytený brief. |
| `forecasts`: technológia, provider, čas vydania, čas dodávky, MW | Vydania s `create_date_utc ≤ gate_utc`. V archíve sú vydania 17, 9 a 1 hodinu pred uzávierkou. |
| `thermal_notices`: udalosť, jednotka, revízia, publikácia, interval, nedostupné MW | Najprv filtrujte `published_utc ≤ gate_utc`, potom vyberte poslednú verziu udalosti a až následne aplikujte jej interval. |
| `commodity_quotes`: komodita, čas kotácie, splatnosť, cena | Posledná oprávnená kotácia podľa komodity a splatnosti s `trade_date ≤ gate_utc`. |
| `day_ahead_price_eur_mwh`, `day_ahead_volume_mw` | Po zverejnení aukcie. Pre predikciu aktuálneho D používajte odhad ceny alebo zverejnené staršie aukcie. |
| `day_ahead_curves`: cena, kumulatívna ponuka a dopyt | Live krivky po zúčtovaní kola. Pri replayi overte dostupnosť konkrétneho dátumu. |
| `realised_price_eur_mwh`, `settlement_price_eur_mwh`, `spread_eur_mwh`, `solar_mw`, `wind_mw`, `demand_mw`, `thermal_available_mw` | Po zúčtovaní hodiny. Z D−1 iba zverejnené dopoludňajšie hodiny. Pre celodenný lag použite D−2. |
| `net_energy_mwh`, `pnl_eur` | Po zverejnení výsledku tímu. `pnl_available` rozlišuje vydanú hodnotu od čakajúcej. |
| `data_version`, `history_revision`, `source_round_id`, `available`, `complete`, `voided_by`, `first_seen_utc` | Metadáta o vydaní a stave pre deduplikáciu a replay. Pri prepisovaní výsledkov sa riadime aktuálnou revíziou. |

Pre aktuálny pohľad berieme najnovšiu verziu dňa v aktuálnej revízii hry. Dni zrušené cez `voided_by`
vynechávame. Hraničný deň s `source_round_id = null` je most do archívu. Jeho výsledky spájame podľa
`delivery_utc`, aby sa rovnaká hodina nezapočítala dvakrát. Všetky dni používajú UTC, takže zmena
letného času nemení počet hodinových produktov. [Rozhodnutia o časovaní](../SETUP_DECISIONS.md#d3-as-of-feature_cols-known-one-period-ahead-everything-else-only-up-to-the-current-period)

## Čo ukazuje denná diagnostika

V Strategy Lab otvorte **Analýza dne**. Predvolený deň má najnovšie zverejnené zúčtovanie. Po výbere
hodiny vidno cenu aukcie, zúčtovaciu cenu, čistú pozíciu a zverejnené PnL. Fundamentálny rozklad
prisudzuje modelové príspevky vetru, soláru, spotrebe a termike podľa rozdielu skutočnosti od
otváracieho výhľadu. Každý príspevok krát skutočná čistá pozícia ukazuje jeho smer a veľkosť
v danej hodine. Nevysvetlená časť zahŕňa všetko mimo modelu. Z nej samotnej sa nedá určiť, aký bol
vplyv tímov alebo konkrétneho príkazu. Identita verzie bota je uvedená pri známych ID nasadených kôl.
[Historický odhad vzťahu medzi cenou a fundamentmi](discovery.md#2-generátor-realised-ceny) · [Funkcia rozkladu](../sf_harness/oracle_core.py)

## Live hypotézy z dostupných dát

1. **Nedávne chyby forecastov podľa režimu.** Použiť zúčtované odchýlky providerov po D−2 a
   korigovať veterný či solárny blend oddelene pre slabú a silnú výrobu.
2. **Nezhoda providerov a rampy.** Kalibrovať objem podľa rozptylu hodinových odhadov a zmeny
   reziduálneho dopytu medzi susednými hodinami. Najprv overiť hodiny s vysokou nezhodou.
3. **Pretrvávanie nevysvetleného spreadu v live.** Pridať lagovanú nevysvetlenú časť z už zverejnených
   hodín ako kandidáta na korekciu. Vyhodnotiť oddelene nákup a predaj a zlomy po zmene limitov.

Sú to hypotézy na testovanie. `sf-harness discover` má v registri ukážkové `auction_sim`.
Profil pokrytia vyššie pochádza z manifestov a live snapshotu. Výkonnosť stratégií patrí
do hodnotenia cez príslušný adaptér a gate. [Register problémov](../sf_harness/problems/__init__.py)

## Ako pracovať s exportom

Snapshot je v `data/market_index/snapshots/57f09524a8884085a2d9e013f234393e/` na VM aj v lokálnom
checkoute, ktorý ho vytvoril. `manifest.json` pripína kontrolný súčet historického archívu. Postup na
stiahnutie najnovšieho snapshotu a ukážka čítania sú v [runbooku](../docs/INFRASTRUCTURE.md#work-with-a-pinned-snapshot)
a [README](../README.md#live-market-index).
