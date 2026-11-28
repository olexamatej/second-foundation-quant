# 1a: Dekódování orderů ostatních týmů ze živých DA křivek

Stav: 29. 11. 2026, ~00:30 CET. Data: herní dny 2025-07-15 až 09-03, z toho 16 dnů při 20 MW a 35 dnů při 60 MW. Všechno bylo jen čtení: GET a ssh read-only. Nic jsem nenasadil.

## Nástroj

```
uv run python -I research/orders_decode/fetch.py --from 2025-08-25   # GET: křivky a /api/teams/day -> data/orders_decode/
scp/ssh sf-vm cat .../runs/live/pnl.jsonl > data/orders_decode/pnl.jsonl   # náš log (jen čtení)
uv run python -I research/orders_decode/decode.py --day D [--csv DIR]  # tým × hodina × strana × MW × limit × fill + tok ostatních
uv run python -I research/orders_decode/decode.py --self-check [--days 44]   # PASS/FAIL proti pravdě, ~3 min
uv run python -I research/orders_decode/batch.py --from D --jobs 6     # atribuce všech dnů -> data/orders_decode/batch.json
```

Jak nástroj postupuje:
1. Clearing se z křivky reprodukuje přesně.
2. Fundamentální „pozadí“ má pevné cenové mřížky: 552 cen poptávky, 30 cen OZE a off-grid termiku, která se opakuje přes hodiny. Ty jsem změřil na všech 17 544 h historie bez týmů (`market_sets.json`).
3. Co do mřížek nepatří, je order týmu: limit, market sell za −500, nebo buy na ceně z mřížky se skokem >15 MW (`merged`).
4. Atribuce: denní PnL týmu je přesně Σ q_h·spread_h. Meet-in-the-middle hledá q_h ∈ {0, ±cap}, pak {0, ±20} a nakonec přesné filly z křivky, s tolerancí 5e-11 €. Úroveň `~weak` znamená, že očekávaný počet náhodných shod je ≥ 0,02.

## Ověřeno (self-check, 44 dnů 07-21..09-03, 20 i 60 MW) → **SELF-CHECK PASS**

| test | výsledek |
|---|---|
| clearing vs publikované DA | 1 056 h, max chyba 5,0e-5 (zaokrouhlení cen) |
| recall našich orderů (VM log) | 8 480/8 546 = 99,2 %. Všech 66 chybějících leží na ceně z mřížky poptávky/OZE, kde jsou z křivky principiálně nerozlišitelné; nevysvětlených 0 |
| fill našich orderů | 8 479/8 479 přesně (<1e-4 MW, u marginálního schodu <1e-3 = zaokrouhlení křivky) |
| atribuce vlastního týmu (dny s 0/±cap) | 11/11 unikátně správně |
| falešná vlastní atribuce na žebříkových dnech | 0 z 33 |
| týmy s plnou stranou (PnL = ±cap·Σspread) | 88/88 |
| null test (falešný cíl PnL + 0,12 €) | 0 přijatých shod |
| falešné limity na historii bez týmů | 20+60 MW: 14 schodů v 7 296 h, vyplněno 0 MW; s 180 MW celkem 89 v 10 944 h, vyplněno 1 973 MW (~0,5 MW/h při 180, protože termika ≤2·cap se plete s limity) |

Slepá místa (ověřená):
- Order na ceně z mřížky (~0,8 % našich orderů).
- Buy za 1200 je v křivce nerozlišitelný od neelastické zátěže, odhalí ho jen atribuce.
- Při 60 MW roste `ambig`, tj. off-grid sell opakovaný přes víc než 4 h se schodem ≤ cap: 118 MW/h proti baseline termiky 84 MW/h na historii. ≈ 34 MW/h prodejů týmů tedy zůstává nezařazeno.
- Identita limitu mezi týmy se stejným fillem je z PnL neidentifikovatelná (symetrie).

## Přesnost atribuce (unikátní řešení, team-dny)

- **20 MW**: 250/336 unikátně na úrovni cap a 5 exact. Weak 19, none 13, too_big 48. Unikátně ≈ 76 % (255/336), jistě správně u týmů s plnou stranou.
- **60 MW**: 232 + 21 (s20) z 735 = 34 %. U ostatních je too_big: tým nemá 0/±60/±20 v každé hodině, protože má žebřík nebo částečné filly.

## Co z toho plyne

**Škálování 20 → 60 MW.** Měřítko je poměr |PnL|/Σ|spread| při 60 MW ku 20 MW. Plné škálování dá ≈ 3. Jde o odhad, poměr ovlivňuje i hit-rate.
- ≈ 3× (plně škálovali): Margin Call Me 3,4, Pastikari 3,2, Gaians 3,2, gex 3,2, my 3,1, Watt Street 2,9, Bazar 2,9, fritezovane 2,8, **Els 2,7**, aLLMonds 2,7.
- Neškálovali nebo jen částečně: Optimize to Monetize 0,96, U235 1,3, qs595 1,4, 2Good2BeTrue 1,5, **Mixstars 1,5**, Lož 1,6.
- **Ověřeno přes PnL** (přesná shoda): qs595 drží při 60 MW **20 MW** (s20 ≈ 18 h/den). Optimize to Monetize je smíšený 20/60.
- Ze všech dnů na úrovni cap, tedy all-or-nothing 60 MW: Bazar a Watt Street 100 % dní, gex 83 %, nahé op(i)ce 83 %, aLLMonds 60 %, Gaians 40 %. Mixstars, Els, 2Good2BeTrue, Lož a Pastikari mají 0–3 %, takže mají žebříky nebo částečné velikosti.

**Market vs limit** (agregát z křivek, ověřeno):

| MW/h (průměr dní) | 20 MW | 60 MW |
|---|---|---|
| market sell (−500) | 78 ± 46 | 113 ± 87 (jen 1,4×) |
| limit buy | 85 ± 52 | 317 ± 137 (3,7×) |
| limit sell | 121 ± 50 | 218 ± 133 |
| čistý tok ostatních (bez nás, bez ambig) | **−111 ± 134** | **−27 ± 313** |

Při 60 MW se prodejní sklon davu v průměru téměř ztratil a market sell neškáloval: týmy přešly na limity a nákupy.
- Market buy za 1200 (jisté přiřazení): Bazar, Gaians, Watt Street, aLLMonds, při 60 MW i Margin Call Me.
- Jisté limity mají:
  - Optimize to Monetize: sell ~3 €, tj. DA −72;
  - qs595: buy DA +14 [IQR 8, 36] a sell DA −19 [−34, −10], tj. symetrický limit kolem DA ±15–20;
  - nahé op(i)ce: sell DA −12 [−29, −8];
  - gex: sell DA −6;
  - aLLMonds: sell DA −8 [−15, −6];
  - Lambda Mačka: sell DA −15.

**Mixstars a Els (odhad):** ani v jednom team-dni neexistuje jisté přiřazení limitu, takže jejich limitní ceny ani Ŝ/D̂ z křivek **nejdou identifikovat**. Plně vyplněné schody jsou mezi týmy se stejnou pozicí zaměnitelné.
- Ověřeno: při 20 MW mají Els 24/24 h plnou velikost, převážně sell. Mixstars má 19/24 h plné, zbytek flat.
- Podíl přípustných vektorů druhu orderu, kde je tým market sell: Mixstars 0,79 a Els 0,26. Mixstars tedy spíš posílá market, Els spíš limity, ale jde jen o náznak.
- Při 60 MW mají oba částečné velikosti: Els škáloval ~2,7×, Mixstars ~1,5×.

## Verdikt pro 180 MW

- **Nástroj (monitor): SHIP**, ale jen read-only.
- **Jakákoli úprava strategie podle dekódovaných orderů: KILL** (souhlasí s 1b a crowd_sim).
  - Čistý tok ostatních při 60 MW je −27 ± 313 MW/h, takže znaménko není stabilní.
  - Korelace hodinového toku se spreadem je 0,0 ± 0,4.
  - Velké týmy (Mixstars, Els) nejdou z křivek identifikovat.

Konkrétní kritérium pro znovuotevření: na prvních ≥ 10 dnech 180 MW musí platit současně
1. `--self-check` = PASS, a to i pro FP test na 180;
2. |průměr others_net| > 2·SE a znaménko stejné jako při 20 MW (prodej);
3. corr(others_net, spread) přes dny < −0,2.

Teprve pak má smysl znovu pustit crowd korekci v backtestu. Jinak držet v2rs.
