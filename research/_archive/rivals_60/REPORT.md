# Rivalové na 60 MW: chování, shluk, adaptace (read-only)

Stav **00:40 CET 29. 11.** (fetch 23:37 UTC): live dny 2025-01-01..10-11. Z toho 211 dní při 20 MW a **73 dní při 60 MW (07-31..10-11)**.
Data jsou z dashboardu přes GET (`fetch.sh`, bez klíče) a leží v `data/`, které se necommituje. Skripty:
- `an.py`: počty týmů na plné straně a skupiny s identickým PnL,
- `members.py`: členství ve shluku,
- `strat.py`: OLS rozklad strategií,
- `an60.py`: EUR/MW/den po capu, proxy z `rival_proxy/out/fit_live.json`, monitorovací pravidlo,
- `loop.sh`: refetch každých 20 min.

## 0. Hlavní zjištění (první stav)
1. **Monitorovací pravidlo je SPUŠTĚNO.** Mixstars − my na 30denním okně 08-30..09-28 (bez května a října) = **+45 EUR/MW/den** při prahu 10. Korelace Mixstars s proxy (d) na 30denních oknech je 0,17–0,60, celkově 0,43, tedy pod prahem 0,5.
2. **Větší problém jsme my, ne Mixstars.** Při 60 MW máme **29 EUR/MW/den**. Oracle capture je **3 %** proti 20 % při 20 MW, fill 76 %, ~46 MW průměrně.
   - Ostatní: aLLMonds 139, gex 125, Margin Call Me 109, fritezovane 103, Els 98, Watt Street 76, 2Good 73, Mixstars 36.
   - Mezera k aLLMonds je **+109 EUR/MW/den**, k Els +69.
   - Pořadí: aLLMonds 1 481k, gex 1 301k, Els 1 264k, fritez 1 060k, **my 1 030k (5.)**, 2Good 1 023k, Mixstars 1 013k.
   - Měsíčně při 60 MW (EUR/MW/den), my / aLLMonds / gex / Els:

     | měsíc | my | aLLMonds | gex | Els |
     |---|---|---|---|---|
     | srpen | 73 | 259 | 231 | 195 |
     | září | 0 | 120 | 64 | 45 |
     | říjen | 56 | −86 | 54 | 14 |

   - **Doporučení pro koordinaci:** prověřit v2rs při 60 MW, hlavně srpen a září. Červenec a srpen 2025 jsou nákupní měsíce: full_buy dává +526 a +251 EUR/MW/den. Rivalové je berou, my ne.
3. **Shluk se při 60 MW rozpadl.** Skupina ≥ 3 týmů s bitově stejným PnL za posledních 14 dní neexistuje a za 30 dní byla jen 3krát. Při 20 MW to bylo 18 dní z 30.
   - Počet týmů na plném prodeji podle D−1:

     | D−1 | 20 MW (posledních 80 dní) | 60 MW |
     |---|---|---|
     | ≤ −800 | 6,2 | 1,5 |
     | −800..−300 | 4,1 | 1,1 |

   - Plný nákup po kladném D−1 zůstal: 2,1–2,3 týmu proti 0,9–2,1 při 20 MW.
   - Je to podmíněno D−1, takže to není jen tím, že léto je nákupní. **Prodejní stádo se přestalo tvořit.**
4. **Kdo jde na plnou stranu, jde na plných 60 MW.** Typ „20 MW při capu 60“ (PnL = ±full_buy/3) se objevil jen 0–1krát. Plnou stranu při 60 MW drželi:

   | tým | dní plný nákup | dní plný prodej |
   |---|---|---|
   | aLLMonds | 15 | 7 |
   | Watt Street | 9 | 10 |
   | gex | 9 | 1 |
   | nahé op(i)ce | 4 | 7 |
   | Margin Call Me | 7 | 2 |
   | Els | 0 | 0 |
   | Mixstars | 0 | 1 |

   Nezmenšili se. Změnili pravidlo: méně trvalého shortu, víc fundamentu nebo hodin. Els a Mixstars z plné strany úplně odešli.

## 1. Strategie top týmů (20 MW, posledních 30–60 dní před 60 MW; `strat.py`)
OLS denního PnL na benchmarky lagAM = sign(ΣD−1 0–11 UTC)·full_buy, trvalý short, hodinový bias a naše PnL jako zástupce fundamentu. Práh c udává, kdy tým jde na plný prodej: am(D−1) < c.

| tým | short | hod. bias | fundament | lagAM | R² | práh c | dní plný prodej / nákup (60 d) |
|---|---|---|---|---|---|---|---|
| Mixstars | 0,70–0,79 | 0,29–0,52 | 0,06–0,25 | ~0 | 0,72 | −550 | 17/1 |
| aLLMonds | 0,14–0,41 | ~0 | 0,55–0,69 | ~0 | 0,65 | −400..−500 | 22/4 |
| Els | 0,23–0,42 | 0,16–0,34 | 0,33–0,55 | 0,1–0,3 | 0,7 | −200..−550 | 22/5 |
| gex | 0,60–0,66 | 0,18–0,21 | 0,25–0,34 | 0,05–0,18 | 0,9 | −600..−800 | 13/1 |
| nahé op(i)ce | 0,44–0,49 | 0,36–0,40 | 0,43–0,64 | 0–0,24 | 0,8 | −200..−350 | 18/1 |
| Gaians | 0,07–0,19 | 0,04–0,19 | 0,53–0,71 | 0,1–0,4 | 0,8 | −550 | 13/3 |
| fritezovane | 0,50–0,60 | 0,18–0,57 | 0,33–0,42 | 0,13–0,18 | 0,75 | −200..−550 | 22/0 |
| Watt Street | 0,67–0,70 | 0–0,19 | 0,14–0,20 | ~0 | 0,75 | +250 (téměř vždy short) | 34/0 |
| 2Good2BeTrue | 0,68 | ~0 | 0,18–0,29 | ~0 | 0,8 | – | 9/0 |
| Pastikari | 0,12–0,26 | – | 0,28–0,33 | – | 0,3 | – | 6/0 (nevysvětlený) |

Kostra je u všech stejná: **sell-skew + plná strana po silně záporném dopoledni D−1 + fundament + hodiny.**
- Limit vs. market: dashboard nepublikuje ordery a DA křivky potřebují klíč (cache je jen do 05-15). Podle `crowd_live` stojí prodeje týmů na podlaze −500, tedy fakticky market. Bitově stejné PnL při 20 i 60 MW vyžaduje plný fill, takže na plných dnech jde o market/agresivní limity.
- Shluk se točí: 18 různých týmů za 30 dní, nejčastěji Lož nemá nohy, aLLMonds, Els, Watt Street, fritez, Gaians a Mixstars (8–9 dní).

## 2. Odhad pro 180 MW (předběžně)
- N na plném prodeji po silně záporném D−1: **~1,5 (0–3)**, ne 5–10. Na plném nákupu po silně kladném D−1: **~2,2**.
- Objem: kdo jde na plnou stranu, jde na cap. F̂ ≈ 1,5×180 ≈ 270 MW prodej, resp. 2,2×180 ≈ 400 MW nákup. Mechanický posun DA je tedy ~2–3 EUR/MWh, ne 12–15.
- Adaptace už proběhla, a to už při 60 MW: P ≈ 0,8, že se při 180 MW prodejní stádo neobnoví. Crowd korekce pro N=10 (`sf-crowd-180`) by při skutečném N ~1–2 stála peníze: „no crowd“ N10 −11k/den. **Nenasazovat N ≥ 5.**

(Aktualizace s dalšími 60MW dny níže.)

## 3. Finální stav (02:45 CET)
**Dashboard je od ~00:59 CET nedostupný.** Fetch v 00:59–02:23 skončil timeoutem, ověřeno curl v 02:39. Poslední data jsou z 23:39 UTC, tedy live do 2025-10-15 a **76 vypořádaných dní @60 MW (07-31..10-14)**. Nic novějšího nemám.

**Pořadí @60 MW (EUR/MW/den, rozdíl proti nám):**

| tým | EUR/MW/den | − my |
|---|---|---|
| aLLMonds | 168 | +149 |
| gex | 150 | +131 |
| Els | 117 | +98 |
| fritezovane | 115 | +96 |
| Watt Street | 92 | +73 |
| Margin Call Me | 90 | +71 |
| 2Good2BeTrue | 69 | +50 |
| Gaians | 68 | +49 |
| nahé op(i)ce | 52 | +34 |
| Pastikari | 26 | +7 |
| Mixstars | 25 | +6 |
| **my** | **19** | 0 |

- Proti Mixstars je celé okno jen +6, ale 30denní okno bez října dává +45, takže **monitor je spuštěný**.
- Korelace s proxy (d) @60: Mixstars 0,45, Els 0,19, aLLMonds 0,32, gex 0,52. Proxy z 20 MW už rivaly nepopisuje.
- Naše slabina je **hit ~0,48 od července** (červen 0,63), ne fill (76 %). Řeší `research/sf60_diag`.

**Shluk @60 MW** (76 dní):
- Plný prodej po D−1 < −300: v průměru **1,2 týmu**, maximum 6. Při 20 MW to bylo 4–6.
- Plný nákup po D−1 > +300: **2,15 týmu**, maximum 7.
- Druhá polovina 60MW fáze (od 09-07): prodej 1,5, nákup 1,3. Stádo se neobnovuje a velikost zůstává malá.
- Na plné straně aspoň jeden den bylo 17 týmů. Nejčastěji aLLMonds 24 dní, Watt Street 19, Lambda Mačka 13, nahé op(i)ce 11, gex 10.
- Kdo jde na plnou stranu, jde na **plný cap** (vzor 1/3 capu se objevil 1×). Na plných dnech je fill bitově plný, tedy market nebo agresivní limit.

**Odhad pro 180 MW (vstup pro crowd korekci):**
- **N_sell ≈ 1,2 (80% interval 0–3)** po záporném D−1, **N_buy ≈ 2 (0–4)** po kladném D−1, objem = cap 180.
- To dává F̂ ≈ −220 MW (sell) / +380 MW (buy) a mechanický posun DA ~1,5–3 EUR/MWh (`crowd180` §1).
- Pravidlo „N = 5–10 trvale na prodej“ už neplatí.
- **P(adaptace, tj. stádo N ≥ 5 se při 180 neobnoví) ≈ 0,8.** Zbývajících 0,2 je riziko, že sezóna znovu otočí na trvale krátký trh, jaro 2026/27, kde shluk vznikal v dubnu a květnu 2025.

**Doporučení:**
1. Crowd korekci s N ≥ 5 **nenasazovat**. Varianta „no crowd“ N10 stojí −11k/den @180. Pokud vůbec, pak symetricky s N ≈ 1–2 a znaménkem podle D−1.
2. Priorita před 03:30 je náš hit @60, ne rivalové.
3. Monitor po 03:30 sledovat dál: 30denní mezera k aLLMonds, gex a Mixstars a počet týmů na plném prodeji po D−1 < −300. Pokud znovu přesáhne 4, crowd korekci zvážit znovu.
