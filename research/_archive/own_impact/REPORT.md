# 4a: náš živý DA impact + sizing 180 MW (FINÁLE 02:05 CET 29. 11.)

**Verdikt pro 180 MW: SHIP současného sizingu beze změny** (v2rs, ½ knihy +20, q = min(180, |Ŝ|/2·0,0195)).
- **KILL:** ořez velikosti (cap 150/120 MW) a frac 0,75.
- **HOLD:** frac 0,25.
- Kritérium změny: párové t ≥ 2 ve všech třech světech (realised k 0,0195; 0,0075; 0,0195 + crowd 1), stejné znaménko za posledních 90 d a naměřené k uvnitř intervalu. Žádná varianta ho nesplňuje.

## Nástroj
```
uv run python -I research/own_impact/fetch.py            # GET-only (1 req / 4 s, stop na 429) + scp pnl.jsonl z VM
uv run python -I research/own_impact/monitor.py          # report, CSV v cache/out/hours.csv
uv run python -I research/own_impact/monitor.py --self-check
```
Self-check je PASS:
- rekonstruovaná DA s našimi ordery = publikovaná DA v 99,98 % hodin (|err| < 1e-4, ceny mají 4 desetinná místa). Jediný outlier je 2025-03-25 h16 (−0,28 EUR), příčinu jsem nedohledal;
- fill každého orderu sedí s logem, max chyba 8e-4 MW;
- syntetický add/remove proti `bot.impact.clear_with_order`: 0/200 neshod.

## Měření (DA bez nás = živá křivka minus naše ordery z pnl.jsonl; 90% CI je bootstrap přes dny)
| fáze | dny / h | Ø \|net\| MW | náš DA posun EUR/MWh | vlastní k EUR/MWh/MW | skutečnost / PROFILE | taker sklon 180 MW bez nás |
|---|---|---|---|---|---|---|
| 20 MW | 208 / 4 905 | 19,7 | 0,150 [0,135; 0,165] | 0,0076 [0,0068; 0,0084] | 0,89 | 0,0074 [0,0071; 0,0078] |
| 60 MW | 146 / 3 420 | 50,3 | 0,379 [0,350; 0,410] | **0,0075 [0,0070; 0,0081]** | **0,88** | 0,0075 [0,0070; 0,0080] |

**Model (k = 0,0086, `PROFILE`) sedí, nebo je mírně konzervativní.** Při 60 MW je poměr skutečnost/model 0,88. Odhad se s přibývajícími dny posouval: po 43 dnech 0,0093, po 84 dnech 0,0084, po 146 dnech 0,0075. Pozdější (zimní) křivky jsou plošší.

Fill při 60 MW je 0,86 na buy a 0,80 na sell. Rozhoduje poloha limitu proti DA bez nás:

| limit − DA_ex [EUR/MWh] | fill |
|---|---|
| ≤ 0 | 0 % |
| 0 až 5 | 94 % |
| 5 až 10 | 99 % |
| > 10 | 100 % |

Vlastní impact nás z fillu nevytlačuje.

## Projekce na 180 MW (stejný žebřík ×3 přečištěný na živých 60MW křivkách bez nás)
- Posun **1,10 [1,02; 1,18] EUR/MWh**, model říká 1,56.
- **k pro 180 MW: k_eff 0,0074 [0,0068; 0,0079]**, Ø |net| 150 MW.
- Hodiny s posunem > 5 EUR: 5,1 %. **Dny s průměrem > 5 EUR: 0 / 146** (×9 na 20MW dnech: 0,5 %).
- DA náklad ≈ 3,9k EUR/den.
- Výhrada: ostatní týmy jsou v projekci na své 60MW velikosti a realised impact v ní není. Dav ×3 je pokrytý během sizingu s crowd = 1 a prací crowd agentů.

## Sizing 180 MW (550 d engine `research/sizing/evaluate.py` přes `sizing180.py`, párově proti živému v2rs)
Δ EUR/den (t), postupně ve světech realised k 0,0195 / 0,0075 / 0,0195 + crowd 1:

| varianta | Δ | za posledních 90 d |
|---|---|---|
| velikost k 0,015 | −309 (−2,5) / −40 (−0,3) / −183 (−1,5) | |
| k 0,0233 | +97 (0,9) / −138 (−1,3) / +13 (0,1) | |
| k 0,0271 (= 0,0195 + DA k) | +115 (0,6) / −370 (−1,8) / −38 (−0,2) | |
| k 0,035 | −121 (−0,3) / −1 125 (−2,8) / −354 (−0,8) | |
| off 10 | +10 / −93 / +262 (1,05) | |
| off 30 | −137 / −87 / −423 (−2,6) | |
| frac 0,25 | +411 (1,4) / +66 (0,2) / +856 (2,9) | +101 / −289 / +139, t ≤ 0,2 |
| frac 0,75 | −632 (−2,4) / −222 (−0,8) / −1 125 (−4,2) | |
| cap 150 | −3 805 (−6,1) / −5 477 (−8,6) / −3 161 (−4,9) | |
| cap 120 | −8 265 (−6,5) / −11 394 (−8,9) / −6 994 (−5,3) | |
| v2rb (base) | +425 (0,7) / −176 (−0,3) / +1 456 (2,3) | −633 / −1 300 / −349 |

Optimum je v k ∈ [0,0195; 0,027] ploché, rozdíly jsou ±0,1–0,4k EUR/den. Engine používá zero-team křivky s k 0,0086 a živé k vyšlo 0,0074–0,0075, takže engine DA impact spíš nadhodnocuje. Velikost to nemění, varianta k 0,0233 dává jen ±0,1k.

## Dopad na P(1.) (`p1_delta.py`, cesty a váhy z `research/crowd_sim/mc.py`, G0 = 0)
| Δ EUR/den | −10k | −5k | −3,8k (cap150) | −2k | −1k | 0 | +0,4k | +1k |
|---|---|---|---|---|---|---|---|---|
| E P(1.) režim L | 0,685 | 0,831 | 0,867 | 0,914 | 0,936 | **0,955** | 0,961 | 0,970 |
| min P(1.) L | 0,01 | 0,12 | 0,22 | 0,38 | 0,50 | 0,60 | 0,64 | 0,72 |

Každý 1k EUR/den změní P(1.) o ≈ 1,5–2 pb. Ořez na 150 MW by stál ≈ −9 pb. Naměřené k je pod modelem, což dává ≈ +0,5k EUR/den (≈ +1 pb P(1.)) jako rezervu, ne riziko.

## Provoz
- VM byla od 01:05 přes WireGuard nedostupná. Naše ordery po 2025-10-22 proto pocházejí z `get_team_results` (round id = `source_round_id` křivek), viz `cache/pnl_api.jsonl`.
- Fetch dostal dvakrát 429 (sdílený limit s botem). Teď posílá 1 request za 8 s, nejvýš 15 dní na běh, a při 429 se hned zastaví.
