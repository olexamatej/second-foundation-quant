# Audit60: platí noční závěry „nic neměnit, v2rs je lokální optimum“ na živých 60MW datech? (29. 11. ~00:25 CET)

Read-only. Data jsem stahoval jen GET z dashboardu (`teams?days=all`, `teams/day` 07-31..09-07, `market/range`) a z read-only kopií VM `runs/live/{pnl,v2rd_dhat,v2rb_shat}.jsonl`. Herní API jsem nepoužil, `bot/` je beze změny a nic jsem nenasadil. Data v `data/` nejsou commitnutá.

**Hlavní závěr: „nic neměnit“ nemá oporu.** Tvrzení P(1.) ≈ 0,95 stojí na třech předpokladech a na živých 60MW datech neplatí ani jeden:
- hlavním rivalem je Mixstars,
- prodávající lag-1 dav posouvá DA,
- náš výkon na MW zůstane jako při 20 MW.

Se skutečnými vstupy vychází P(1.) ≈ 0,00. Opačný závěr, že nějaká konkrétní změna pomůže, z dat ale také neplyne (viz bod 4).

## 1. Self-checky (všechny PASS, ale netestují nic z 60MW fáze)
| nástroj | výsledek | co testuje doopravdy |
|---|---|---|
| `crowd_hours/flow.py` | PASS 7/7 | syntetika, look-ahead a clearing na cache 01-01..05-15 (20 MW). Netriviální, ale jen o 20 MW. |
| `orders_exploit/exploit.py` | PASS 3/3 | Strana Mixstars 0,97 na 31 dnech z `crowd180/data`, ta končí 06-19, tedy jen 20 MW. Vzorek tvoří jen dny, kdy byl Mixstars v plné straně (selekce). Parita a mechanika jsou interní konzistence. |
| `sim_realised/realised_model.py` | PASS 9/9 | Mapa fundamentů a parita enginu jsou poctivé. Live část končí 08-06 (≈ 6 dní při 60 MW). |
| `sim_curves/cli.py` | PASS 6/6 | Rekonstrukce historických křivek. Poctivé, ale jen historie. |
| `own_impact/monitor.py` | PASS 3/3 | Rekonstrukce DA s našimi ordery. Poctivé. |
| `orders_decode/decode.py` | PASS 7/7 | Dekódování orderů včetně null testu. Poctivé. |

Žádný self-check nekontroluje závěr reportu, jen nástroj. PASS tedy neznamená, že závěr platí při 60 MW.

## 2. Předpoklady proti realitě 60 MW (39 dní, 07-31..09-07)
| veličina | predikce (zdroj) | realita 60 MW |
|---|---|---|
| naše PnL/MW/den | ~243 (rival_proxy hist @60 čer–srp × 0,95) | **53–55** (VM: 53,0 ± 105; dashboard 55,4), **14. z 21** |
| totéž při 20 MW (duben+) | – | 201,7, tedy +13,8 ± 44,6 nad top 3 |
| my − top 3 (aLLMonds, gex, Els) | rival_proxy: rezerva ~+10 EUR/MW/den | **−100,5 ± 83,4**; změna proti 20 MW −114 ± 95 (**t −1,2**) |
| aLLMonds / gex / Els | proxy ~66 / ~186 / ~138 | 218 / 213 / 180 |
| Mixstars | 167 × 1,24 ≈ 207 | **−15** (11. celkově, 821k). Rival to není. |
| dav plného prodeje | 5,4 týmu/den (20 MW), N 3–10 | **0,42 týmu/den** (≥3 jen 2/33 dní). Plný nákup 1,5/den. |
| čistý tok ostatních (křivky, bez týmových kroků) | prodej, při 60 MW −300 až −600 MW | hrubě 3× (sell 684, buy-lim 499, cap-buy 174 MW/h), **čistě −11 MW/h** |
| posun DA od týmů | −2,3 až −5 EUR/MWh (crowd180 5–10×60) | **+0,8** (sd hodiny 9,4). Při 20 MW −0,8. Denní sklon 0,0136/MW (20 MW: 0,0079 ≈ mechanika) |
| DA − D̂ (náš bot) | −6,6 (orders_exploit, 20 MW) | **+25,9** (buy +27,8 / sell +23,2) = srpnový drift ridge D̂ z sim_curves (−25,7), ne dav |
| fill-filtr (sim_curves: plněné 16,9 vs neplněné 5,0) | trvá | 20 MW: plněné +11,2 vs neplněné −1,7. **60 MW: +1,7 vs −2,0, plní se 94 % hodin.** Filtr zmizel. |
| trefa strany / corr(Ŝ, spread) | – | 0,569 → **0,470**; 0,164 → **0,092** |

Pro 180 MW: dav DA nehýbe a Mixstars nehraje roli. Jsme ve světě „N0, k0“, kde crowd_sim sám dával base jen 0,60, a to ještě proti slabšímu rivalovi.

## 3. P(1.) přepočítané (`mc60.py`)
Start je 1 030k vs 1 302k (−272k, 00:20). Do 04:00 zbývá ~440 kol při 60 MW (tempo ~1,9 kola/min), pak 720 kol při 180 MW. Celkem ~156k MW·dní, takže **mezera −272k = jen 1,7 EUR/MW/den**. Startovní mezera tedy rozhoduje málo, rozhoduje edge na MW.
- **A) bootstrap 39 živých dní všech 21 týmů** (5denní bloky, ×3 pro 180 MW):
  - P(1.) **0,000** (medián pořadí 14);
  - s nejistotou parametrů (každá cesta má vlastní „pravý svět“) **0,001**;
  - kdybychom přidali +50 / +100 / +150 EUR/MW/den: 0,014 / 0,076 / 0,68 (s nejistotou jen pro 0/50/100).
- **B) `crowd_sim/mc.py` se skutečnými vstupy:**
  - vstupy: G0 −272k, my ×0,22 (live/hist @60), rival ×1,10 (aLLMonds live / Mixstars proxy hist);
  - N0 k0: **0,60 → 0,00**; N0 k.0075: 0,79 → 0,00; N3 k0: 0,95 → 0,00; N5 k.0075: 1,00 → 0,84 (tento svět ale v datech není).

Výhrada: 39 dní je málo a sd dne je ~100 EUR/MW. Že jsme při 60 MW strukturálně horší, je jen t −1,2. Ani při návratu na úroveň z 20 MW (+114) ale nevychází P(1.) nad ~0,1–0,4.

## 4. Závěry: PLATÍ / NEPLATÍ / NEJISTÉ
`[O]` = ověřeno na 60MW datech, `[E]` = extrapolace ze 20 MW nebo historie, kterou 60 MW neotestovalo.

| závěr | verdikt | důvod |
|---|---|---|
| crowd_sim: P(1.) ≈ 0,95 s v2rs @180 | **NEPLATÍ** [O] | Rival, dav i mezera neodpovídají realitě (bod 2). S reálnými vstupy vychází 0,00. Model navíc vynechává 440 kol při 60 MW. |
| crowd_sim: nenasazovat v2rs_crowd (SF_CROWD_N=0) | **PLATÍ** [O] | Dav se při 60 MW neškáluje do plné strany (0,42/den) a čistý tok je ≈ 0. Kontra-obchod by platil za fantomový F̂. |
| rival_proxy: v2rs poráží proxy rivalů @60/180 | **NEPLATÍ** [O] | Predikce 243 vs realita 53. Lídři jsou nad proxy. Vlastní spoušť reportu (rival > my o > 10 EUR/MW/den na 30 dnech) **je splněná**: +100 až +165. |
| rival_proxy: Mixstars = hlavní hrozba | **NEPLATÍ** [O] | Mixstars má −15 EUR/MW/den. Hrozbou jsou aLLMonds, gex a Els. |
| crowd_hours: KILL cutu „neškodit si“ | **PLATÍ, ale bezpředmětné** [O] | Čistý tok davu je ≈ 0 a není co řezat. Premisa „dav na naší straně 83 % h“ je ze 20 MW. |
| orders_exploit: KILL dhat/nores/flip/žebřík | **PLATÍ** [E] | Relativní výsledky vůči base. Postavené na Mixstars-proxy, na 60 MW netestované. Nic je nevyvrací. |
| orders_exploit: pilefull HOLD jako pojistka | **NEPLATÍ** [O] | Pojistka cílí na Mixstars. Ship kritérium 1 (Mixstars ≥ my) nesplněno a proti lídrům nemá mechanismus. |
| sim_realised: curve_p2 KILL | **NEJISTÉ** [E] | Test běžel na historii a na live do 08-06. corr(Ŝ, spread) při 60 MW spadla na 0,09, takže base sama slábne. |
| sim_curves: KILL D̂ z křivek („D̂ chyba je užitečný fill-filtr“) | **NEJISTÉ, spíš NEPLATÍ zdůvodnění** [O] | Při 60 MW je DA − D̂ = +26 a plní se 94 % hodin. Filtr 12,8 → 3,7. Re-test curve-D̂ na 60MW dnech jsem nestihl (nástroj je v `sim_curves/live.py`, `dashift.py`). |
| crowd180: v2rs_crowd HOLD do live 60 MW checku | **PLATÍ → KILL** [O] | Check je hotový: dav neškáluje, DA posun +0,8. Pozor: v `crowd180/REPORT.md` chybí slíbená sekce s verdiktem. |
| season_prior: HOLD | **PLATÍ** [E] | Netestováno. Srpen 2025 má spread +11 vs srpen 2024 −12,4 (sf-60mw-drop), takže prior z let 2023–24 by spíš škodil. |
| impact.md: mechanika ~0,0075–0,0086/MW | **PLATÍ** [O] | 20 MW denní sklon 0,0079. Při 60 MW 0,0136 (šum, 40 dní). |

## 5. Co z toho plyne pro rozhodnutí před 03:30
1. **„Nic neměnit, P ≈ 0,95“ už nepoužívat jako argument.** Při současném výkonu je P(1.) ≈ 0. Status quo není bezpečná volba, je to téměř jistě 4.–14. místo.
2. Protože mezera na MW je malá (1,7 EUR/MW/den) a P(1.) je ≈ 0, má pro cíl „1. místo“ kladnou hodnotu i změna, která zvýší rozptyl nebo se přizpůsobí živému režimu. Při rozhodování maximalizovat P(1.), ne E[PnL] na historii. KILL verdikty z historie 2023–24 (t < 2) jsou proti tomu slabý argument, protože historický srpen měl opačné znaménko spreadu.
3. Konkrétní páky k rozhodnutí koordinací (měřené, ne testované gate):
   - (a) **bias D̂ +26** (živý drift, sim_curves ho zná): korekce D̂ na trailing live DA − D̂ (≤ D−2);
   - (b) **směr proti živému režimu**: neprodávat proti kladnému trailing live spreadu (sf-60mw-drop, sf-drop-0903; lídři jsou víc long).

   Výsledky D1 (`live60_diag`) a D2 (`leaders60`) byly v době psaní nehotové.
4. Před 03:30 přepočítat P(1.) z čerstvých dat (3 příkazy, ~1 min):
```
bash -c 'cd research/audit60/data && curl -fsS "http://10.77.42.1/dashboard/api/agent/v1/teams?days=all" -o teams.json'   # + td_*.json přes teams/day
uv run python -I research/audit60/mc60.py research/audit60/data/td research/audit60/data/teams.json <zbývající_kola_60>
uv run python -I research/audit60/did.py research/audit60/data/teams.json
```

## Soubory
- `teams60.py`: PnL/MW podle týmu.
- `did.py`: 20 vs 60 MW vs top 3.
- `crowd60.py`: dav podle stylů.
- `dashift.py`: posun DA od týmů z křivek, filtr limitních kroků roztažený na cap.
- `live_vm.py`: náš bias D̂, fill a trefa.
- `mc60.py`: P(1.).
