# sf_re_re5 — scenario attribution of the 60 MW gap and scenario-conditional rules

Data: `/tmp/sfm/teams.json` (per-team daily PnL 2025-01-01..10-29), our Ŝ (`v2rb_shat.jsonl`, VM + local), our order logs
(`/tmp/sfm/pnl.jsonl` + `runs/live/pnl.jsonl`, through 2026-01-01 game day). Leaders = top-4 by overall PnL
(aLLMonds, gex, Els Quantre Fantàstics, fritezovane opice). Gap = ours − leaders' mean, per day. t = paired daily t of the gap.
Scripts: `scen.py` (attribution → `scen_out.txt`), `bt_scen.py` + `stats.py` (history, 550 d, leaders60 engine),
`live.py` (live → `live_out.txt`), `up_out.txt` (trend-up profile).

## Scenario definitions
- trend: teams.json `regime` (one_sided_buy=up / one_sided_sell=down / mixed), realised.
- driver: teams.json `dominant_driver`, realised.
- tr10/tr20: sign of the trailing 10/20-day mean of daily level (full_buy/cap/24), days ≤ D−2 → gate-legal.
- vol(real): oracle/cap/24 median split (realised); vol(tr10): trailing 10 d of the same (gate-legal).
- |Ŝ| strong/weak: day-mean |Ŝ| median split (gate-legal). Ŝ vs tr: sign(day-mean Ŝ) == sign(trN).
- weekday/weekend.

## Where the 60 MW gap lives (92 d, 07-31..10-29; gap −6.42k/d, −591k total, t −2.12)
| scenario | n | us k/d | leaders k/d | gap k/d | gap sum | t |
|---|---|---|---|---|---|---|
| **trend=up** | 25 | +0.66 | **+26.41** | **−25.75** | **−644k** | **−3.47** |
| trend=mixed | 53 | +3.63 | +3.11 | +0.52 | +28k | 0.25 |
| trend=down | 14 | −18.24 | −20.07 | +1.82 | +26k | 0.18 |
| driver=load | 15 | −7.89 | +14.48 | −22.37 | −336k | −2.85 |
| driver=solar | 21 | +9.22 | +17.90 | −8.67 | −182k | −1.52 |
| driver=wind | 48 | −1.37 | +2.70 | −4.07 | −195k | −0.96 |
| driver=residual | 7 | −15.17 | −28.40 | +13.23 | +93k | 2.70 |
| weekday | 66 | +4.41 | +8.16 | −3.75 | −248k | −1.06 |
| weekend | 26 | −12.99 | +0.21 | −13.19 | −343k | −2.29 |
| vol high (real) | 46 | +1.47 | +13.11 | −11.63 | −535k | −2.09 |
| vol low (real) | 46 | −2.48 | −1.27 | −1.20 | −55k | −0.55 |
| vol high (tr10, gate) | 46 | +0.53 | +8.28 | −7.75 | −357k | −1.86 |
| **|Ŝ| weak** | 38 | **−10.71** | +3.29 | **−14.00** | **−532k** | **−2.55** |
| |Ŝ| strong | 38 | +12.57 | +13.37 | −0.80 | −30k | −0.21 |
| tr10 + | 57 | +0.13 | +7.04 | −6.91 | −394k | −1.77 |
| tr10 − | 35 | −1.54 | +4.09 | −5.63 | −197k | −1.16 |
| Ŝ with tr10 | 45 | −1.07 | +6.14 | −7.21 | −324k | −1.85 |
| Ŝ against tr10 | 31 | +3.83 | +11.51 | −7.68 | −238k | −1.24 |
| Ŝ with tr20 | 39 | −2.24 | +4.15 | −6.39 | −249k | −1.58 |
| Ŝ against tr20 | 37 | +4.27 | +12.74 | −8.46 | −313k | −1.52 |
| Ŝ sign right (realised) | 38 | +22.69 | +21.47 | +1.22 | +46k | 0.31 |
| Ŝ sign wrong (realised) | 38 | −20.83 | −4.81 | −16.02 | −609k | −3.05 |

At 20 MW (211 d) no scenario has a significant gap, except trend=down (−2.88k/d, t −1.99) and tr10− (+1.75k/d, t 2.29, in our favour).

**Reading.** The 60 MW gap is a trend-up gap. On the 25 one-sided-buy days the leaders made +26k/d and we made +0.7k/d.
That is more than the whole gap; on mixed and down days we are level or ahead. The up days are load/solar-driven and fall
on high-vol days and weekends. Leaders also lose on down days (−20k/d, like us), so their edge is a net long exposure, not
timing: beta of daily PnL to level is 481 EUR/d per EUR/MWh for leaders vs 174 for us. Up days are **not gate-predictable**
from the regime. P(up | tr10>0)=0.28 vs P(up | tr10<0)=0.26, P(up | D−2 level>0)=0.22, and corr(level, tr10)=−0.08.
Day-level corr(level, our mean Ŝ)=0.11. With-regime vs against-regime makes no difference (both ≈ −7k/d). The regime-agreement
idea therefore has no lever here. The second axis is weak |Ŝ| days: we lose −10.7k/d on them, while the leaders still make +3.3k/d.

## Scenario-conditional rules tested (all gate-legal)
History = 550 d, leaders60 engine (DA-curve re-clear + impact), base 7.890M (matches the known 7.89M). Live = 145 d
07-31..2026-01-01: scaling rules are exact on our fills (no re-clear); lean rules (`*`) are a proxy, Δq=clip((Ŝ+kΔ)/2K0)−clip(Ŝ/2K0)
on hours we traded, with no impact.

| rule | hist Δ | hist t | hist ex-top5 | live Δ | live t | live ex-top5 | verdict |
|---|---|---|---|---|---|---|---|
| ag10_0.5 (half size when Ŝ against tr10) | −1302k | −4.51 | −1474k | −26k | −0.21 | −149k | FAIL |
| ag20_0.5 | −1601k | −5.21 | −1772k | −82k | −0.65 | −214k | FAIL |
| ag10_0 (skip against) | −2823k | −4.87 | −3161k | −51k | −0.21 | −298k | FAIL |
| ln10_0.25 (Ŝ+0.25·tr10 only when agree) | +11k | 0.18 | −50k | +4k* | 0.16 | −22k | FAIL (noise) |
| ln10_0.5 | −6k | −0.08 | −90k | +6k* | 0.24 | −23k | FAIL |
| ln20_0.5 | −82k | −1.16 | −148k | — | — | — | FAIL |
| lv10_0.5 (always lean) | +94k | 0.26 | −264k | −105k* | −0.63 | −293k | FAIL |
| lw10_0.5 (lean only on weak-|Ŝ| days) | +124k | 0.37 | −233k | +85k* | 0.63 | −102k | FAIL (noise) |
| lw10_1 | −271k | −0.53 | −782k | +328k* | 1.59 | +39k | FAIL (live-only) |
| wk_0.5 (half size on weak-|Ŝ| days) | −1227k | −5.13 | −1384k | +156k | 1.44 | 0k | FAIL (live-only, hist strongly −) |
| wk_0 | −2750k | −5.72 | −3059k | +313k | 1.44 | 0k | FAIL |

Weak-|Ŝ| threshold = 12.65 (history median of day-mean |Ŝ|; live median 13.56).

## Candidates (ranked)
None passes. In order of remaining value:
1. **Do not** cut size when Ŝ disagrees with the regime, or on weak-|Ŝ| days. On history these cost −1.2..−2.8M (t ≤ −4.5).
   Live they help only through the 07-31..08-28 long trend, which is the same artefact as the failed sf60_level.
2. The gap is net long exposure on unpredictable trend-up days, so it is a bet on the 2025 H2 long drift, not a skill we lack
   per scenario. Leaders also take −20k/d on down days. Any fix has to be a drift prior that history rejects (Aug 2024 −18.8).
   Treat it as a live-only risk decision, not as a signal.
3. If something is pursued: `lw10` (lean with tr10 only on weak-|Ŝ| days) is the only rule that is non-negative on both sets
   at k=0.5, but its t is 0.37 hist and 0.63 live. Not deployable.
