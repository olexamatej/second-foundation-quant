# Live: my vs top 5 — co děláme, co ne, co využít (read-only, ~23:00 CET 28. 11.)

Data: Strategy Lab API (GET-only, `fetch.sh`), denní publikované PnL všech 21 týmů 2025-01-01..05-17 (137 vypořádaných dní; 05-18 je neúplný a je vyřazený), hodinové live spready a naše fills. Skripty `an.py` (týmy proti benchmarkům), `an2.py` (shluky „plný prodej/nákup“, drift), `an3.py` (naivní momentum baseline). Všechny benchmarky jsou při 20 MW bez frikce. Shluk 10 týmů s plným prodejem měl 05-17 přesně frikční nulu, takže při 20 MW to sedí. Při 60/180 MW to neplatí.

## 1. Pořadí (as of 05-17)
| # | tým | PnL k | PnL/den na prodejních dnech | PnL/den na nákupních dnech | dní plný prodej / plný nákup | corr s hodinovým biasem |
|---|---|---|---|---|---|---|
| 1 | Mixstars | 659 | **8,1k** | 0,9k | 24 / 3 | 0,30 |
| 2 | **my** | 641 | 4,2k | **5,3k** | 5 / 4 | 0,06 |
| 3 | Els Quantre Fantàstics | 636 | **9,1k** | −0,6k | 52 / 8 | 0,45 |
| 4 | Pastikari | 566 | 5,5k | 2,5k | 7 / 4 | 0,24 |
| 5 | aLLMighty aLLMonds | 561 | 5,4k | 2,5k | 52 / 26 | 0,08 |
| 6 | gex | 534 | 4,5k | 3,2k | 23 / 6 | 0,17 |

Denní směr dne určuje znaménko součtu spreadu: 74 prodejních a 63 nákupních dní. Hit (podíl kladných dní) máme nejlepší z top 6, 0,68. Sharpe je skoro stejný jako u Mixstars (0,39 vs 0,38 za den).

## 2. Co dělají oni (a my ne)
1. **Prodejní sklon.** Mixstars − my = **+294k na prodejních dnech, −276k na nákupních**. U Els je to +364k / −369k. Celý jejich náskok je jedna sázka na prodej. Trh je od března krátký: průměrný spread v březnu −14,2, v dubnu −11,8 a v květnu −9,6 EUR/MWh, 59–62 % hodin je záporných. Na prodejních dnech bereme polovinu toho, co oni. Na nákupních jsme nejlepší z pole.
2. **Plná denní pozice podle lag-1.** Když jdou na plnou stranu (všech 24 h na max), shoduje se to se znaménkem včerejšího dne v 0,83 (Els), 0,85 (Mixstars) a 0,93 (gex) případů. My jsme na plné straně jen 9 dní ze 137.
3. **Dav se slévá do „plného prodeje“.** Týdenní průměr týmů na plném prodeji v lednu ≈ 0, začátek dubna **7**, poslední týden **5,5**. 05-16 a 05-17 mělo **10 týmů bitově stejné PnL** (plný prodej 20 MW): Mixstars, Els, aLLMonds, gex, nahé op(i)ce, 2Good2BeTrue, Watt Street, Meow, Margin Call Me, Lambda Mačka.
4. **Hodinový profil.** Jejich PnL koreluje s pevným hodinovým biasem 0,24–0,45, naše jen 0,06. Za posledních 40 dní je spread 08–15 UTC −10 až −18, v 17–18 UTC je +7,5. My máme v hodinách 08 a 13 nulu a v 17 UTC −4,2k.

## 3. Co děláme
v2rs: Ŝ z fundamentů (nerovnováha forecast blend vs DA, R² 0,91), lag-1 overlay, korekce limitu D̂, geometrický solar (od c4962e2), na 60/180 MW ½ knihy +20 (žebřík). Nejsme jednosměrní, a proto vyhráváme nákupní dny a máme nejvyšší hit. Nejsme ani o krok za režimem, protože lag-1 už máme. Měsíčně: leden 207k, únor 129k, březen 77k, duben 197k, květen 31k.

## 4. Co neděláme a stojí za test (podle velikosti)
1. **Tok davu při 180 MW (největší riziko a příležitost).** 10 týmů × 180 MW plného prodeje znamená ~1 800 MW prodejů v DA na dnech po prodejním dni. Odhad sklonu z `live_progress` (−0,0195 EUR/MWh na MW toku) dává posun spreadu o **~+35 EUR/MWh**. To by smazalo prodejní edge celého shluku a nákup by byl výhodný. Je to extrapolace z 20 MW a odhad je nejistý.
   - Test v 60MW kole (00:00–04:00): po `live_impact/fetch.py` porovnat realised spread s naším Ŝ na dnech, kdy je včerejšek prodejní (shluk prodává), a na ostatních dnech. Posun reziduum ≥ +5 EUR/MWh při 3× toku by škálování potvrdil.
   - Pokud se potvrdí, na 180 MW dávat Ŝ_adj = Ŝ − sklon·F̂_crowd, kde F̂ = N_shluk·MW·sign(lag1 dne). Nekopírovat jejich prodejní sklon.
2. **Sezónní prior, nenasazený.** Historie dává stejný roční tvar jako live 2025: leden +10,9/+7,0 (2023/2024), březen −13,5/−9,1, duben −17,3/−8,5. Následuje květen −1,5/−29,8, červen −5,8/+7,7, srpen +4,4/−12,4, říjen −7,8/+16,1, listopad +6,8/+21,1. Do konce zbývá ~73 kol při 20 MW, 480 při 60 MW a **720 při 180 MW, tedy ~2 roky simulace**, takže sezóna se ještě dvakrát otočí. `sf-seasonal-summer` naměřil load bias cyklus r = 0,974. sin/cos(doy) v `load_imb` dal 2024 OOS +3,3k/den @180 (aproximace, bez plného gate). Na live cestě není: `grep season bot/` je prázdný. **Doporučení: pustit plný DA-curve gate (`research/lag1/bt_v2rd.py`) s harmonikou v load_imb.** Kandidát na nejlevnější reálný edge pro 180 MW, hlavně na přechodu květen → červen.
3. **Capture na prodejních dnech.** 4,2k proti jejich 8–9k na den. Příčina z dřívějška: selly se nevyplní a Ŝ/D̂ je biasované nahoru (`sf-lag1-gate`, `sf-capture-gap`). Drift shift (`sf-march-flip`), agresivní limity (`sf-aggr-limits`) a hodinové bloky (`sf-hour-block`) už prošly KILL/DON'T SHIP. Zbývá jen sezónní prior z bodu 2, protože ten mění právě úroveň Ŝ.
4. **Hodinový bias (08/13 UTC sell, 17–18 UTC buy).** Rivalové ho mají, my ne. `sf-hour-block` to ale jako overlay testoval a **neprošlo**. Neopakovat bez nové informace.

## 5. Co nevyužít
- **Plný prodej / kopírování shluku.** Při 20 MW to vychází bez frikce, ale při 180 MW se 10 týmů perou o stejnou stranu (bod 4.1). Naše nekorelovanost se shlukem (corr s Mixstars 0,66, s full_buy 0,02) je při 180 MW výhoda.
- **Snižování expozice kvůli varianci.** Mezera 22k je pod 1 sd jednoho dne při 180 MW (~70k, `live_progress`). Rozhodne edge na MW v 720 kolech 180 MW, ne dnešní pořadí.
- **Naivní momentum.** Nejlepší gate-legální varianta (znaménko průměru stejné hodiny za 28 dní, D−2) dává 594k proti našim 641k, corr 0,57. Je to podmnožina toho, co už máme.
