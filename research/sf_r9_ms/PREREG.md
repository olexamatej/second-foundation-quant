# sf_r9_ms: meta-sizing 0.5× na dny, kdy se pravděpodobně pleteme ve směru (PRE-REGISTRACE)

Napsáno 2026-11-29 před spočítáním jakéhokoli PnL čísla pro M1/M2. Zdroj: research/dayside_SYNTHESIS.md, „Další testy“ bod 1.
Read-only výzkum: žádné API, nic v bot/, žádná služba sf-*, žádné ordery.

## Book (base)
Aktuální live konfigurace v2rs-kguard-nosolar-thermal-nuc-h13-nonight: v2rs ladder s H13 (WEAK_S 13), QMAX 60 MW,
10 orderů na stranu, obchodní hodiny 06–23 UTC (noc vypnutá). Ŝ'_h = Panel.S (Ŝ_v2r + drift + thermal), stejně jako
research/dayside_commit/run.py (gate legalita zkontrolovaná `sh.masked` a assertem).
**HB14 zahrnuto v live re-clear**: limity jsou cenované od D̂ + b_h, kde b_h = průměr DA − D̂ hodiny h UTC za posledních
14 dní (`bot.strategy_v2rd.hour_bias`, kauzalita t + 1 h ≤ gate, min 3 body, jinak globální 7denní bias). V history
proxy (pevná cena, bez limitů) HB14 aplikovat nejde, takže tam je vynechané.

## Pravidla (fixní, nic se neladí)
Na úrovni dne D (všechny vstupy jsou známé v gate D−1 12:00 UTC):
- shm_D = průměr Ŝ'_h přes h ∈ 06..23 z vlastního booku (live: Panel.S; history: hist_shat s_hat).
- **M1**: scale = 0.5, pokud sign(shm) ≠ sign(nlr), jinak 1. nlr = revize konsenzu net-loadu (load − wind − solar,
  průměr 06–23) gate vintage − nejranější vintage (D−2 19:00 → D−1 11:00), z research/dayside_direction/build.py
  (`feats_for`). Live nlr se přepočítá stejnou funkcí `live_rows()` i po 2026-07-16. Chybí-li nlr nebo je nlr = 0 → scale 1.
- **M2**: scale = 0.5, pokud |shm_D| < terciál (33.3% kvantil) |shm| z předchozích 90 dní (jen dny < D, min 30 dní)
  A ZÁROVEŇ sign(shm) ≠ sign(Lhat), jinak 1. Lhat = walk-forward ridge implikované strany leaderů
  (data/dayside_leaders/pred_live.parquet, živě 2025-06-13..2026-07-16); history = zmrazený live model aplikovaný na
  history featury (pred_hist.parquet; nefituje se na history y). Chybí-li Lhat nebo terciál → scale 1.
  Terciál se počítá zvlášť v každém období (history / live) z dnů, které v daném období mají shm.
- Škálování: na dnech se scale 0.5 se každé tranši ladderu vynásobí objem 0.5 (ceny limitů beze změny), tj.
  q = min(60, |Ŝ|/(2·0.0195)) × scale. Žádný jiný faktor ani práh se nezkouší.

## Vyhodnocení
- **Live re-clear** 2025-03-01..2026-08-17 (poslední den s gate featurami na disku), metoda research/sf_mayjun/cf.py:
  naše live ordery odebrané z vydaných křivek (2026 z live order logu, 2025 krejzac net jako cenově necitlivý order),
  book přidaný, realised = settle + K·net_live − K·net_var. Re-clear při 60 MW pro všechny dny. Headline K 0.0195,
  0.0087 / 0.028 reportované.
- **History proxy** 2023-07-01..2024-12-31: research/overlay/hist_shat.parquet, q = clip(Ŝ/2K, ±60) × scale,
  pnl_h = q·(spread − K·q), K 0.0195, hodiny 06–23.
- Párový denní Δ = arm − base (€/den): průměr, t, ex-top-5 (průměr bez 5 nejlepších dnů Δ), měsíce +/−, t první/druhé
  kalendářní poloviny, počet dní se scale 0.5. Live navíc po érách: 20 MW (skutečný cap 20) / 60 MW (skutečný cap 60).

## Tiery (headline K 0.0195)
- **A**: t_hist ≥ 2 A live Δ ≥ 0 A live ex-top-5 > 0.
- **B** (malá úprava): Stouffer z = (t_hist + t_live)/√2 ≥ 2, přičemž znaménko Δ je stejné (kladné) v history i live.
- **L**: obě live poloviny t ≥ 2 A live ex-top-5 > 0.
- PASS = A nebo B; SHADOW = jen L; jinak **KILL**. Dvě ramena → pass flagnu, pokud by nepřežil Bonferroni ×2 (t/z ≥ 2.24).
- Známé riziko: C3 (tlumení) škodilo. Když pravidlo padne těsně, navrhnu nejvýš jednoho kandidáta na opravu, neladím ho.
- Pass je jen doporučení. Nic nejde live bez výslovného OK uživatele.
