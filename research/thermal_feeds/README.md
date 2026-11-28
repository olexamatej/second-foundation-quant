# thermal_feeds: hypotéza G — thermal + revize běhů v živém Ŝ (2026-11-28)

**Verdikt: KILL re-weightingu (thermal ×1,5, solar_rev off, wind_rev ×1,5, combo). HOLD `returning_outage ×1,5`. Žádný BUG.**
Složky nechat tak, jak jsou: thermal na historii nese hodně (vypnutí stojí −8,6k €/den @180 MW, t −4,0). Žádný upweight ale
nesplní t ≥ 2 out-of-sample a live 2025 je u thermal ×1,5 záporný. Nic se nenasazuje a diff s flagem se nenavrhuje.

## (a) Živá cesta feedů: funguje
Cesta: `bot/run.py:214` `fetch_feeds` (forecasty pro D a notices pro D−1..D+1) → `brief["_forecasts"/"_notices"]` (`run.py:217`, oba feedy, nebo žádný)
→ `strategy.py` → `strategy_v2rs` → `strategy_v2rb.decide` → `strategy_v2r.predict` → `strategy_v2.day_frame` (`strategy_v2.py:52-59`)
→ `features.gate_inputs` + `_v2_core.extras_from_feeds` → `extras` = všechny EXTRA_COLS konečné (`strategy_v2r.py:38`) → `_v2_core.fitted(..., extras=True)`.

| kontrola | výsledek |
|---|---|
| Historie: živé řádky feedů rekonstruované z parquetu (22 dní 2024, 17 s returning_outage > 0) protažené živou cestou vs `gate_frame` | max \|Δ\| = **0,000000** u solar/wind/load_rev i returning_outage_mw |
| Živé feedy z cache (`runs/diag_d`, 01-24..26) | extras=True, returning_outage 0,4–1,9 GW; Ŝ s feedy vs bez: střední \|Δ\| 5,5–9,0 €/MWh, 3–10 překlopení strany ze 24 |
| bot.jsonl (143 kol) | feedy přítomné ve **všech** kolech od 2025-01-29: forecasty vždy 3456 řádků (= 24 h × 4 čtvrthodiny × 4 provideri × 3 technologie × 3 běhy l17/l9/l1), notices 2–18; žádná chyba `feeds`. 32 kol bez feedů = 01-01..01-28 (v0/v2 před nasazením feedů) |
| Rekonstrukce Ŝ_v2r živou cestou z `cache_feeds` vs Ŝ, které bot zalogoval živě (`v2rb_shat.jsonl`) | n = 1416 h, max \|Δ\| = **0,000**. Živý bot tedy opravdu použil model s extras, ne fallback bez feedů |

Tiché fallbacky. Nejsou to bugy, ale je dobré o nich vědět:
- `features.py:233-234`: `notices = []` dá `returning_outage_mw = 0` a extras zůstanou True, takže to vypadá jako „žádné výpadky“.
  Výpadek samotného volání notices k tomu nevede, protože run.py:214-217 bere oba feedy, nebo žádný. Stane se to jen při
  legitimně prázdné odpovědi.
- `features.py:227`: když chybí běh l9, ffill vezme l17, takže `*_rev` se tiše počítá vůči l17 (load_rev 99 → 166 MW).
  Živě se to nikdy nestalo, vždy přišlo 3456 řádků.
- Když chybí forecasty, použije se model bez extras. Zaloguje se to do `row.error` (`run.py:219-222`), takže to tiché není.
- Okrajový případ: server filtruje notices podle oknem dotčených událostí. Pokud by poslední verze události okno opustila
  a starší do něj patřila, vzala by se starší verze. Na datech jsem to nepozoroval.

## (b) Prediktivita po kvartálech (walk-forward rozklad Ŝ, `components.py`)
Složka p_* = příspěvek do Ŝ v €/MWh (měsíční refit `_v2_core.fitted(cutoff = začátek měsíce)`, ×slope finálního ridge).
Sklon `resid ~ složka` > 0 znamená, že je složka podvážená (resid = spread − Ŝ_v2rs).

| období | corr(ro, ΔT) | ΔT mean MW | spread \| ro>2GW | sklon thermal | sklon ro | sklon solar_rev | sklon wind_rev |
|---|---|---|---|---|---|---|---|
| 2023Q3 | −0,37 | −890 | +12,5 | +0,56 | +2,24 | −0,41 | −0,03 |
| 2023Q4 | −0,37 | −644 | +35,3 | +0,11 | +0,77 | −0,05 | +0,39 |
| 2024Q1 | −0,22 | −725 | +4,3 | +0,47 | +0,68 | +0,52 | +0,01 |
| 2024Q2 | −0,44 | −735 | −4,2 | −0,08 | −0,04 | −0,22 | −0,82 |
| 2024Q3 | −0,18 | −729 | +15,5 | −0,19 | +0,27 | −0,45 | +0,10 |
| 2024Q4 | −0,46 | −676 | +77,9 | +2,12 | +3,11 | +1,70 | +0,31 |
| posl. 90 d 2024 | −0,48 | −676 | +79,6 (n=68) | +1,84 | +2,81 | +1,42 | +0,44 |
| **live 2025-01-01..05-12** (132 d) | **−0,32** | **−729** | **−8,5** (n=160) | **−0,31** | **−0,15** | **−1,05** | **−0,65** |

- Rozdíl −727 MW mezi skutečnou a ohlášenou dostupností je živě beze změny (−729 MW) a returning_outage ho stále predikuje (corr −0,32).
- Kanál ΔT → spread je ale živě slabší. Hodiny s returning_outage > 2 GW mají spread −8,5 €/MWh, ne historických +15.
  Všechny sklony vycházejí záporně, tj. model je živě spíš převáhovaný. Na historii se znaménka střídají: na konci 2024
  vyšly kladné sklony, v Q2/Q3 2024 záporné.
- „solar_rev za posledních 90 dní záporné“ z discovery.md v modelu v2 neplatí: v posledních 90 dnech 2024 je sklon +1,42.

## (c) Re-weighting: PnL delta vs baseline
Baseline Ŝ = nahrané walk-forward Ŝ v2rb + geometry solar adj (= živé v2rb/v2rs). Ŝ varianty = baseline + ΔŜ.
Self-impact realised 0,028 €/MWh/MW. Historie: engine `solar180/hist.py` (re-clear DA křivek zero-team), 550 dní
2023-07..2024-12. Live: replay ve stylu `sizing/live_replay.py` nad živými DA/realised s odečteným vlastním impaktem
(DA +0,0087·net), 131 dní 2025-01..05-12. 10 orderů na stranu. **Variant: 8** (thermal ×1,5; thermal_dev ×1,5 = odečtený
klouzavý 30d průměr; thermal off; ro ×1,5; ro off; solar_rev off; wind_rev ×1,5; combo = thermal_dev ×1,5 + solar_rev off + wind_rev ×1,5)
× 2 knihy × 2 velikosti.

v2rs, €/den (t). Hold-out = posledních 30 % dní.

| varianta | hist 180 | % dní + | hold-out 180 | posl. 90 d 180 | hist 60 | **live 180** | live 60 | live hold-out 180 |
|---|---|---|---|---|---|---|---|---|
| thermal ×1,5 | +773 (0,62) | 50 % | +1205 (0,63) | +411 (0,19) | +463 (0,98) | **−2923 (−1,38)** | −1211 (−1,67) | −966 (−0,18) |
| thermal_dev ×1,5 | +587 (1,16) | 49 % | +143 (0,21) | +1063 (1,27) | +316 (1,57) | −596 (−0,68) | −72 (−0,21) | −438 (−0,19) |
| thermal off | −8642 (−3,99) | 41 % | −10016 (−2,75) | −9783 (−1,94) | −2786 (−3,64) | +897 (0,23) | +558 (0,40) | −2795 (−0,35) |
| ro ×1,5 | +647 (1,44) | 49 % | +974 (1,32) | +2161 (2,48) | +208 (1,22) | +1214 (1,06) | +444 (0,94) | +659 (0,21) |
| ro off | −2088 (−2,57) | 44 % | −2803 (−1,88) | −5426 (−2,72) | −745 (−2,44) | −3422 (−1,73) | −1296 (−1,63) | −2468 (−0,51) |
| solar_rev off | −2647 (−1,85) | 44 % | −1085 (−0,49) | −1805 (−0,81) | −994 (−1,85) | +830 (0,31) | +192 (0,21) | −2291 (−0,35) |
| wind_rev ×1,5 | +415 (0,82) | 46 % | +545 (0,48) | +2044 (1,34) | +119 (0,58) | −870 (−0,86) | −258 (−0,57) | +1351 (0,84) |
| combo | −1673 (−1,07) | 47 % | −1410 (−0,54) | +719 (0,29) | −514 (−0,88) | −17 (−0,01) | −258 (−0,29) | −2036 (−0,30) |

Baseline v2rs: historie 31,0k / 14,7k €/den @180/60 MW, live 29,0k / 13,8k. U v2rb vychází stejný obraz; kvartály a v2rb
jsou v `out/summary.csv` a `out/live_summary.csv`.
Kvartály v2rs @180 pro thermal ×1,5: +4,2k / +0,3k / +2,2k / −2,1k / −1,5k / +1,5k. Znaménko se střídá a výsledek drží hlavně 2023Q3.

Závěry:
- **thermal ×1,5: KILL.** Historicky t 0,62, živě −2,9k €/den. Je to hlavně posun úrovně (+3,8 €/MWh), který drift EWMA
  stejně dorovnává. Verze s odečteným průměrem (thermal_dev) vychází historicky t 1,16, živě záporně.
- **solar_rev off: KILL.** Historicky −2,6k €/den (t −1,85). Živé +0,8k (t 0,31) je šum a na hold-outu je výsledek záporný.
- **wind_rev ×1,5: KILL.** t < 1 všude a živě záporné.
- **ro ×1,5: HOLD.** Je to jediná varianta kladná ve všech třech testech (hist +647 t 1,44, posl. 90 d t 2,48, live +1,2k t 1,06),
  jenže t ≥ 2 vychází jen na vybraném 90d okně. Hold-out má t 0,21–1,32. Laťka pro SHIP tedy splněná není.
  Výhrada: ro_off je živě −3,4k (t −1,73), takže returning_outage živě funguje, i když spread při ro > 2 GW je záporný.
- Thermal/ro složky z modelu neodstraňovat. Na historii jsou to nejsilnější ablace v celé sadě.

Omezení: ΔŜ drží lag-1 overlay a drift EWMA fixní (ty by se na posun úrovně adaptovaly). Historický rozklad používá
měsíční refit místo refitu na každou gate. Multiplikátory přišly z discovery.md, takže v nich je mírný in-sample prvek.
Live settlement je lineární replay, ne re-clear křivek.

## Reprodukce
```
.venv/bin/python research/thermal_feeds/audit_feeds.py      # (a) -> out/audit.txt
.venv/bin/python research/thermal_feeds/components.py       # walk-forward pieces -> out/components.parquet
nice -n 19 .venv/bin/python research/thermal_feeds/evaluate.py   # (b)+(c) historie -> out/summary.csv, predictive.csv, daily_*.csv
nice -n 19 .venv/bin/python research/thermal_feeds/live.py       # live 2025 -> out/live_summary.csv (potřebuje cache_feeds + /tmp/sfx/snap)
```
Cache soubory (`research/scripts/live_impact/cache*`) se necommitují.
