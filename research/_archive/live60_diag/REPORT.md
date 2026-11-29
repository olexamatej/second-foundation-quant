# Live 60 MW: proč ~0.6–4k €/d vs lídři 7–10k €/d

Data: 51 kompletních 60 MW dní 2025-07-31..2025-09-19 (VM logy read-only + dashboard GET, bez klíče).
Reprodukce: `bash research/live60_diag/fetch.sh && uv run python -I research/live60_diag/diag.py --self-check` → **PASS**
(262 dní, per-day rozklad = `published_pnl_eur` ±0.01 €, 60 MW Σ 31,263.64 = dashboard).

## Závěr

Gap je **skill Ŝ (hlavně směr celého dne) + režim + šum**. Sizing ani exekuce to nejsou. Jediný nasazený
overlay se škodlivým vlivem je wind-level a ten je od 00:25 CET vypnutý (6a4961d, živě `v2rs-kguard-nosolar-thermal-nuc`).
**Doporučení před 03:30: nic dalšího neměnit.** Tilt ani |Ŝ| práh nenasazovat (jen hindsight, bez archive gate).

## Ověřeno (čísla ze skriptů)

| | 60 MW (51 d) | 20 MW ×3 (od 06-01) |
|---|---|---|
| PnL/d | 613, t 0.11, boot95 (−9.7k, 11.3k) | 8,511, t 1.55 |
| hit hodin | 0.464 | 0.558 |
| corr(Ŝ, s) uvnitř hodin | 0.007 | 0.183 |
| day-sign hit | 0.49 | 0.55 |
| MWh/d | 1,108 | 1,049 |
| fill buy/sell | 0.75/0.78 | 0.68/0.72 |
| nevyplněné CF (market místo limitu) | −971/d (limity ušetřily) | −197/d |

- 60 MW − 3×20 MW: −7.9k/d, Welch t −1.03 → **není signifikantní**.
- Sizing: objem a fill odpovídají 20 MW×3. Ladder saturuje při |Ŝ| ≈ 2.3, takže sizing je binární v obou režimech. **Sizing není příčina.**
- Lídři, párový rozdíl (my − tým): aLLMonds −9.3k/d (t −1.57), gex −6.5k (t −1.33), Els −4.2k (t −0.96). Nic nepřekročí |t| 2.
- Skill klesal v čase podle labelu (pnl×60/cap): v2rs 16.7k/d (hit 0.61) → fuel 18.2k → +wind 7.5k (hit 0.52) → +thermal 3.8k (0.50) → −fuel 5.8k (0.43).
  Klesá i shape-corr uvnitř dne (0.19 → 0.03–0.07). Konstantní denní posun ji změnit nemůže, takže jde o pokles base modelu nebo režim, ne o overlaye.
- Ztráty jsou hlavně v noci (0–6 a 19–23 UTC, hit 0.31–0.46) a při |Ŝ| ≤ 10. Před červencem ale byl tentýž bucket kladný (+310/h), takže práh není robustní.
- Replay overlayů (`research/sizing/overlay_tilt.py` nad živým Ŝ store; reprodukce live corr 1.000, 612 vs 613 €/d), 51 d, 60 MW, Δ vs live:

| Varianta | Δ/d | t | drop-top5 |
|---|---|---|---|
| no_wind | **+2,268** | 1.55 | −344 |
| clean v2rs (bez wind i thermal) | +1,902 | 1.25 | −750 |
| no_thermal | +11 | 1.00 | — |
| drift k 1.0 | +891 | 1.10 | — |
| tilt +10 (hindsight) | +4,776 | 1.59 | — |

  Na 180 MW je no_wind +5.1k/d (t 1.38).
- Wind-level overlay: mean −1.2 €/MWh, záporný na 65 % dní, corr(wind, denní reziduum) **−0.39** → živě je anti-informativní. Archive gate dal −261/d (t −1.59). **Vypnutí bylo správně.**
- Thermal-nuc: aktivní jen 3 dny z 51, vliv ≈ 0.
- Fuel-trailing, exact-input CF (`fuel_cf.py`, fill rule reprodukuje 2556/2556 live fillů): −144/d (t −0.25) na 29 dnech → vypnutí neutrální.
- Lídři hrají denní směr. Implied MW škálováno na 60 MW:
  - 20 MW duben–červen: průměrný spread −10.5 €/MWh. aLLMonds −40 MW, day-sign hit 0.77; gex −45 MW, 0.71; Els −42 MW, 0.71.
  - 60 MW srpen: spread +7.9. aLLMonds +17 MW, hit 0.68; gex +30 MW, 0.58; Els +25 MW, 0.63.

  Nejsou tedy strukturálně long. Trefují směr dne (~0.7), my 0.47–0.49.

## Odhad / neověřeno

- Vlastní DA impact ≈ 470 €/d (z K_DA ≈ 0.0078). Je to malá část gapu.
- Plný gate-legální replay variant nešel udělat: briefy a feedy 60 MW dní vyžadují klíč k hernímu API (zakázáno) a dashboard replay joby overlaye nespouštějí. Místo toho jsem použil inverzi Ŝ z živých limitů (overlay_tilt). Je přesná pro posuny Ŝ, ne pro změny features.
- Tilt/práh +5–8k/d je čistý hindsight v měsíci s kladným spreadem. Gap k lídrům je tedy hlavně predikce úrovně a směru dne. Silnější drift (k 1.0) je jen +0.9k (t 1.1). Kandidát na později: day-level model s archive gate, ne před 03:30.
