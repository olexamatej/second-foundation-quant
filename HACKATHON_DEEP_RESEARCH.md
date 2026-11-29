# SF Hackathon (The Day-Ahead Game) — Kompletný briefing + Deep Research Prompt

Tento dokument zhŕňa všetko o tom, ako funguje **Second Foundation Quant Hackathon („The Day-Ahead Game")**, čo už vieme z historických dát (zero-team), a obsahuje hotový **Deep Research prompt** zameraný špeciálne na **multi-player trading (keď sú na trhu ostatné tímy)** a na čo si dať najväčší pozor.

---

# ČASŤ 1: Ako tento hackathon funguje (Kompletný technický prehľad)

## 1. Základná mechanika hry
Hráš za obchodníka na **syntetickom trhu s elektrinou** (Day-Ahead vs. Realised / Imbalance settlement).

- **1 kolo = 1 deň dodávky** (24 hodinových produktov, vždy v **UTC**, bez DST).
- **Simulated gate (uzávierka aukcie):** `12:00 UTC` deň pred dodávkou (`D−1`).
- **Aukcia (Day-Ahead / DA):** Uniform-price (jednotná clearingová cena) za každú hodinu. Účastníci trhu (výrobcovia, spotrebitelia **a všetky súťažné tímy**) posielajú limitné príkazy (buy až `X` MW za `≤ p`, sell až `X` MW za `≥ p`).
  - Pravidlo clearingu (overené 100 % na 17 544 historických hodinách): prvý cenový bod `i`, kde `cumulative_supply_mw >= cumulative_demand_mw`; ak `supply[i-1] >= demand[i]` (križovanie na schode kupujúcich), clearingová cena je `price[i-1]` a objem `min(S[i-1], D[i-1])`, inak `price[i]` a `min(S[i], D[i])`.
  - Marginálny príkaz (limit == clearingová cena) sa plní pro-rata na danom schode.
  - **Ceny môžu byť záporné** (OZE biddia okolo 0 alebo v mínuse; v histórii od −89,8 do +1200 EUR/MWh). Každé kolo má `price_floor_eur_mwh` a `price_cap_eur_mwh`.
- **Settlement (Realised price):** Hodinová aukcia, ale fyzická dodávka a zúčtovanie prebieha po **15 minútach**. Realizovaná hodinová cena je priemer štyroch 15-minútových cien.
- **Tvoje pozície NIE SÚ fyzicky dodané (virtual / financial bidding):**
  - Citácia z pravidiel: *"Energy must be physically delivered, and keeping the grid balanced has a cost. Your orders are not physically delivered, so they can affect it. The exact rules are not disclosed; working them out is part of the challenge."*
- **PnL vzorec (žiadne explicitné poplatky):**
  ```
  PnL (EUR) = signed_filled_energy (MWh) × (realised_price - day_ahead_price) (EUR/MWh)
  ```
  - Buy = kladná energia (`+MWh`), zarába ak `realised > DA` (`spread > 0`).
  - Sell = záporná energia (`-MWh`), zarába ak `realised < DA` (`spread < 0`).
- **Skórovanie:** Čisté **kumulatívne PnL v EUR** za celú súťaž (žiadna risk penalizácia, žiadny Sharpe, žiadny drawdown limit). Ku koncu hry sa verejný leaderboard zmrazí (`frozen_at`), vlastné PnL beží ďalej.

## 2. Harmonogram, limity a váha fáz (KRITICKÉ!)
Súťaž beží **12 hodín** (28. 11. 2026 20:00 CET → 29. 11. 2026 08:00 CET), celkom **1 411 kôl** (neprerušovane).

| Fáza (čas od štartu) | CET čas | Dĺžka kola | Počet kôl | Max MW / hod / strana | Max orderov / hod / strana | Max MW-kôl (váha na celkové PnL!) |
|---|---|---:|---:|---:|---:|---:|
| 0:00 – 0:30 | 20:00 – 20:30 | 30 min | 1 | **20 MW** | **1** | 20 (0,01 %) |
| 0:30 – 4:00 | 20:30 – 00:00 | 60 s | 210 | **20 MW** | **1** | 4 200 (2,6 %) |
| 4:00 – 8:00 | 00:00 – 04:00 | 30 s | 480 | **60 MW** | **10** | 28 800 (17,7 %) |
| 8:00 – 12:00 | 04:00 – 08:00 | 20 s | 720 | **180 MW** | **10** | **129 600 (79,7 %)** |

**Kľúčový dôsledok:**
- **~80 % všetkého potenciálneho PnL (a strát!) sa odohrá v posledných 4 hodinách (04:00–08:00 CET)** pri limite 180 MW a 20-sekundových kolách.
- Prvé 4 hodiny (20 MW) tvoria len **2,6 %** celkového objemu — sú de facto **live laboratóriom** na meranie skutočného správania ostatných tímov a verifikáciu settlement/imbalance impactu!
- Od 00:00 CET stúpa počet orderov na stranu na **10** → dá sa stavať **vlastná dopytová/ponuková krivka (limit-order ladder / step function)**!

## 3. Dáta a informačná štruktúra (As-Of / Gate rules)
- **História (`data/history/`):** 2 roky (2023-01-01 až 2024-12-31 UTC, 731 dní, 17 544 hodín, cutoff `2024-12-31T12:00:00Z`). **POZOR: História je ZERO-TEAM baseline** (žiadne tímy v aukcii ani v settlemente).
- **Čo je známe k gate (`12:00 UTC` deň `D−1`) pre deň `D`:**
  1. **Forecasty (`forecasts` + `outlook`):** 3 technológie (`solar`, `wind`, `load` [len inflexibilný]), **4 provideri** (`forecaster_1`..`4`), **3 behy** publikované 17 h, 9 h a 1 h pred gate. `outlook` má posledný beh + `solar_installed_mw`, `wind_installed_mw`, `thermal_announced_mw`.
  2. **Outage notices (`thermal_notices`):** revízie odstávok termálnych jednotiek (`CCG`, `COA`, `LIG`, `NUC`, `OCG`) s `published_utc <= gate_utc` (brať najvyššiu `version` pre `event_id` pred filtrovaním intervalu!).
  3. **Komoditné ceny (`commodity_quotes` / `commodity_curves`):** `gas`, `coal` (EUR/MWh_th), `co2` (EUR/t) s `trade_date <= gate_utc`, až 365 splatností.
  4. **Minulé kolá (LIVE API):**
     - `GET /api/game/data`: uvoľnené hodinové výsledky (`market`: DA + settlement, `realised_fundamentals`, `own_results`: tvoje fillované MWh a PnL). **Kritický detail:** o 12:00 UTC dňa `D−1` je z dňa `D−1` vyrovnaných len 00:00–11:00 UTC; 12:00–23:00 UTC ešte nie je settled (plne settled je až `D−2`), ale DA ceny a krivky dňa `D−1` už môžu byť známe.
     - **`GET /api/game/day-ahead-curves`**: uvoľnené agregované ponukové a dopytové krivky z **LIVE** aukcií (vrátane príkazov **všetkých ostatných tímov**!) po vyrovnaní kola.
- **API limity:** 10 req/s celkom (burst 20), max 4 paralelné, 5 market-data reads/s, 1 write/s (burst 2), max 60 accepted bookov/kolo (300 v prvom kole). **Jeden order writer na tím** (`PUT` nahrádza celý book naraz, chránený cez `expected_revision`).

## 4. Čo už je z histórie (zero-team) na 100 % / štatisticky zistené

### A. Generátor DA ceny (ISTÉ, R² = 1,0000)
DA aukcia v zero-team histórii vzniká z fixného váženého blendu 4 forecast providerov + ohlásenej termiky:
- **Solar v DA:** `0,366·F1 + 0,069·F2 + 0,377·F3 + 0,188·F4`
- **Wind v DA:** **`0,664·F1`** `+ 0,212·F2 + 0,054·F3 + 0,070·F4` (DA extrémne prevažuje F1!)
- **Inflexible Load v DA:** `0,25·F1 + 0,25·F2 + 0,25·F3 + 0,25·F4`
- **Termika v DA:** `thermal_announced_mw = 33 925 − ohlásené výpadky k gate` (nukleár 4,7–9,2 GW za 0–20 EUR/MWh, zvyšok podľa palív; marginálne palivo je primárne plyn: `DA ≈ 63 + 0,009·resid_load − 0,005·thermal_ann + 1,30·gas + 0,15·coal + 0,44·co2`, R² = 0,91).

### B. Generátor Realised ceny a Spreadu (ISTÉ v zero-team, R² = 0,93 hodinovo)
Realised **NIE JE** re-clearing merit-order krivky (to má RMSE 30 EUR/MWh vs. 13 EUR/MWh). Je to **lineárny model systémovej nerovnováhy (imbalance pricing)**:
```
spread = realised − DA ≈ −0,0195·ΔSolar − 0,0191·ΔWind + 0,0211·ΔLoad − 0,0100·ΔThermal − 0,8
```
kde `Δ = skutočnosť − DA_pohľad` (v MW).
- Sklon (~`0,0195 EUR/MWh na 1 MW` čistej nerovnováhy) je konštantný naprieč hodinami, rokmi, znamienkom aj cenovými režimami (lokálne pri |imb| < 200 MW dokonca strmší: `−0,030`).
- Komodity spread nevysvetľujú (R² = 0,004).
- **Čistý dôsledok:** `spread ≈ 0,02 × chyba_DA_pohľadu_v_MW`.

### C. Kde je fundamentálny edge v zero-team histórii (walk-forward 641 dní, 180 MW, bez ostatných tímov)
Chyby jednotlivých providerov korelujú 0,68–0,84 a OOS R² predikcie samotnej chyby je malé (0,006–0,04), ale **systematické biasy + revízie behov** dávajú silný signál (`struct_all`: **35,4k EUR/deň bez nákladov, t = 8,6, 20/21 mesiacov v pluse**):
1. **Wind bias + revízie (+21,6k EUR/deň marginálne):** DA dáva 66,4 % váhu F1, ktorý podstreľuje vietor o +672 MW (DA blend podstreľuje o **+549 MW** → priemerný tlak na spread `−10,5 EUR/MWh`!). Navyše revízia z behu −9h na −1h má momentum (forecasty podreagovávajú).
2. **Neohlásené a predlžované výpadky termiky (+10,7k EUR/deň):** skutočná termika je v priemere o **−727 MW** nižšie než ohlásená; 78 % revízií predlžuje odstávku (+7,5 h). Prediktor `returning_outage_mw` (odstávky, ktoré sa majú vrátiť medzi gate a hodinou dodávky) má koreláciu −0,49 s post-gate výpadkami; nad 2 GW dáva priemerný spread `+15,3 EUR/MWh`.
3. **Load F4 hodinový tvar + revízie (+4,1k EUR/deň):** F4 má systematický denný profil (+993 MW o 07 UTC, −471 MW o 23 UTC), v DA má váhu ¼ → ±5 EUR/MWh hodinový spread.
4. **Solar revízie behov −9h → −1h (+3,4k EUR/deň):** F4 má denný tvar, revízie nesú informáciu.

### D. Dvojitý Price Impact (NAJDÔLEŽITEJŠIA PAŠŤA V HRE!)
V hre existujú **DVA** oddelené náklady / cenové vplyvy, ktoré sa sčítavajú a **oba idú proti tebe aj proti davu**:

1. **DA Auction Curve Impact (ISTÉ, zmerané na krivkách):**
   - Priemerný nepriaznivý posun DA ceny je lineárny: **`k_DA ≈ 0,0086 EUR/MWh na 1 MW`** (8,6 EUR/MWh na 1 GW).
   - Pri 180 MW: priemer 1,56 EUR/MWh (medián 0,58, p95 7,0, p99 19,1 EUR/MWh — náklad nesú skoky cez medzery v merit orderi!).
   - Pri herdingu ostatných tímov (celkový objem `W` na rovnakej strane): 500 MW → +4,3 EUR/MWh, **1 000 MW → +8,7 EUR/MWh**, 2 000 MW → +17,7 EUR/MWh, 3 000 MW → +27,1 EUR/MWh!
   - **Proti DA impactu sa DÁ brániť limitnou cenou** (a 10-úrovňovým rebríkom / vlastnou dopytovou krivkou).

2. **Realised / Settlement Imbalance Impact (HYPOTÉZA podložená pravidlami a regresiou — NUTNÉ OVERIŤ LIVE!):**
   - Pretože virtuálne (tímové) príkazy **nie sú fyzicky dodané**, každý vyplnený 1 MW čistého BUY všetkých tímov vytvorí v reálnom čase +1 MW fyzického prebytku (výroba navyše oproti reálnej spotrebe), čo zrazí realised cenu o **`k_real ≈ −0,0195 EUR/MWh na 1 MW`**. Pri čistom SELL naopak vznikne nedostatok a realised cena stúpne o `+0,0195 EUR/MWh na 1 MW`.
   - **Kľúčové asymetrie:**
     - **Spolu `k_total = k_DA + k_real ≈ 0,0086 + 0,0195 = 0,0281 EUR/MWh na MW`** (~28 EUR/MWh na 1 GW čistého toku všetkých tímov!).
     - **Limitná cena v DA ťa NEOCHRÁNI pred `k_real`!** Ak ostatné tímy natlačia do DA 1 000 MW longov (aj keď sa ty naplníš za „dobrú" DA cenu), ich nedodaný objem zrazí `realised` o ~19,5 EUR/MWh proti všetkým longom!
     - **Herding paradox (crowded trade reversal):** Ak základný zero-team edge je napr. `−10,5 EUR/MWh` (wind bias) a 15 tímov po 180 MW (= 2 700 MW) pôjde SHORT:
       - DA cena spadne o `~23 EUR/MWh` (ak sú price takeri),
       - Realised cena vyletí hore o `~53 EUR/MWh` (kvôli nedodaným shortom),
       - Pôvodný spread `−10,5 EUR/MWh` sa **zmení na `+65 EUR/MWh`** — dav shortov stratí gigantické peniaze a **contrarian / liquidity provider (LONG)** zarobí majetok!

---

# ČASŤ 2: Na čo si dať najväčší pozor pri multi-player tradingu (Zoznam rizík a slepých miest)

1. **Predátorské / Crowded-trade preklopenie znamienka spreadu (Over-correction / Overshooting):**
   - Každý priemerný tím nájde v prvých 2 hodinách zjavné signály: hodinový priemer spreadu, wind bias (F1), prípadne ridge na outlooku.
   - Pri 20 MW (20:30–00:00) je 20 tímov len `≤ 400 MW` → `k_total × 400 MW ≈ 11 EUR/MWh`. Už pri 20 MW môže dav kompletne vymazať slabé signály (3–10 EUR/MWh)!
   - Pri 60 MW (00:00–04:00) je 20 tímov `1 200 MW` → `~34 EUR/MWh` posunu.
   - Pri 180 MW (04:00–08:00) je 20 tímov `3 600 MW` → **`~100 EUR/MWh` posunu** (t.j. 2× smerodajná odchýlka samotného spreadu!).
   - **Záver:** Pri 180 MW (80 % hry!) **NIE JE hlavným faktorom spreadu počasie, ale čistý tok ostatných tímov (`Q_others`)!**

2. **Režimové zlomy o 00:00 CET (3× cap) a 04:00 CET (3× cap, celkom 9×):**
   - Model kalibrovaný na 20 MW fáze sa o 00:00 a 04:00 skokovo rozbije, pretože `Q_others` vyskočí 3× a potom znova 3× v jedinom kole!
   - Kto používa statický lookback (rolling window) na live spreadoch, bude na prechode fáz brutálne oneskorený.

3. **Winner's Curse / Adverse Selection pri limitných príkazoch:**
   - Ak nastavíš limitný príkaz na `DA_hat + okraj`, naplníš sa **prednostne vtedy, keď skutočná DA cena utiekla tvojím smerom**.
   - Prečo mohla DA cena utiecť dole (a vyplniť tvoj BUY limit)? Buď (a) merit-order mal skok/šum, alebo (b) **ostatné tímy masívne SHORTovali** (čo pri `k_real` naopak pomôže tvojmu BUY-u, pretože ich nedodaný short vytlačí realised hore!), alebo (c) nejaký fundamentálny model ostatných tímov vie niečo, čo ty nevieš (informovaný tok — v tejto hre majú všetci **rovnaké verejné dáta**, takže jediná informačná asymetria je kvalita modelu, napr. či používajú revízie behov a outage notices!).
   - Pozor: toto je **zásadný rozdiel oproti akciovému trhu**! Na akciách je tok iných hráčov často toxický (adverse selection). Tu majú všetci rovnaké dáta, a navyše fyzický imbalance impact robí **tok ostatných hráčov na tvojej strane toxickým a tok proti tebe ziskovým (mean-reverting / liquidity provision edge)**!

4. **Nashova rovnováha v multi-agent Cournot / Supply-Function Equilibrium (SFE) hre:**
   - V uniform-price aukcii s `N` strategickými hráčmi, kde spread je `s = s_0 − k_DA · Q_total − k_real · Q_total = s_0 − k · (q_i + Q_{-i})`:
     - Ak by každý hráč optimalizoval naivne proti zero-team (`q_i = s_0 / (2k)`), agregátny objem je `N · s_0 / (2k)` → pre `N ≥ 2` celý trh **prestrelí** (`s_real = s_0 (1 - N/2) ≤ 0`) a pri `N ≥ 3` **všetci prerobia**!
     - Symetrická Cournotova Nashova rovnováha pre `N` hráčov bez limitu je `q_i* = s_0 / ((N + 1) · k)` — s rastúcim `N` musíš objem dramaticky škálovať nadol, inak platíš za prestrelenie davu.
     - **A ešte horšie:** Ostatní hráči NIE SÚ racionálni Cournotovi hráči — mnohí budú posielať **fixné price-taker (cap/floor) príkazy na plný limit (60 / 180 MW)** podľa jednoduchých ML modelov z zero-team histórie! Proti takýmto hráčom je optimálna reakcia (Best Response) často **obchodovať PROTI NIM (fade the herd / market making)**, najmä keď majú zjavný predvídateľný signál a prestreľujú rovnováhu!

5. **Odhad a sledovanie správania ostatných tímov z LIVE dát (Reverse Engineering the Field):**
   - Z `GET /api/game/day-ahead-curves` (po settlemente dňa) dostávame **presné agregované DA krivky vrátane všetkých tímov**.
   - Porovnaním živých DA kriviek proti nášmu modelu zero-team fundamentov vieme **každé kolo merať**:
     - Koľko MW tímov bolo na `price_cap` a `price_floor` (price-taker objem ostatných tímov!).
     - Aká bola čistá pozícia všetkých tímov `Q_teams` (porovnaním: (a) live DA vs. predikovaný zero-team DA, (b) live realised vs. zero-team fundamentálny imbalance model: `(realised - DA_live) - model_fund(ΔS, ΔW, ΔL, ΔT)` priamo odhalí `−k_real · Q_teams`!).
     - Či ostatné tímy používajú limitné príkazy (vidno neobvyklé stupne / zhluky v DA krivke okolo `DA_hat`).
     - Či sa ostatné tímy adaptujú (koľko kôl im trvá zmeniť stratégiu, či sledujú `struct_all` alebo len `hour_mean` / `outlook`).

6. **Štrukturálna chyba v `DA_hat` pri použití limitných príkazov a rebríkov (Supply Function Bidding):**
   - Limitný príkaz `L = DA_hat + ...` zlyháva, ak `DA_hat` má veľkú chybu (RMSE ~10–15 EUR/MWh). Ak máš chybu `DA_hat` väčšiu než očakávaný spread, budeš sa náhodne neplniť v dobrých hodinách a plniť v zlých.
   - **Dôležité:** V 10-orderovom režime môžeš posielať **obe strany naraz (buy aj sell ladder / market-making)** na tom istom produkte! (Overiť z pravidiel: limity sú *per side*, `max_buy_mw_per_product` a `max_sell_mw_per_product` sa sčítavajú oddelene — môžeš teda v jednej hodine zadať 10 BUY limitov pod férovou cenou a 10 SELL limitov nad férovou cenou, t.j. **poskytovať likviditu oboma smermi**, ak dav tlačí DA cenu extrémne ďaleko od `E[realised]`!).
   - POZOR na „two-sided fill" vs. `k_real`: v uniform-price aukcii má každá hodina len JEDNU clearingovú cenu `p*`. Ak dáš BUY limity `≤ p_low` a SELL limity `≥ p_high` s `p_low < p_high`, **nikdy sa nevyplnia obe strany naraz**! Vyplní sa ti len tá strana, kam dav bezhlavo natlačil DA cenu! Toto je obrovská výhoda uniform-price aukcie oproti kontinuálnej knihe.

7. **Riziko pre-adaptácie / Non-stationarity v live dátach:**
   - Ak ostatné tímy vypnú zlé boty (alebo prepnú z v0 na v2 o 02:00 CET), `Q_others` sa náhle zmení.
   - Detekcia zmeny správania poľa v reálnom čase (exponentially weighted moving average / online Kalman filter na `Q_others` a `k_real`, oddelené podľa fázy 20/60/180 MW).

8. **Operatívne a dátové pasce (z `research/pitfalls.md`):**
   - Chybný model `k_real` (napr. ak simulátor predsa len používa iný mechanizmus balancingu než lineárnych `−0,0195·Q`, napr. dual imbalance pricing, asymetrickú penalizáciu, nelineárny / kvadratický sklon pri veľkých objemoch, alebo cap na imbalance cenu).
   - D−1 polovičné dáta k gate (`12:00 UTC`): posledných 12 hodín dňa `D−1` ešte nemá realised výsledky.
   - Časový stres v 20-sekundových kolách (od 04:00 CET): API fetch + výpočet + `PUT` musí stihnúť bezpečne do < 5 sekúnd, s krátkym timeoutom a ochranou proti duplicitnému writeru.
   - Voided rounds / rollbacky (`history_revision`) a chýbajúce forecast behy v live feede.

---

# ČASŤ 3: DEEP RESEARCH PROMPT (Skopíruj do Deep Research / o3 / Gemini Deep Research / Claude Research)

Nižšie je hotový, precízne štruktúrovaný prompt (v angličtine, pretože výskumná literatúra z electricity markets, virtual bidding, supply function equilibrium a multi-agent auctions je takmer výlučne v angličtine — požiadavka na výstup môže byť v slovenčine/angličtine podľa tvojej preferencie; nižšie je nastavený na angličtinu pre maximálnu technickú presnosť, stačí pridať na koniec *"Write the final report in Slovak."* ak to chceš po slovensky).

```markdown
# Deep Research Request: Optimal Multi-Player Bidding, Market Impact, and Game-Theoretic Strategy in a Synthetic Day-Ahead vs. Real-Time Electricity Auction (Virtual Bidding)

## 1. Problem Context & Exact Market Mechanics
We are competing in a live 12-hour quantitative trading hackathon ("The Day-Ahead Game") on a **synthetic European-style power market**. We want a rigorous, mathematically grounded, and practically actionable research report focused specifically on **multi-player interaction (trading when other competing algorithmic teams are simultaneously bidding in the same auction)** — what traps kill naive ML strategies, how equilibria behave, and how to design a winning strategy.

### Exact Game Rules
- **One round = one delivery day** (24 independent hourly products, UTC). There is **no intraday market** and **no explicit trading fee**.
- **Auction (Day-Ahead, DA):** Single-shot **uniform-price double auction** per hour. Market participants (renewable generators bidding `<= 0`, nuclear `0–20`, thermal plants by fuel/CO2 marginal cost, inflexible load at price cap, flexible load below cap) **plus all competing hackathon teams** submit limit orders (`buy up to X MW at <= p`, or `sell up to X MW at >= p`).
  - Clearing rule: uniform price `p_DA` where aggregate `supply >= demand` (buyer-step tie-break); marginal orders at `p_DA` fill pro-rata. Negative prices are allowed within `[price_floor, price_cap]`.
- **Settlement (Realised / Balancing):** Settlement is 15-minute; the hourly realised price `p_RT` is the average of its four 15-minute prices.
- **Payoff (Virtual / Financial Bidding):**
  `PnL = signed_filled_MWh × (p_RT - p_DA)`
  Total competition score = **pure cumulative EUR PnL** across 1,411 sequential rounds (no risk/Sharpe penalty, no drawdown cap).
- **Information structure:** All teams receive the **exact same public briefing** at simulated gate (`12:00 UTC` on `D-1`): 4 imperfect forecast providers (3 runs each: -17h, -9h, -1h) for solar, wind, and inflexible load; thermal outage notice revisions; gas/coal/CO2 forward curves; and past released hourly prices, realised fundamentals, and **past live aggregate DA supply & demand curves (which include all teams' orders)**.
- **Two-year historical archive** (`2023–2024`, 17,544 hours) is strictly a **ZERO-TEAM baseline** (no competing teams in DA or settlement).

### Schedule & Escalating Position Limits (Critical Structural Feature)
| Elapsed time | Round duration | Rounds | Max MW / hour / side | Max orders / hour / side | Share of total MW-rounds |
|---|---:|---:|---:|---:|---:|
| 0:00–0:30 | 30 min | 1 | 20 MW | 1 | 0.01% |
| 0:30–4:00 | 60 s | 210 | 20 MW | 1 | 2.6% |
| 4:00–8:00 | 30 s | 480 | 60 MW | 10 | 17.7% |
| 8:00–12:00 | 20 s | 720 | 180 MW | 10 | **79.7%** |

Note: Buy and sell caps are enforced **separately per side**. In phases 3 and 4, a team can submit up to **10 buy limit orders AND 10 sell limit orders** on the same hourly product (up to 180 MW each side), effectively submitting a piecewise-constant **custom demand/supply curve (supply function)** in a uniform-price auction!

### Empirical Findings from the Zero-Team Historical Data
1. **DA price formation (exact, R² = 1.0000):** Zero-team renewable/load bids in the DA auction use fixed weights over the 4 providers (notably Wind = `0.664*F1 + 0.212*F2 + 0.054*F3 + 0.070*F4`, Load = equal weights) and `thermal_announced = 33,925 - announced_outages`.
2. **Realised price formation (R² = 0.93 hourly):** Realised price is NOT a merit-order re-clearing; it is a **linear imbalance pricing rule**:
   `spread = p_RT - p_DA ≈ -0.0195·ΔSolar - 0.0191·ΔWind + 0.0211·ΔLoad - 0.0100·ΔThermal - 0.8`
   where `Δ = actual - DA_view` (MW). Slope is stable across hours, years, and sign (~`0.0195 EUR/MWh per MW` of net system imbalance; steeper `~0.030` locally within `|imb| < 200 MW`).
3. **Predictable fundamental zero-team spread (`s_0`):** Because F1 systematically under-forecasts wind by `+672 MW` (causing a `-10.5 EUR/MWh` average spread), thermal availability averages `-727 MW` below announced (predictable via `returning_outage_mw`), F4 load has a `±1 GW` diurnal bias, and forecast revisions under-react, a structural model predicts `s_0` with OOS correlation `~0.20` (typical `|s_0|` around `5–25 EUR/MWh`; unconditional spread SD is `50.6 EUR/MWh`).
4. **Dual Price Impact (CRITICAL):**
   - **DA Auction Impact (`k_DA`):** Measured directly on the 17,544 historical curves. Mean adverse shift is linear at **`k_DA ≈ 0.0086 EUR/MWh per MW`** (`8.6 EUR/MWh per GW`), though the median is 0 up to 60 MW and the mean is driven by rare merit-order step jumps (p99 at 180 MW = 19.1 EUR/MWh; highest in low residual load renewable/conventional transition and fuel-switching zones).
   - **Settlement / Imbalance Impact (`k_RT`):** The rules explicitly state: *"Energy must be physically delivered, and keeping the grid balanced has a cost. Your orders are not physically delivered, so they can affect it."* Because virtual team positions are not physically delivered, a net aggregate team BUY of `Q` MW creates `+Q` MW of real-time surplus, pushing `p_RT` down by `~k_RT · Q` where `k_RT ≈ 0.0195 EUR/MWh per MW` (same sign as physical surplus; exact rule undisclosed and must be verified live).
   - **Combined Impact:** If both act linearly, `k_total = k_DA + k_RT ≈ 0.0281 EUR/MWh per MW` (**~28 EUR/MWh per GW**). With 15–30 competing teams trading up to 180 MW each (potentially 1,500–5,000 MW of aggregate virtual flow), team flow can move the spread by **40–140 EUR/MWh** — completely dominating the `5–25 EUR/MWh` fundamental signal!

---

## 2. Core Research Questions (Focus on Multi-Player Dynamics)

Please conduct deep research across **power market microstructure (virtual bidding / convergence bidding in CAISO, PJM, ERCOT, NYISO, Nord Pool, EPEX)**, **auction theory (uniform-price multi-unit auctions, Supply Function Equilibrium / Klemperer-Meyer, Kyle/Vayanos/Rostek-Weretka strategic trading with price impact)**, **multi-agent online learning / crowding & herding**, and **optimal execution / market making** to answer the following:

### A. Game-Theoretic Equilibria & Crowding Mechanics
1. **Cournot vs. Supply Function Equilibrium (SFE) with Dual Impact (`k_DA` + `k_RT`):**
   - Derive the exact payoff function and Best Response for player `i` when `p_DA = p_DA0 + k_DA(q_i + Q_{-i})` and `p_RT = p_RT0 - k_RT(q_i + Q_{-i})`.
   - How does the equilibrium change when we have **10 limit orders per side (a full demand/supply schedule `q_i(p)`)** instead of just a single quantity?
   - **Crucial insight to analyze:** Because `p_DA` is observable to our limit orders *at execution time* (via conditional limit execution), our limit ladder can condition our filled quantity `q_i` on `p_DA`, which indirectly reveals `Q_{-i}`! However, `p_DA` is affected by `k_DA · Q_{-i} + ε_DA` (merit-order noise + our `DA_hat` estimation error), whereas our PnL is hit by `(k_DA + k_RT) · Q_{-i}`. Derive the **exact optimal supply/demand schedule `q_i*(p)`** under noisy `DA_hat` (`σ_DA ≈ 10–15 EUR/MWh`) and stochastic competitor flow `Q_{-i}`!
   - Under what exact conditions should a team submit **BOTH a buy ladder AND a sell ladder simultaneously** on the same hourly product (two-sided liquidity provision / contrarian straddle around fair value), given that a uniform-price auction can only clear on one side?

2. **Population Heterogeneity: Playing Against Naive ML Bots vs. Strategic Bots:**
   - In a hackathon with ~15–40 teams, the field is typically a mix of: (i) naive zero-team ML/ridge bots trading full cap as price-takers (cap/floor), (ii) damped/proportional bots, (iii) rolling-live-spread adaptive bots, and (iv) sophisticated SFE/contrarian bots.
   - How does **crowding / overshooting** play out when naive bots trade a publicly obvious signal (`s_0`, e.g., wind bias or `hour_mean`)?
   - Derive the threshold of aggregate naive flow `Q_naive` beyond which **fading the fundamental signal (trading the opposite sign of `s_0`)** has higher expected PnL than trading with `s_0`.
   - What happens during **step-changes in position caps** (`20 → 60 → 180 MW` at hours 4 and 8)? How can we model and exploit the transition shock when naive bots suddenly triple their MW overnight?

3. **Adverse Selection vs. Liquidity Provision in Common-Information Auctions:**
   - In classical financial market microstructure (Glosten-Milgrom, Kyle), getting filled on a passive limit order implies adverse selection from privately informed traders.
   - Here, **all teams see the exact same public data**, so informational asymmetry only comes from *better modeling* (e.g., using forecast revisions and thermal outage notices that simpler teams ignore), while *crowding on common signals* causes **reverse adverse selection (favorable selection)** via `k_RT`!
   - How should we decompose our predicted spread `s_0` into:
     - **Crowded / Publicly Obvious component `s_common`** (e.g., hourly mean, simple wind F1 bias, raw outlook ridge — likely heavily traded by the field), vs.
     - **Uncrowded / Alpha component `s_alpha`** (e.g., subtle forecast revisions, `returning_outage_mw`, interactions — likely missed by most teams)?
   - How should our bidding curve treat `s_common` differently from `s_alpha`?

### B. Real-Time Inference & Reverse-Engineering the Field from Live Data
4. **Online Identification of Unknowns During Phase 1–2 (First 4 Hours, 20 MW):**
   - We get live `day_ahead_curves` (with all teams' orders), live `p_DA`, live `p_RT`, and `realised_fundamentals` after each round settles (remembering the D-1 12:00 UTC partial-day lag).
   - Design concrete, statistically robust **online estimators** (robust to heavy tails / 50 EUR/MWh noise, low sample size of 50–200 rounds) for:
     1. **Verifying the exact settlement/imbalance impact function `f_RT(Q_teams)`:** Is it linear (`-0.0195·Q`), nonlinear/convex, asymmetric (dual-price balancing penalty), or capped? How to separate `Q_teams` from zero-team curve shifts using `day_ahead_curves`?
     2. **Extracting `Q_teams` (net volume and order-book shape of competitors) from `day_ahead_curves`:** Notice that price-taker team orders show up directly as extra mass at `price_cap` (demand) and `price_floor` (supply), and team limit orders show up as deviations from the reconstructed zero-team merit-order curve! How to cleanly deconvolve zero-team vs. team orders?
     3. **Estimating the field's reaction function `Q_{-i} = g(features, phase_cap)`:** What regression/Kalman-filter/regularized online model best predicts competitor aggregate flow `Q_{-i}` on day `D` *before* submitting our orders, and adapts cleanly across the `20 → 60 → 180 MW` cap jumps?

### C. Practical Pitfalls, Failure Modes & Stress Scenarios
5. **What Can Go Catastrophically Wrong in Multi-Player Virtual Power Auctions?**
   - Enumerate the top failure modes and edge cases, with quantitative stress-test conditions:
     - **Oscillation / Cobweb instability** if many teams run adaptive models on recent live spreads (e.g., everyone chases yesterday's crowded reversal).
     - **Estimation error in `DA_hat`** when placing tight limit ladders (what happens if `DA_hat` is off by 15–30 EUR/MWh during scarcity or negative-price hours?).
     - **Tail / Merit-order cliff risk:** What happens in low residual-load hours (OZE-to-thermal cliff) or high-price scarcity hours (`DA > 200 EUR/MWh`) where `k_DA` is 3–10× higher than average?
     - **Mis-specifying `k_RT`:** Compare the asymmetric cost of overestimating vs. underestimating `k_RT` (and what if `k_RT = 0` or `k_RT` is quadratic/dual-price?).
     - **Model decay / Concept drift** if competitors upgrade or turn off their bots mid-competition.
     - **Predatory / Spoofing / Bluffing behavior:** Can a single 180 MW player profitably manipulate or trap other teams, or is 180 MW too small relative to the field? Could teams accidentally trigger a self-reinforcing crash?

### D. Concrete Blueprint for an Optimal Multi-Player Strategy
6. **Actionable Mathematical & Algorithmic Specification:**
   - Synthesize everything into a concrete, implementable architecture for:
     - **Feature decomposition** (`s_common` vs `s_alpha` + `DA_hat` + `σ_DA` + local curve slope `k_DA_hat`),
     - **Live competitor-flow predictor** `Q_hat_{-i}` (scaled by current phase cap `C_t ∈ {20, 60, 180}`),
     - **Exact closed-form (or fast convex optimization, `< 50 ms` for 24 hours)** algorithm to generate up to **10 buy orders + 10 sell orders per hour** `(side, price_k, volume_k)` that maximizes `E[PnL]` under `k_DA`, `k_RT`, `Q_{-i}` uncertainty, and `DA_hat` uncertainty.
   - Provide **concrete live diagnostics / kill-switches** to monitor every 20 rounds during the hackathon.

---

## 3. Deliverable Format
Please structure the report clearly with:
1. Executive Summary & Top 10 "Watch Out For" Rules in Multi-Player Virtual Bidding.
2. Exact Mathematical Derivations (Best Response, Cournot/SFE, Optimal Limit Ladder under noisy `DA_hat` and dual impact `k_DA + k_RT`, Two-Sided Liquidity Provision condition).
3. Competitor Identification & Online Learning Playbook (how to extract `Q_teams` and `f_RT` from live `day_ahead_curves` and `prices`).
4. Phase-by-Phase Tactical Playbook (`20 MW` lab phase → `60 MW` transition → `180 MW` endgame).
5. Failure Modes, Edge Cases & Quantitative Stress Tests.
6. Ready-to-Implement Algorithm Pseudocode (for 10-tranche two-sided optimal bidding).
```
