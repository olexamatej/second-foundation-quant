# 2b — Jak simulátor staví zero-team DA křivky (sim_curves)

**Verdikt 180 MW: KILL** (D̂ z modelu křivek ani velikost podle dopadu nenasazovat).
Kritérium pro SHIP bylo: Δ/den > 0 s t ≥ 2 v historii (550 dní) a zároveň Δ > 0 v hold-outu i v live replay.
Splněno nebylo: v historii vyšlo −1 761 €/den, t = −2,35.

Nástroj: `uv run python -I research/sim_curves/cli.py --self-check` (6× PASS/FAIL proti historické pravdě, exit 1 při FAIL).
`--day YYYY-MM-DD` vypíše hodinové D̂ a dopad 180 MW.

## 1. Struktura křivky (2023–24, 17 544 h, rekonstrukce clearingu přesně 0 €)
- **OZE:** kroky na mřížce 0,1 € v intervalu [−18,8; −0,4] €.
  - MW jsou přesný blend předpovědí: solar 0,366/0,069/0,377/0,188, vítr 0,664/0,212/0,054/0,070.
  - Reziduum sd 12,6 MW, R² 0,99999. Skutečná výroba vysvětlí jen R² 0,77.
- **Termál:** bloky mimo mřížku, jejich součet MW = `thermal_announced_mw` přesně.
  - Asi 160 bloků (2 na jednotku), cena konstantní v rámci dne.
  - Jádro: asi 15 bloků za 8,5–9,3 €.
  - CCGT se indexují na `gas/0,55 + 0,37·co2` (poměr den/den 0,9646 vs nákladový 0,9646).
  - Uhlí (vršek stacku) se indexuje na `coal/0,40 + 0,85·co2` (0,9907 vs 0,9905).
  - Ostatní bloky driftují o 1–5 %.
- **Poptávka:**
  - Bid na 1200 € = průměr 4 load předpovědí (sd 51 MW). To je přesně ten LOAD_BIAS v teams.py.
  - Elastické kroky: asi 3,9 GW s hodinovým profilem (3,55 GW ve 03 h, 4,36 GW v 19 h), vážená cena ~200 €. Na load závisí slabě (R² 0,36).
- **Model** (`curves.predict_day`): vezme stejnou hodinu dne D−2 (poslední zveřejněný zero-team den) a upraví ji:
  - OZE škáluje na blend předpovědí;
  - termál přecení podle třídy paliva a poměru gate-legal kotací;
  - ostatní termál škáluje na announced MW (jádro nechá);
  - bid na 1200 nastaví na průměr load předpovědí.

## 2. Přesnost D̂ a odkud pochází bias živého D̂
| | bias | MAE | RMSE |
|---|---|---|---|
| šablona D−2 bez úprav | – | 29,8 | 41,6 |
| **model křivek (hist, 17 472 h)** | 0,01 | **5,09** | 10,48 |
| walk-forward ridge D̂ (v2) | −6,15 | 21,9 | 27,9 |
| walk-forward fuel-ridge | −15,9 | 21,5 | 28,0 |
| **model křivek live (5 136 h, 1–8/2025)** | 0,29 | 6,23 | 11,7 |
| živý bot D̂ (n = 3 665) | **+6,42** | 18,4 | – |

- Zbytková chyba modelu pochází hlavně z cen a výpadků termálu (s pravým termálem MAE 2,4) a z elastické poptávky (MAE 4,1).
- **Bias živého D̂ +6,4 € se rozkládá takto: +5,6 je chyba modelu, +0,8 jsou týmové příkazy.**
  - Týmy dnes v průměru přidávají 52 MW cap-buy, 155 MW limit-buy a 277 MW sell. Dopad na DA: průměr 0,5 €, medián 0, sd 3,5.
  - Chyba modelu je sezónní drift ridge: leden +24,7, březen +13,3, červen +1,8, červenec −13,0, srpen −25,7.
  - Model křivek má měsíční MAE 3,9–8,1, bot 16,7–27,2.
- Dopad 180 MW z predikované křivky: průměr 1,51 vs pravda 1,56 €/MWh, Spearman 0,28 (live 0,27–0,30).
  - Dřívější proxy z D−1 měla korelaci 0,01. Hodinové rozlišení dopadu je tedy reálné, ale slabé.

## 3. Proč přesnější D̂ neprodělává jen náhodou
Chyba D̂ funguje jako **filtr plnění**:
- corr(DA − D̂, spread): ridge −0,153, model křivek −0,067.
- Base D̂, když DA padne na příznivou stranu (příkaz se plní): směrový spread 16,9 €. Když nepadne: 5,0 €.
- Model křivek: 11,3 vs 11,6 €. Filtr zmizí.

I orákulum (pravé zero-team DA jako D̂) proto ztrácí: −2 252 €/den, t = −2,88.
**Lepší D̂ není páka.** Překvapení v DA nese informaci o spreadu, kterou dnešní D̂ nevědomky využívá.

## 4. Backtest (`backtest.py`; engine levers.py; Δ = varianta − base v2rs, €/den, 95% CI)
| varianta | hist 180 MW (550 d) | hold-out 30 % | live replay 180 MW (137 d) |
|---|---|---|---|
| curve (D̂ := model) | −1 761 [−3 230; −292], t −2,35 | −1 910, t −1,1 | −1 130 [−11 819; 9 560], t −0,21 |
| curve_plain (bez +20) | −1 525, t −1,82 | −2 775 | −1 249, t −0,25 |
| curve_imp (+ q ≤ \|Ŝ\|/2(K+k_h)) | −1 864, t −2,45 | −2 382 | −1 133, t −0,22 |
| base_imp (base D̂ + strop podle dopadu) | −430 [−1 010; 150], t −1,45 | −1 010, t −2,2 | −63, t −0,07 |
| oracle_d (diagnostika) | −2 252, t −2,88 | −1 118 | −2 294, t −0,38 |

Při 60 MW jsou všechny varianty v historii také ≤ 0. Live při 60 MW se pohybuje mezi +92 a +744, vše s t < 1.
Live replay používá fuel ratio 1 (živé kotace nejsou v cache) a lineární model KDA/KREAL.

## Soubory
`curves.py` (čisté funkce + I/O), `extract.py`, `budget.py`, `compare_dhat.py`, `fetch_live.py` (GET dashboard), `live.py`, `backtest.py`, `cli.py`, `summary.csv`.
Data v `out/` se necommitují.
Kandidátní strategie se nevytváří, protože verdikt je KILL. Co z práce zůstává použitelné: model křivek jako nástroj pro dopad a pro analýzu týmů.
