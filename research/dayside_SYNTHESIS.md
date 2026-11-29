# Dayside: syntéza 5 studií denní vrstvy směru/commitu

Zdroje (commity): leaders `db8e918`, direction `444a2f3`, bias `ab72392`, commit `b774166`, trendday `c6a7720`.
Žádná API volání, nic live se neměnilo. Pravidla: Tier A (t_hist>=2, live ne horší, ex-top-5>0), Tier B (stejné znaménko hist i live, z=(t_hist+t_live)/sqrt2>=2, žádná polovina s t<-1), cap 60 MW, rozhodnutí v gate D-1 12:00.

## Verdikt

**Žádný kandidát neprošel Tierem A ani B. Všech 20 reportovaných kandidátů (3+4+6+3+4) je KILL.** Nenavrhuji žádnou live změnu.

## Co vysvětluje edge top-3 na trend dnech

1. **Jde o skill na konkrétní dny, ne o fixní bias.** Live 60 MW (342 d): průměrná implikovaná strana je EQF -0.05, opice +0.02, Gaians -0.03. Část PnL z trailing 60d biasu je +122k / +36k / -53k, denně specifická část +1728k / +1849k / +1557k. Konstantní tilt nefunguje v žádném směru: static short -2 vychází hist -380 €/d (t -2.01), live -210 €/d (t -1.09), z -2.19. Long +1 má z 0.73. Ve (spread − Ŝ) není žádný úrovňový reziduál, který by držel znaménko napříč roky (2023 +1.10, 2024 +0.24, 2025 −1.51, 2026 −0.76 €/MWh, vše |t|<0.7).
2. **Mezera je v přesnosti denního směru, ne v rušení hodin.** Na one-sided dnech se strana leaderů trefí s hit rate 0.62 / 0.55 / 0.61 (t 2.4 / 1.3 / 2.8), naše jen 0.48 (t 0.5). Na trend dnech při 60 MW sedí sign(Ŝ) se směrem dne v 0.499 hodin. Hodiny proti směru dne (9.3 h/den) stojí -21.5k €/den a oracle capture je 4.5 %. Rušení hodin problém není. Mixed Ŝ (share<2/3) máme jen na 19 % live dní a 91 % obchodních hodin už je na capu 60 MW. Minoritní hodiny fungují jako hedge: na 119 one-sided dnech se špatným denním průměrem (44 % one-sided dní) vydělají +7369 €/d (hit 0.92), zatímco base tam ztrácí -28995 €/d.
3. **Část jejich směru je predikovatelná z našich gate featur, ale skoro celá je to náš vlastní průměr Ŝ.** Walk-forward ridge dává OOS corr(Lhat, L) +0.64 (t 14.4), ale corr(Lhat, y) jen +0.13 (t 2.3). Když se kontroluje průměr Ŝ, b_Lhat má t +0.82 live a +3.88 hist. Attribuce při 60 MW: L*fb leaderů je 1898k, predikovatelná část 1170k, **nevysvětlený zbytek 728k**, náš výsledek 1011k. Tento zbytek je informace nebo timing, které v gate featurách na disku nemáme.
4. **Klíčový mechanismus: denní úroveň Ŝ predikuje den na historii, na live už mnohem méně.** Slope y na průměr Ŝ je 0.94 hist a 0.33 live. Univariate corr(shm, y) je +0.33 hist a +0.18 live. Fitnutý koeficient shm vychází live +4.2 vs hist +10.8, nlr (revize forecastu) live +3.6 vs hist +0.7. Autokorelace denního reziduálu den-na-den je +0.26 hist a -0.06 live. Odtud plyne opakující se vzor znamének:
   - hist +, live −: leader copy (t 2.20 / -0.98), em010 (t 3.96 / -3.20), dda (t 1.43 / -0.19), retout
   - hist −, live +: direction overlay (t -0.33 / 2.74), commit replace (t -4.01 / 2.41), C1/C2, wind revision (t -1.35 / 2.62)

   Mezi režimy jde o zlom (hodinový blok 06–08: hist +3.6 / +2.3, live −5.8 / −12.3 €/MWh), ne o stabilní signál.
5. **Směr trend dne se rozhoduje až v den dodávky.** Znaménko kumulovaného spreadu v hodině h0 se shoduje se dnem v 0.79–0.82, do h9 v 0.94–0.95. V gate trefí sign(m010) jen 0.60 hist / 0.54 live. Trend vs. ne-trend nejde v gate identifikovat (AUC 0.492 hist, 0.546 live). Směr nad rámec průměru Ŝ přidává ≤0.01 AUC (hist 0.634 vs 0.624, live60 0.553 vs 0.557). Trend dny jsou hlavně větrné: vítr dominuje 58 % live trend dní a znaménko větrné komponenty sedí se směrem v 87 %.

**Shrnutí:** leaders vyhrávají tím, že na trend dnech častěji správně odhadnou denní směr. Asi 62 % toho (1170k/1898k) jde replikovat z gate featur, ale to už vesměs obsahuje náš Ŝ, jehož denní úroveň na live ztratila kalibraci (slope 0.33). Zbylých 728k z dat na disku nevysvětlíme. Nejpravděpodobněji jde o lepší denní předpověď větru nebo net-loadu, případně o zdroj, který nemáme.

## Kandidáti, kteří přežili

Žádný. Nejblíž se dostaly (vše KILL):

| kandidát | t_hist | t_live | live Δ €/d | ex-top-5 live | proč KILL |
|---|---|---|---|---|---|
| direction overlay_full w0.5 | -0.33 | +2.74 | +1607 | +656 | opačná znaménka; celý live zisk pochází z 20 MW éry (+4265, t 3.1); v 60 MW éře +116 (t 0.24), ex5 -78k |
| leader copy c=20 | +2.20 | -0.98 (re-clear) | -898 | -1554 | opačná znaménka, z 0.86; live proxy -1332 (t -1.33), 2. polovina t -2.28 |
| leader copy c=10 | +2.34 | -1.12 | -633 | -1064 | opačná znaménka |
| commit replace | -4.01 | +2.41 | +2707 | +1051 | opačná znaménka; v 60 MW éře +1655 (t 1.27); denní corr s naším bookem 0.74–0.83 |
| C1 zero-minority | -1.36 | +0.89 | +117 | -24 | opačná znaménka, months hist +5/-13 |

## Mrtvé (nepřetestovávat)

- **leaders:** copy tilt c=20 / c=10; leader-free yfree20 (hist +463 t 0.84, live -509 t -0.38, ex5 -1907).
- **direction:** overlay_full w0.5 / w1.0 (hist -336 t -0.56, live +2068 t 2.15); overlay_new w0.5 (hist -527 t -1.32, live +1859 t 3.40); overlay_naive_meanS w0.5 (t -0.56 / 3.01); commit_book_replace. Pre-registrovaná signálová brána neprošla: hist Δcorr (full − naive) = -0.016.
- **bias:** B0const (z -1.32), B1dhat3 (z -1.35), B2nl3 (z -1.80, live polovina t -2.49), B3hour4 (z -1.67), B4short2 (z -2.19, škodí ve všech 4 letech), posthoc long +1/+2/+3 (z 0.73/0.44/0.38).
- **commit:** C1 (live +117 t 0.89 / hist -177 t -1.36), C2 (live +241 t 0.83 / hist -474 t -1.70), C3 shrink a=0.5 (live -544 t -1.46 / hist -998 t -1.99).
- **trendday:** trend/direction klasifikátor (signálová brána neprošla, PnL se nepočítalo); em010 day tilt (flip znaménka, live efekt je artefakt lag1 overlay: corr vůči Ŝ_v2 je +0.003); dda overlay (hist +492 t 1.43, live -75 t -0.19, live60 -164 t -0.31, z 0.88); wind revision / retout tilt (flip znaménka).
- Dříve zabité zůstávají mrtvé: trailing persistence gate, load-solar-anom z-tilt, f20, provider skill-tilt, online refit, SF_V2RB_SOLAR.
- **Odvozené pravidlo:** jakákoli denní tilt/commit vrstva postavená na shm nebo jeho lineárních příbuzných padne na zlomu režimu (slope 0.94 → 0.33). Další varianty tohoto typu nezkoušet.

## Další testy (seřazeno podle očekávané hodnoty)

1. **Meta-sizing na dny, kdy se pleteme ve směru** (cíl: ztráta -28995 €/d na 119 live dnech se špatným průměrem; to je zdroj našich drawdownů, které leaders nemají). Návrh pre-registrace: snížit book na dnech, kdy sign(shm) nesouhlasí se sign(nlr), tedy s revizí net-loadu D-2 19:00 → D-1 11:00. Případně druhá varianta: |shm| pod terciálem a nesouhlas s Lhat. Faktor škálování je fixní (0.5), nic se nefituje na live. Testovat hist proxy 2023-07..2024-12 a live re-clear 2025-03..2026-07 s K 0.0195, report podle éry 20/60 MW. Riziko: disp nepredikuje |y| (+0.034 / -0.037) a C3 ukázalo, že tlumení škodí. Proto rozhoduje jen pravidlo nesouhlasu, žádné ladění prahu.
2. **Diagnóza, proč na live klesl denní slope Ŝ (0.94 → 0.33), po komponentách.** Jde o read-only diagnostiku, ne PnL tvrzení. Regresovat realizované denní komponenty spreadu z krejzac (wind/solar/load/thermal/residual) na odpovídající gate vstupy Ŝ, zvlášť pro 20 MW a 60 MW éru. Stejně rozložit leaderův zbytek 728k (L − Lhat) podle dominant_driver. Pokud se zlom soustředí do větru (vítr je 58 % trend dní), opravu dělat u zdroje, tedy v kalibraci denní úrovně větrného členu Ŝ, a pak ji testovat na obou režimech. Je to levné a určí, kam míří jakákoli další oprava.
3. **(Nízká EV) Walk-forward kalibrace denní úrovně Ŝ.** Ŝ = Ŝ_den·β_t + (Ŝ − Ŝ_den), kde β_t se odhaduje na 365d okně končícím D-2 s clipem [0.3, 1.2]. Spustit jen tehdy, když bod 2 ukáže plynulý, ne skokový posun. Pozor na pravidlo no-recent-window-flips: β se musí odhadovat mechanicky walk-forward a hodnotit na hist i live. Na hist se čeká β≈1, takže Tier B (stejné znaménko) je nepravděpodobný.
