# solar180: geometry solar (c4962e2) ON vs OFF at 60/180 MW

**Verdikt: NECHAT solar (malé riziko).** Kritérium bylo: ON−OFF při 180 MW kladné a t ≥ 1 → nechat. v2rs @180 MW vyšlo +630k / 550 dní (+1 145 €/den), párový t 1,04. To je jen těsně nad prahem revertu (t < 1): 90 d ≈ 0 (t 0,00), 30 d −18k (t −0,22).

Metoda: `adj.py` dopočítá walk-forward `solar_geometry.spread_adjustment` pro každý produkt. Je to stejný výpočet jako
`v2r.predict(physical_solar=True)`: cutoff = min(gate, t_end) a extras podle dne. `hist.py` pak settluje
nahrané v2rb predikce (runs/research/sizing/v2rb/rec_*.parquet) enginem z research/aggr/h1_hist: DA křivky přes re-clear,
realised −0,0195·net, 10 orderů/stranu. ON přičte Ŝ += adj, OFF bere nahrané Ŝ. **Kontrola: OFF se do eura shoduje s h1_hist**
(v2rs 18 844 089 / 8 156 609, v2rb 19 136 392 / 8 185 943 @180/60). Historie je celých 550 dní (2023-07-01..2024-12-31). Soubory v bot/ nejsou změněné
a stavové soubory jdou do /tmp.

| strategie | MW | ON | OFF | ON−OFF | t | 90 d Δ (t) | 30 d Δ (t) | nejhorší den Δ |
|---|---|---|---|---|---|---|---|---|
| **v2rs** | **180** | 19,47M | 18,84M | **+630k** | **1,04** | +0,5k (0,00) | −18k (−0,22) | 2024-10-01 −197k |
| v2rs | 60 | 8,38M | 8,16M | +219k | 0,96 | −7k (−0,09) | −6k (−0,14) | 2024-05-06 −78k |
| v2rb | 180 | 19,65M | 19,14M | +511k | 0,99 | +43k (0,25) | +1k (0,01) | 2024-10-01 −197k |
| v2rb | 60 | 8,39M | 8,19M | +203k | 1,06 | +1k (0,01) | −4k (−0,10) | 2024-10-01 −54k |

- v2rs @180 rozpad po hodinách: 09–15 UTC +305k (t 0,65), ostatní hodiny +325k (t 1,30). Korekce působí i mimo solární okno,
  protože adj je nenulové i v okrajových hodinách. Strana se otočí v 11 % hodin 09–15 a v 6 % ostatních.
- Po měsících (v2rs @180) se znaménko střídá: + 2023-07 (+226k), 2024-06/07/09/11 (+324k/+271k/+186k/+204k); − 2023-11 (−155k),
  2024-01 (−181k), 2024-05 (−255k), **2024-10 (−408k)**. Celkem 11 kladných a 7 záporných měsíců, plné tabulky jsou v summary.md.
- Bez 5 dní s největším |Δ|: v2rs @180 +485k (t 1,04), takže výsledek nedělá pár dní. U v2rb @180 zbude jen +173k (t 0,44).
- Live replay není udělaný: v runs/live/diag je jen brief posledního kola, briefy živých dní archivované nejsou, takže adj pro live dny spočítat nejde.
  Zůstává jen harness gate @20 MW (live +188 €/den, t 0,54).
- Výhrada: hranice tréninku geometrie GEOMETRY_TRAIN_END = 2024-01-01 je pevná a zvolená s vědomím dat. Fit je walk-forward (min(konec, cutoff)),
  ale volba té hranice je mírný in-sample prvek.

Spuštění: `nice -n 19 .venv/bin/python research/solar180/adj.py 0 1 && nice -n 19 .venv/bin/python research/solar180/hist.py && .venv/bin/python research/solar180/summarize.py`
