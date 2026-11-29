# lead180_reverse: reconstructing the r3 leaders' positions from day PnL

No game API calls, no SSH, nothing in bot/ was changed. Inputs: the krejzac mirror (team day PnL, 24 hourly spreads),
VM `rounds/r3/analysis` (gate forecasts; cached under `data/lead180_reverse/`, which git ignores), the history archive
and `data/live_forecasts` (gate forecasts for 2023-24 and 2025-01..2026-10-17), and our `shat_full.parquet` and
`shat_final.jsonl`. The VM `rounds/r2/analysis` call returned `disk I/O error`, so the r2 forecasts come from local
data and stop at 2026-10-17.

## Method

1. **PnL is exactly linear in the common spreads.** A full-buy team (nahé op(i)ce, 2027-02-11) equals the krejzac
   `full_buy` benchmark to 1e-9 EUR. So team PnL_d = Σ_h q_dh·s_dh exactly, and the impact is already in the price.
2. **Exact template match** (`templates.py`): is PnL_d = cap·Σ_b w_b·blocksum_b for some w ∈ {-1,-.5,0,.5,1}^5?
   The blocks are night 0-5, morning 6-9, solar 10-15, evening 16-20, late 21-23. At 180 MW, chance matches run at
   about 3%.
3. **Profile regression** (`fit.py`, `compare.py`): y_d = Σ_k β_k X_dk with X_dk = Σ_h f_k(d,h)·s_dh. So β_k is
   "MW held per unit of feature k". Features (all known at the gate):
   - a constant
   - wind forecast level (day mean, GW) and shape (hour minus day mean)
   - solar shape and load shape (GW)
   - sign of the trailing 7-day mean spread ending D-2 (mom7)
   - our Ŝ day level and shape (per 10 EUR/MWh)

   R² is measured out of sample with 5 contiguous folds. The fit is run separately for r2 (60 MW, 416 days) and r3
   (180 MW, 88 days).
4. **Attribution** (`contrib.py`): β_k·X_dk summed by month gives the in-sample split of each team's PnL by component.
5. **Candidates** (`cand.py`): the leader-like rules, run through the linear proxy with own impact
   K = 0.0195 EUR/MWh per MW on top of our logged fills. Results are reported by period (2023, 2024, r1, r2, r3) and
   by r3 month, with ex-top-5.

## What the leaders do

**No fixed blocks.** At 180 MW the r3 leaders almost never trade cap-level block templates. Exact matches:
Shift Happens 15% of days (11% of days are exactly 0 EUR, so no trade), Pastikari 13% (7 full-buy days), Mixstars 2%,
Meow 5%. The 3% chance rate covers most of what is left. They trade hourly-varying sizes, and the "Smíšená pozice"
style label covers 41-51% of days. Only nahé op(i)ce is a template player: 42% of days, mostly full buy, and
-2.24M in r3.

**Profile fits.** r3, features plus Ŝ. Coefficients are % of cap per GW, or per 10 EUR of Ŝ, with t in brackets.

| team | CV R² | const | wind lvl | solar shape | load shape | mom7 | Ŝ lvl |
|---|---|---|---|---|---|---|---|
| Shift Happens | 0.43 | +32% (3.2) | -4% (-2.3) | **-8% (-2.8)** | +1% | 0% | +14% (7.4) |
| Mixstars | 0.58 | +13% (2.3) | -3% (-3.2) | **-4% (-2.5)** | +1% | **+11% (6.2)** | +7% (6.7) |
| Meow | 0.21 | 0% | -1% | **-5% (-2.8)** | +6% (2.6) | +5% (2.1) | +4% (2.9) |
| Pastikari | 0.07 | +7% | 0% | -4% | +3% | +16% (2.5) | +10% (2.7) |
| bahnaci.cz | 0.75 | +2% | 0% | -1% | 0% | 0% | +8% (17.2) |
| Gaians | 0.66 | -15% (-3.4) | +3% (4.5) | 0% | 0% | -2% | +10% (12.1) |
| EQF | 0.32 | -12% | +2% | -4% (-1.8) | +3% | -2% | +17% (9.5) |
| nahé op(i)ce | -0.13 | -31% | +7% | **+16% (+2.8)** | -11% | +16% | +9% |

**Attribution.** In-sample, r3 to 02-18, kEUR:

| team | total | solar shape | const+wind lvl | mom7 | Ŝ lvl+shape | resid |
|---|---|---|---|---|---|---|
| Shift Happens | +759 | **+754** | -114 | +5 | -102 | +234 |
| Mixstars | +722 | **+370** | +99 | +125 | -62 | +155 |
| Meow | +430 | **+519** | +73 | +53 | -93 | +353 |
| Pastikari | +154 | **+363** | -96 | +185 | -69 | +47 |
| bahnaci.cz | -75 | +109 | -50 | -4 | -95 | -23 |
| fritezovane opice | -17 | +883 | -81 | +2 | -95 | -401 |
| Gaians | -348 | +23 | -91 | -20 | -125 | -82 |
| nahé op(i)ce | -2239 | **-1492** | -184 | +185 | -148 | -1223 |

The const and wind-level terms are collinear: the day-level side is about a + b·wind level, so read them together.

**The main r3 edge is selling the solar-peak hours.** Spread minus the day mean, r3 winter, by UTC hour:
- 09-14: -10, -16, -18, -19, -14, -12 EUR/MWh (t -2.6 to -3.7)
- 06-07: +16 and +11
- 22-23: +6 and +10

Earlier winters were +0.4 to +5 at midday. The solar-shape feature earned -625 EUR/day per MW per GW in r3 (t -4.1).
Every winter from 2022 to 2025 sits between -28 and +221. This is new with the 180 MW cap, so the crowd is
overbuying midday. Every positive r3 leader is short solar shape at 4-10% of cap per GW, which means roughly
-30 to -90 MW at the winter noon peak. The one team that went long it (nahé) lost 1.5M on it.

**Smaller pieces:**
- Mixstars and Pastikari carry a trailing-momentum exposure (mom7 at +11-23% of cap). It made +125k and +185k.
- Shift Happens holds a +58 MW long tilt that shrinks on windy days.
- These pieces do not carry r3: the momentum edge is 2024 t 3.6, r2 -0.8 and r3 +0.7, which is not robust.

**Why the r2 leaders are not the r3 leaders.** In r2, EQF, Gaians and fritezovane opice loaded heavily on the shared
fundamentals view that our Ŝ tracks. Ŝ level plus shape coefficients were +24-31% of cap per 10 EUR, with t 3-7.
This gave them +463k, +434k and +334k of their r2 PnL (r2 window to 2026-02-17, where we have Ŝ).

At 180 MW that information stopped paying: corr(Ŝ_h, spread_h) in r3 is -0.02. They kept trading it at the same
relative size, so the Ŝ terms are negative for all of them in r3 (-147k, -125k, -95k). Gaians' r3 book is still
mostly Ŝ (CV R² 0.66), and Gaians is -348k. They also took no clear midday short. The r3 leaders moved weight from
Ŝ (Shift Happens holds its 14%, Mixstars 19% → 7%) to the solar-shape short and a day-level side. They are
"anti-crowd" in the hours where the field piles in.

**Did styles change at the cap switch?** r2 → r3:
- Shift Happens: const +18% → +32%, solar shape -6% → -8%, fit R² 0.13 → 0.58.
- Mixstars: the same factor set in both rounds (wind level and shape short, mom7, Ŝ level); weights scaled down.
- Meow: solar shape 0% → -5%, plus a wind-shape tilt.
- Pastikari: picked up momentum (0 → +16%).

The midday short is the common new element.

**Us.** Our r3 book is almost pure Ŝ (CV R² 0.75; Ŝ level t 17). Its solar-shape short is small (-1% of cap per GW,
+109k), and the Ŝ terms lost money. The live shape tilt from 72b19ae (+2 MW per EUR of 14-day hour shape) and nobuy
10-13 move us in the leaders' direction, but at about 1/3 of their midday size.

## Candidates

Linear proxy with own impact, on top of logged fills. These are not curve re-clears.

| candidate | pre-r3 EUR/d (t) | r3 EUR/d (t) | ex-top-5 | z | verdict |
|---|---|---|---|---|---|
| C1 static solar sell, -10 MW/GW | -1964 (-3.6) | +6002 (3.9) | +3829 | 0.25 | KILL: the sign flips against history; r3 regime only |
| C2 solar_adapt L=28: ±10 MW/GW, sign from trailing 28-day solar-shape PnL, lag 2 | +575 (1.0) | +4305 (2.7) | +2037 | 2.65 | **PASS_B** |
| C5 = C2 on top of the live shape14×2 tilt (increment) | +295 (0.5) | +3947 (2.5) | +1709 | 2.14 | PASS_B (marginal) |
| C3 hour-sign momentum L=14, 10 MW | t_hist 2.5 | +711 (1.6) | +200 | 2.9 | already live as 72b19ae (linear form) |
| C4 shape14 linear, 4 or 6 MW/EUR (bigger live tilt) | t 1.3 / 0.6 | +4412 (1.7) / +5185 (1.4) | +757 / +188 | | KILL: t falls with size because of impact |
| mom7 day-side (Mixstars-like) | 2024 t 3.6, r2 -0.8 | r3 t 0.7 | | | KILL |

**Caveats on C2/C5:**
- By month (C5): Nov -3.9k (8 days; the lookback crosses the r2→r3 gap and still says buy), Dec +1.4k, Jan +2.2k,
  Feb +14.9k (18 days). More solar in Feb means a larger signal, but the result leans on Feb.
- Pre-r3 sub-periods: 2023 -0.5, 2024 +0.8, r1 +0.2, r2 +0.3 (t). No half is below -1.
- Gate-legal: the provider-mean solar forecast is the last one created at or before the gate, and the sign uses
  spreads to D-2.
- Not re-cleared on curves. Own impact uses the linear K. The crowd could leave midday, and the adaptive sign is the
  hedge for that.
- Order-writing change: needs an explicit OK.

## Files

- `load.py`, `features.py`, `allhours.py`: data loading. Caches go to `data/lead180_reverse/`.
- `templates.py` → `out_templates.txt`
- `run_r3.py` → `out_fit_r3.txt`
- `compare.py` → `out_compare.txt`
- `contrib.py` → `out_contrib.txt`
- `edges.py` → `out_edges.txt`
- `cand.py` → `out_cand.txt` and `out_cand.csv`
