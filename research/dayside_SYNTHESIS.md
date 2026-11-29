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

## Round 2 (diag `cc42e28`, size `4567d57`)

Žádná API volání a nic live se neměnilo. Rámec je stejný (gate D-1 12:00, Tier A/B, report podle éry 20/60 MW).

### Diagnóza: proč klesl denní slope Ŝ (research/dayside2_diag)

- **Viníkem není vítr, ale nefundamentální reziduál** R_res = spread − c·e (rozklad zmrazenou strukturní mapou, krejzac spread_components jsou přesně tento rozklad). Slope y|shm (denní průměry 06–23) je hist 0.850, live20 0.563, live60 0.381. Příspěvky cov(R_k,shm)/var(shm) pro hist → live20 → live60:

  | složka | hist | live20 | live60 |
  |---|---|---|---|
  | wind | 0.51 | 0.30 | 0.42 |
  | solar | 0.09 | 0.22 | 0.39 |
  | load | 0.15 | 0.19 | 0.16 |
  | thermal | 0.03 | 0.01 | 0.06 |
  | residual | +0.08 | −0.16 | **−0.66** |

  Samotný residual udělá −0.73 z celkového poklesu −0.47, solar část vrací (+0.31). Předpovědi větru, solaru a loadu jsou na live kalibrované stejně dobře nebo lépe (slope R_k|c_k·ê_k: wind 0.71 → 1.48/1.16, solar 0.61 → 0.94/1.33, load 0.52 → 1.01/1.34). **Rekalibrace větrného členu u zdroje proto nepomůže.**
- **Je to skok, ne plynulý drift.** R_res|shm se láme 2025-07-26 (sup-F 214, slope −0.01 → −0.65), tedy přesně při přepnutí capu 20 → 60 MW. Menší skok je na přechodu archiv → live (2025-01). Uvnitř 60 MW éry žádný zlom není (sup-F 1.3) a rolling-120 drží −0.55 (sd 0.13).
- **Velikost poklesu škáluje s capem:** −0.24 při 20 MW vs −0.73 při 60 MW, poměr 0.32 ≈ 20/60. Náš vlastní book z toho vysvětlí jen −0.01 / −0.04. Sedí to na impact celého pole, ale důkaz to je jen nepřímý, protože přímé crowd testy zůstávají null.
- **Strana Ŝ:** strukturní členy drží (P_wind 0.214 → 0.220, P_solar 0.10 → 0.14). Perzistentní členy ztratily denní hodnotu: v1 rest +0.115 → −0.088, lag1 ov +0.177 → +0.049, drift +0.081 → −0.014. y|(rest+ov+drift) se láme 2025-07-02 (slope +0.95 → −0.34).
- **Leaders:** zbytek 728k (301 dní, 60 MW) leží ze 63 % na větrných dnech, které tvoří 49 % dní (456k, t 1.70). Podle hodinově většinového driveru je to 76 % (555k, t 2.04). Na větrných dnech nás porážejí o +817k z celkové mezery +887k. Vítr je tedy místo, kde vyhrávají, ale náš strukturní větrný člen kalibraci neztratil. Jejich výhoda je v informaci, kterou nemáme, ne v naší špatné kalibraci.
- Chybějící denní člen je zhruba −0.65·shm, objevil se skokem s capem, a S1 day-level shrink (sf_r8_dd) i C3 už jsou zabité. Diagnóza žádnou opravu neměřila a nemá žádného kandidáta.

### Meta-sizing (research/dayside2_size): KILL

| kandidát | t_hist | t_live | live Δ €/d | ex-top-5 live | verdikt |
|---|---|---|---|---|---|
| M1 nesouhlas sign(shm) vs sign(nlr) → 0.5× | −3.91 (−1318 €/d) | −0.58 | −250 | −692 | KILL, z −3.17, škodí v 2023H2 i 2024 |
| M2 \|shm\| pod terciálem a nesouhlas s leader-free ŷ → 0.5× | −2.62 (−372 €/d) | +0.56 | +98 | −159 | KILL, opačná znaménka, 60 MW +37 (t 0.19) |

Oba triggery skutečně najdou dny se špatným směrem (P(wrong|trig) +6 až +22 pp, M1 zachytí 47 % ze 119 live one-sided špatných dní). Base book ale na triggerovaných dnech dál vydělává (M1: hist +8110, live +2170 €/d), protože minoritní hodiny den hedgují. Polovina sizu proto v průměru ztrácí. Je to stejný mechanismus jako u C3 shrink. M1 na live one-sided dnech: +715k na špatných dnech, −708k na správných, netto ≈ 0. M2 nepoužívá Lhat, protože ten není leader-free a na historii má look-ahead. Místo něj bere leader-free ridge s 2denním embargem.

Výhrady: (1) evaluace běží na 60 MW v2rs ladder booku z round 1, ne na aktuálním botu (β=0.10 conviction sizing, cap 180, `3ae1c1e`). (2) Commit `6d5dfea` během běhu smazal část research archivů včetně sf_mayjun/cf.py, sf_shadow a overlay/hist_shat.parquet. cf.py jde obnovit z `a878ec9`.

### Kalibrace denní úrovně Ŝ (bod 3 z round 1): nespuštěno

Podle pre-registrované podmínky se měla spustit jen při plynulém posunu. Diagnóza ukázala skok (2025-07-26, při změně capu), uvnitř 60 MW éry je slope stabilní, a walk-forward β by tedy jen se zpožděním naučil konstantní shrink, který už je zabitý (S1, C3). Kandidát nevznikl, výsledek: SKIP.

### Adversariální ověření

Žádné neproběhlo (vd = [], vs = []), protože žádný kandidát nebyl promising. Ověřovat nebylo co.

### Doporučení

**Žádná live změna.** Žádný kandidát z round 2 neprošel Tierem A ani B. Celkem je 22 KILL (20 z round 1, M1, M2), kalibrace byla SKIP. lag1 zůstává ON.

Nově mrtvé (nepřetestovávat): M1, M2 a obecně **jakékoli zmenšování denního booku fixním faktorem podle signálu nesouhlasu o směru dne**, protože očekávané base PnL na těch dnech je stále kladné. Dále rekalibrace větrného členu Ŝ u zdroje (diagnóza ukázala, že vítr kalibraci neztratil) a walk-forward β kalibrace denní úrovně (posun je skok, ne drift).

### Jediný nejlepší další krok

**Read-only test, zda je pokles kauzálně vázaný na cap pole, s out-of-sample predikcí napříč érami. Až potom případně impact term.** Pre-registrace: koeficient κ pro R_res ≈ −κ·cap·shm odhadnout jen na 20 MW éře, extrapolovat na 60 MW a porovnat s pozorovanými −0.65/−0.73. Stejný test spustit na hodinovém R_res a podle |shm| kvantilů: pokud jde o impact pole, musí být nejsilnější tam, kde Ŝ tlačí celé pole stejným směrem. Teprve když predikce sedí, má smysl postavit cap-aware impact term a vyhodnotit ho re-clearem na aktuálním botu (β=0.10, cap 180), ne na round-1 booku. Upozornění: na historii nemá takový term variaci (jeden cap), takže Tier A (t_hist≥2) ani Tier B nejsou splnitelné tak, jak jsou napsané. Než se cokoli dostane k live, musí se předem dohodnout s uživatelem, jaká brána pro termy specifické pro režim platí. Bez jeho výslovného OK se nic live nemění.
