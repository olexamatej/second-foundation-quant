# H1/H2 historie: agresivnější limity na 550denním enginu

Skripty: `run.py` (re-settle nahraných predikcí v2rb `runs/research/sizing/v2rb/rec_*.parquet`, stejné vypořádání jako
`research/sizing/evaluate.settle`: zero-team křivky re-clear, realised − 0.0195·net, 10 orderů/stranu), `summarize.py`.
Data: `out/` (denní PnL po variantách, per-order log báze), `summary.csv`, `selection.csv`.
Parita: no_dhat top0 = 7.68M / 17.86M vs march_flip/hist (a) 7.66M / 17.82M.

Varianty: `topP` = celá kniha o P EUR agresivnější; `aggP_0.5` = polovina knihy o P (agg20_0.5 = v2rs);
`h40_a_b` = celá kniha o 40 jen v UTC hodinách a..b, jinak základní ladder. Báze v2rb (limity z D̂+shift) a no_dhat (z D̂).
MAM = březen–květen 2024. t = párový denní t vs v2rs stejné báze.

## 180 MW (k EUR; vs = rozdíl vs v2rs)

| báze | varianta | total | vs | t | 90d vs | t90 | MAM vs | tMAM | Sharpe | maxDD |
|---|---|---|---|---|---|---|---|---|---|---|
| v2rb | top0 (=v2rb) | 19136 | +292 | 0.88 | −198 | −1.29 | +153 | 1.05 | 7.28 | −593 |
| v2rb | top10 | 18556 | −288 | −1.79 | −120 | −1.47 | −79 | −1.05 | 6.58 | −645 |
| v2rb | top20 | 17984 | −860 | −3.27 | +40 | 0.34 | −204 | −1.70 | 6.14 | −676 |
| v2rb | top40 | 17414 | −1430 | −3.38 | +92 | 0.45 | −279 | −1.58 | 5.82 | −720 |
| v2rb | top60 | 17336 | −1508 | −3.48 | +89 | 0.42 | −278 | −1.57 | 5.79 | −720 |
| v2rb | **v2rs** | 18844 | 0 | – | 0 | – | 0 | – | 6.76 | −632 |
| v2rb | agg40_0.5 | 18693 | −151 | −1.40 | +14 | 0.25 | −15 | −0.44 | 6.67 | −640 |
| v2rb | h40 16–19 | 18900 | +56 | 0.20 | −33 | −0.26 | −73 | −0.61 | 7.04 | −633 |
| v2rb | h40 16–23 | 18936 | +91 | 0.27 | +32 | 0.21 | +16 | 0.11 | 6.88 | −668 |
| no_dhat | top0 | 17855 | −349 | −1.00 | −330 | −2.39 | +257 | 1.85 | 6.63 | −530 |
| no_dhat | top10 | 17831 | −373 | −2.13 | −88 | −1.12 | −113 | −1.54 | 6.29 | −596 |
| no_dhat | top20 | 17729 | −475 | −1.72 | +150 | 1.38 | −333 | −3.10 | 6.10 | −672 |
| no_dhat | top40 | 17486 | −718 | −1.44 | +226 | 0.87 | −413 | −2.49 | 5.89 | −720 |
| no_dhat | top60 | 17335 | −869 | −1.54 | +229 | 0.66 | −430 | −2.56 | 5.80 | −720 |
| no_dhat | **v2rs** | 18204 | 0 | – | 0 | – | 0 | – | 6.52 | −581 |
| no_dhat | agg40_0.5 | 18180 | −24 | −0.17 | +50 | 0.53 | −30 | −0.82 | 6.48 | −601 |
| no_dhat | h40 16–19 | 17701 | −503 | −1.71 | −125 | −0.93 | −9 | −0.09 | 6.48 | −565 |
| no_dhat | h40 16–23 | 17763 | −441 | −1.24 | +61 | 0.30 | −64 | −0.47 | 6.40 | −604 |

60 MW: stejný obraz, jen slabší. v2rb top20/40/60 dávají vs v2rs −144/−293/−321k (t −1.4/−1.9/−2.0), 90 d +58/+69/+69k.
no_dhat top20 +43k (t 0.4), 90 d +89k (t 2.0), MAM −75k (t −2.0). Celé tabulky jsou v `summary.csv`.

## Selekce u nevyplněných orderů (báze top0)

Edge = sgn·(realised − DA) na MW, tj. kolik by MW vydělal, kdyby se vyplnil. Počítá se při DA po našich fillech, takže
dodatečný impact tohoto MW tu chybí.

| set | fill | edge vyplněných | edge nevyplněných | nevyplněné správně / špatně (k) | poměr | sklon edge vs. minutí |
|---|---|---|---|---|---|---|
| no_dhat 180 | 73 % | 12.2 | +3.4 | 10614 / 8783 | 1.21 | −0.08 |
| no_dhat 60 | 74 % | 13.9 | +2.4 | 3764 / 3297 | 1.14 | −0.08 |
| v2rb 180 | 76 % | 12.6 | +0.6 | 8906 / 8617 | 1.03 | −0.13 |
| v2rb 60 | 77 % | 14.3 | −0.4 | 3119 / 3191 | 0.98 | −0.21 |
| live (rodič) | – | – | mírně + | 310 / 252 | 1.23 | ≈0 |

Pro no_dhat engine **není pesimističtější** než live: nevyplněné ordery jsou v průměru ziskové a poměr 1.21 je téměř
stejný jako live 1.23. U v2rb (limity z D̂+shift) je selekce v historii neutrální až mírně negativní. Shift tedy v historii
filtruje lépe než live. Sklon vychází mírný (−0.08 až −0.21), ne −0.43; jde o jinou definici, vážený LS edge na vzdálenosti
limitu od DA. Penalizace agrese v enginu na 180 MW tedy nepochází hlavně ze selekce. Pochází z vlastního impactu na
přidané MW: fill roste z 1.46 na 1.97 M MWh, edge nevyplněných je jen +0.6 až +3.4/MW a curves re-clear spolu s
0.0195·net ho na 180 MW sní. Live čísla (20 MW, +48k za 91 dní) tento impact na 180 MW neobsahují.

## Kde se historie a live rozcházejí

- **Posledních 90 dní:** historie dává agresi za pravdu (top20–60 +40 až +230k vs v2rs, t < 1.4; top0 −198/−330k).
  To souhlasí s live H1.
- **550 dní a jaro (MAM):** agrese celé knihy na 180 MW jasně ztrácí (t −1.6 až −3.5) a maxDD se zhorší z −632 na −720k.
- **H2 (16–19 UTC):** historie to nepotvrzuje. h40_16_19 je ≈ v2rs a horší než čistý ladder, nevyplněné ordery v 16–19
  nemají vyšší edge než jinde (1.5 vs 0.4 u v2rb, 2.6 vs 3.6 u no_dhat).

## Verdikt pro 180MW kolo

| varianta | verdikt |
|---|---|
| v2rs (½ knihy +20) | **ponechat**: kompromis, v historii ≈ mezi ladderem a agresí, live jasně + |
| top0 (bez agrese) | NO-GO přepnout zpět: 550 d / MAM lepší, ale 90 d i live horší |
| top10 | NO-GO: horší než v2rs ve všech oknech |
| top20 / top40 / top60 | **NO-GO**: 550 d t ≈ −3.3 (v2rb), MAM t −1.6 až −3.1, vyšší DD; zisk jen v 90 d a ne signifikantní |
| agg40_0.5 | NO-GO: žádný zisk (t −1.4 / −0.2) |
| h40 16–19 (H2) | NO-GO: historie nepotvrzuje |
| h40 16–23 | NO-GO: neutrální (t 0.27 / −1.24), bez důkazu |
