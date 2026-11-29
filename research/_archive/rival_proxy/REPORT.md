# Rival proxy: jak se top rivalové vyvinou na 60/180 MW a kde je porazíme (read-only, 28. 11. ~23:10 CET)

Stav k 2025-06-02 (153 vypořádaných live dní, 20 MW, `teams?days=all`): **Els 807,7k · Mixstars 783,0k · my 737,8k** · aLLMonds 736,4k · Pastikari 694,5k · gex 630,9k.
Zbývá ~57 dní @20, 480 @60 (sim 2025-07-30..2026-11-21), 720 @180 (sim 2026-11-22..2028-11-10).

Skripty jsou v tomto adresáři: `fetch.sh` (jen GET na dashboard), `fit_live.py`, `fit_oos.py`, `hist_proxy.py`, `hist_v2rs20.py`, `monthly.py`, `mc.py`, `regime.py`. Výstupy jsou v `out/`. Na hru se nic neposílalo a bot ani VM se neměnily.

## 1. Proxy rivalů (gate-legální, fit na live denní PnL @20 MW bez frikce)
Pozice v hodině h je `pos_h = clip(side + β·sign(hb_h) + γ·sign(Ŝ_h), −1, 1)` × MW. Strana dne je `side = sign(w1·ΣS(D−1, 0–11 UTC) + Σ_{j=2..nd+1} ΣS(D−j) + c)`. `hb_h` je průměrný spread stejné hodiny D−2..D−29 a Ŝ je náš fundamentální odhad. V historii je to v2rs Ŝ s geometrickým solarem, live jde o znaménko našich fills. Grid má ~1 000 kombinací, takže jsem udělal OOS kontrolu: fit < 04-01, test ≥ 04-01 (`fit_oos.txt`).

| rival | nejlepší proxy (rodina d) | corr | R² | OOS corr | shoda plné strany | bez Ŝ (rodina c) corr |
|---|---|---|---|---|---|---|
| **Mixstars** | side = sign(ΣD−1 dopol. + ΣD−2 − 400), γ=1 → **prodávej, pokud včerejšek nebyl silně kladný**, plus fundament | **0,80** | 0,64 | 0,84 | 1,00 (34 sell / 2 buy) | 0,74 |
| **Els** | vždy prodej, β=0,5 hod. bias, γ=1 → **trvalý short**, otočí jen s fundamentem a hodinou | 0,77 | 0,60 | 0,87 | 0,92 (61/5) | 0,69 |
| gex | sign(ΣD−1 dopol. − 200), β=1, γ=1 | **0,85** | 0,73 | 0,89 | 0,95 | 0,81 |
| aLLMonds | sign(ΣD−2 + ΣD−3 − 200), β=1, γ=1 | 0,75 | 0,56 | 0,70 | 0,87 | 0,72 |
| Pastikari | sign(ΣD−1 dopol. − 400), β=0,5, γ=1 | 0,56 | 0,31 | 0,42 | 1,00 | 0,43 (špatně vysvětlený) |

Všichni rivalové mají stejnou kostru: **lag-1 znaménko z dopoledne D−1, posunuté k prodeji (práh −200 až −400 EUR·h, tj. ~−10 až −17 EUR/MWh), plus hodinový bias, plus nějaký fundament.** Samotné `sign(ΣD−1 dopol.)` udělalo live 725k, tedy skoro tolik co my.

## 2. Historie 2023-07..2024-12 (550 dní, DA-curve engine, self-impact, proxy = market order |pos|·L)
Součty: v2rs @180 = **19,4M** proti nejlepší proxy Mixstars_d 13,7M (Els_d 7,8M). Bez fundamentu (rodina c) je Els −3,5M: trvalý short při 180 MW sám sebe zabije. @60: v2rs 8,4M proti Mixstars_d 6,2M. @20: v2rs 3,0M proti Mixstars_d 2,3M.
Live a historie se liší: live/hist za stejné měsíce (leden–květen) je u nás **0,95**, u Mixstars **1,24**, u Els 1,12. Jaro 2025 bylo trendově krátké a to prodejní kostře svědčí.

Měsíčně (k EUR, rodina d @180, v2rs − nejlepší proxy toho měsíce):

| měsíc | v2rs | Mixstars | Els | v2rs − best |
|---|---|---|---|---|
| 2023-07..09 | 708/873/987 | 171/165/452 | −106/194/439 | **+175/+596/+535** |
| 2023-10 | 1145 | 1564 | 602 | **−419** |
| 2023-11..12 | 1496/798 | 971/654 | −95/−36 | +525/+144 |
| 2024-01..02 | 208/1111 | −23/739 | −365/381 | +231/+300 |
| 2024-03 | 130 | −786 | 336 | −206 |
| 2024-04 | 892 | 666 | 718 | +174 |
| **2024-05** | 2560 | 3020 | 3162 | **−718** |
| 2024-06..09 | 224/879/1977/714 | 5/466/1830/108 | −844/289/1585/−165 | **+163/+413/+73/+606** |
| 2024-10 | 1364 | 1322 | 398 | −83 |
| 2024-11 | 2622 | 1466 | 830 | **+698** |
| 2024-12 | 745 | 902 | 477 | −157 |

Celá tabulka pro 20/60/180 a rodiny c/d je v `out/monthly.md`. Kalibrovaný průměr za den @180 (L), my − Mixstars podle kalendářního měsíce: led +7, úno +5, **bře +36**, dub +1, **kvě −43**, čer +7, čec +12, srp +4, **zář +15**, **říj −20**, **lis +15**, pro −8 k/den. Leden až červen pokrývá jen rok 2024, takže tyto hodnoty jsou šum ×2. Korelace měsíčního průměru spreadu s (my − Mixstars) je 0,53: **když měsíc vyjde kladný nebo se otočí, rivalové prodávají do obratu a my bereme.** Gate-legální regime flag (průměr spreadu D−2..D−15) mezeru nerozlišuje. Proti Mixstars jsme kladní ve všech pěti režimech (+8 až +14k/den @180), takže rozhoduje realizovaná sezóna, ne zpožděný filtr.

## 3. Projekce zbytku hry (MC, 4 000 cest, párové 5denní bloky ze stejného kal. měsíce)
H znamená historii tak, jak je. L znamená live režim: každý (my i rivalové) dostane svůj poměr live/hist z ledna až května. L je konzervativní varianta, protože předpokládá, že jaro 2025 rivalům vydrží. Crowd impact (víc prodejců najednou) v modelu není, ten řeší `sf-crowd-180`. Adaptace rivalů na 180 MW v modelu také není.

| scénář | P(1.) H | P(1.) L | medián konec (L): my / Mixstars / Els |
|---|---|---|---|
| v2rs beze změny (rodina d) | 1,00 | **0,75** | 30,5M / 28,8M / 17,5M |
| v2rs + sezónní prior **(PLACEHOLDER +3,3k/d @180, +1,4k/d @60, z `sf-seasonal-summer`, ne gate)** | 1,00 | **0,97** | 33,5M / 28,8M / 17,5M |
| rivalové bez fundamentu (rodina c) | 1,00 | 1,00 | 30,5M / 15,3M / −0,8M |

Potřebný edge (L, d), tedy posun naší PnL v EUR/MW/den na 60/180: −20 → 0,30 · −10 → 0,53 · 0 → 0,75 · +10 → 0,90 · +20 → 0,97. **Rezerva proti Mixstars je ~10 EUR/MW/den (~1,8k/den @180).** Pokud nás Mixstars na MW dožene o víc, padáme pod 50 %. Hlavní hrozba je Mixstars, Els při 180 MW sám sebe vyřadí trvalým shortem.

## 4. Doporučení
1. **Neměnit strukturu v2rs směrem ke shluku (plná strana, trvalý short).** Při 180 MW market-short stojí self-impact Els proxy −3,5M za 550 dní. Naše výhoda je nekorelovaný fundament a roste s MW: @20 +0,8M, @180 +5,7M proti nejlepší proxy. Plná velikost musí zůstat hlavně v **červnu až září, listopadu a lednu až únoru**, kde v historii bereme +0,15 až 0,7M/měsíc @180 proti nejlepšímu rivalovi. Jsou to obraty sezóny květen→červen a září→listopad.
2. **Rizikové měsíce jsou jednosměrně prodejní: květen (−43k/den @180), říjen (−20k/den), březen podle roku.** V simulačním kalendáři to je @60: říjen 2025, březen až květen 2026, říjen 2026. @180: březen až květen 2027, říjen 2027, březen až květen 2028, říjen 2028. Právě tady se má projevit sezónní prior z `sf-season-prior`, který posouvá úroveň Ŝ k prodeji v jaru a říjnu. Na P(1.) má největší dopad (L 0,75 → 0,97 s placeholderem), takže gate má prioritu. Bez gate PASS nenasazovat.
3. **Fázi 60 MW (480 dní) použít jako měřák adaptace rivalů.** Každých ~30 sim dní spočítat PnL/MW/den Mixstars a Els proti nám a proti predikci proxy z `fit_live.py` při 60 MW (`hist_proxy.py`, stejný měsíc). Signál: Mixstars > my o > 10 EUR/MW/den na 30denním okně mimo květen a říjen, nebo jeho corr s proxy klesne pod 0,5. Znamená to, že se adaptovali (limitní ceny, sizing) a P(1.) < 50 %. Pak má smysl přidat agresivitu na 180, ne dřív.

Výhrady: proxy je 1 market order na hodinu, skuteční rivalové mohou při 180 MW použít limity nebo menší objem, a pak by měli lepší výsledky než proxy. Rodina d používá naše Ŝ jako zástupný fundament, takže je s námi korelovaná víc než ve skutečnosti (corr live 0,66). Měsíce leden až červen má historie jen z jednoho roku (2024). Placeholder sezónního prioru není ověřený.
