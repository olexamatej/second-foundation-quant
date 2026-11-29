# Leaders @60 MW: co dělají gex, aLLMonds, Gaians, Margin Call Me, Els a Bazar a dá se to replikovat? (00:30 CET)

Data: GET-only dashboard (`fetch.sh`), stažené 2026-11-28 23:17 UTC, live do herního dne 2025-09-02. Settled 60MW dní je 32 (07-31..08-31).
Nástroje: `leaders.py` (tabulky, clustery, fit proxy; `--self-check` → **PASS**), `bt.py` (gate engine 550 d), `mc.py` (P(1.)).
Na hru se nic neposílalo, bot ani živé soubory se neměnily.

## Verdikt
1. **Lídři při 60 MW nemají žádný nový trik.** Kostra je stejná jako při 20 MW: fundament, často plná strana, prodej/nákup celého dne.
   Per MW vydělávají stejně jako předtím (gex 218, aLLMonds 220, Gaians 197, MCM 190, Els 189, Bazar 143 EUR/MW/den). **Propadli jsme my:**
   v 1. pol. června jsme byli 184 EUR/MW/den (lídři 192), při 60 MW máme 57.
2. **Celá mezera vzniká v 6 trendových dnech, kdy náš Ŝ silně sázel proti trendu** (wind/solar error dny). Δ(průměr lídrů − my) za 07-31, 08-10, 08-16, 08-19, 08-24 a 08-26 je **+276k**, celkem za 60MW fázi je to +261k. V ostatních dnech jsme s lídry zhruba vyrovnaní.
3. **Gate-legální replikace z veřejných spreadů nefunguje.** Proxy (lag-1, drift, hodinový bias, náš Ŝ) mají in-sample corr 0,85–0,96, ale OOS jen 0,3–0,6 a vysvětlí 25–85 % jejich PnL. Všechny drift/bias overlaye nad v2rs mají na historii @180 MW |t| < 1,3 nebo jsou záporné. **Kandidát k nasazení není: KILL.**
4. **P(1.):** když se 60MW režim přenese na 180 MW, je P(1.) ≈ 0. Pokud se vrátíme na úroveň v2rs z 03-29..07-30, je P(1.) ≈ 0,11. Páka je tedy **kvalita Ŝ v létě**, ne kopírování rivalů.

## 1. Benchmarky a clustery (60 MW, 32 dní, k EUR)
Plný nákup **+499** · hodinový bias (buy 06–16, sell 20–23, definice dashboardu) **+332** · lag-1 (znaménko D−1 00–11) **+131** · orákulum 2 103.
Týmy: aLLMonds **422** · gex **419** · Gaians 379 · MCM 364 · Els 362 · Bazar 275 · **my 109** (Mixstars −13).
- Clustery bitově stejného PnL jsou ve 13 dnech z 32. Ve 12 z nich jde o plný nákup nebo plný prodej při 60 MW. Plný nákup má 39 tým-dní, plný prodej 15.
  aLLMonds je na plné straně 11× (8 B / 3 S), gex 6× a Gaians 6×.
  Typický cluster je {aLLMonds, gex, Gaians, Watt Street, Lambda Mačka, fritézované opice}.
- **Škálují plně na 60 MW:** PnL je bitově rovné 60·Σs, tedy fill 60 MW ve všech 24 h. Limity buď nemají, nebo nevážou (price-taker), takže jde o market ordery.
  Ve smíšených dnech mají poměr PnL/full_buy 0,2–0,9, tedy částečné pozice nebo hodinové otáčení.
- Strana lídrů souhlasí se znaménkem našeho denního netu v 74–84 % velkých dnů (|fb| > 30k). S lag-1 je to jen 58–74 %. **Jsou fundamentální jako my**, jen mají v trendových dnech jinou stranu.

## 2. Klíčové dny (k EUR; fb = plný nákup @60)
| den | fb | gex | aLLMonds | Gaians | MCM | Els | Bazar | my | co se stalo |
|---|---|---|---|---|---|---|---|---|---|
| 08-24 | +85 | +18 | **+77** | +24 | +69 | +38 | −72 | **−73** | solar error +886 EUR·h/den. V 08–16 UTC jsme prodávali −60 MW při spreadu +95 až +209 |
| 08-19 | −103 | +49 | **+79** | +41 | −50 | +4 | −56 | −50 | wind −112 EUR/MWh každou hodinu. Kupovali jsme 60 MW v 15 hodinách |
| 08-26 | +80 | +2 | −7 | −6 | +10 | +14 | +18 | **−49** | wind +50/h. Byli jsme −60 MW skoro celý den, lídři ~flat |
| 08-16 | −62 | −62 (full B) | +2 | −33 | −60 | +11 | −35 | −47 | wind −787. Plný nákup prohrál, gex a MCM taky |
| 08-10 | −19 | +18 | −19 | +22 | −18 | −35 | −18 | −45 | smíšený den, prohráli jsme víc než všichni |
| 07-31 | +32 | −31 | −34 | −49 | −38 | −23 | −42 | −44 | prohrál každý (solar −525) |

## 3. Proč my: náš Ŝ ztratil skill
Korelace naší hodinové pozice se spreadem a hit rate po půlměsících:
| blok | corr(pos, s) | hit | my €/MW/d | lídři €/MW/d |
|---|---|---|---|---|
| 06a | 0,22 | 0,53 | 90 | 89 |
| 06b (od 06-24 wind-level) | 0,14 | 0,70 | 486 | 379 |
| 07a | 0,14 | 0,55 | 50 | −77 |
| 07b (od 07-23 thermal-nuc) | **−0,04** | 0,43 | −100 | −36 |
| 08a (60 MW) | 0,09 | 0,57 | 356 | 425 |
| 08b (60 MW) | 0,06 | **0,38** | **−174** | +25 |
- Při 60 MW je corr(pos, reziduální složka spreadu) **−0,38** (před 06-24 −0,05 až −0,12).
- **Overlaye wind-level a thermal-nuc to NEjsou.** Surový v2 Ŝ z `v2rb_shat.jsonl` (snapshot VM, do 08-02) má v 07b corr −0,14 a se znaménkem finální pozice souhlasí v 95 %. Propad má tedy základní model v letním režimu (solar/wind error dny).
  Overlaye sice skoro nemění stranu, ale přímý test bez live briefů udělat nejde. Pro D1: shadow s THERMAL_MERIT=False / WIND_LEVEL=False, až budou briefy.
- Lídři v těchto dnech buď drželi stranu trendu, nebo byli flat. Vyhráli tím, že nesázeli silně proti trendu, ne vyšší přesností.

## 4. Kandidáti (gate-legální, nad v2rs book; Δ proti base, paired t)
Historie 550 d, DA-curve re-clear + realised self-impact (`bt.py`, settlement = crowd180 `base`). Base @60 7,89M, @180 18,54M.
| varianta | @60 Δ (t) | @180 Δ (t) | @180 bez top-5 dnů | live 60 MW (frictionless, náš pos + overlay) |
|---|---|---|---|---|
| lvl0.25 (Ŝ + 0,25·L24, denní směr) | +153k (0,47) | −239k (−0,27) | −939k | −12k |
| hd14_0.25 (Ŝ + 0,25·hodinový 14d drift) | +142k (0,62) | +103k (0,18) | −542k | +1k |
| hbs5 (Ŝ ± 5 EUR hodinový bias dashboardu) | +267k (1,41) | −7k (−0,01) | −338k | +32k (0,74, pro α=0,25) |
| agst0.5 (½ q proti driftu) | −1,31M (−5,7) | −2,41M (−3,8) | | −16k |
| lvl0.5 / hd14_0.5 / hd28_0.5 / hbs10 / agst0 | záporné | −0,65 až −6,4M | | |
Nic nepřekonalo práh t ≥ 2,5 a nic neprošlo testem bez top-5 dnů. hbs (hodinový bias) by na live 60 MW pomohl (+63k při α=0,5), ale @20 MW v posledních 60 dnech ztrácí (−18k) a na historii @180 MW je nulový. Je to letní drift, ne hrana. **Nenasazovat. Žádný soubor za env přepínačem nevytvářím, protože kandidát neprošel.**

## 5. P(1.) (`mc.py`, 5denní bloky, 720 d @180 MW, lineárně ×180·0,7, start z aktuálního pořadí, mezera k lídrovi −281k)
| předpoklad o Δ(my − lídři) | €/MW/den | P(1.) |
|---|---|---|
| jako 60MW live | −136 | **0,000** |
| jako v2rs live 03-29..07-30 | +40 | 0,11 |
| celé live | +29 | 0,15 |
crowd_sim/mc.py (proti Mixstars) už neplatí: Mixstars z top 8 vypadli a reálný soupeř je aLLMonds/gex/Els.

## Doporučení pro koordinaci (před 03:30)
- **v2rs nechat** (žádný overlay rivalů). Kopírovat plnou stranu nebo drift je na historii @180 nula nebo ztráta.
- Jedinou realnou pákou je **omezit silné sázky Ŝ proti trendu v letních wind/solar error dnech**. To je práce na modelu (D1 / live60_diag), ne rule-copy. Před 04:00 to s t ≥ 2,5 nestihneme a já to nedoporučuju nasazovat.
