# sf_re_re3 — How fast, and on what signal, do leaders switch their directional lean?

Read-only research. Nothing deployed. Data: `/tmp/sfm/teams.json` (302 d, 2025-01-01..10-29), history gate engine (550 d, 60 MW),
and the live 2025 analytic proxy (255 d with Ŝ logged, 01-02..10-13).
Scripts: `lean.py` (rolling betas, rule grid), `lean2.py` (rule with |fb| control, turn lags, 07-31 step), `tilt_bt.py` (engine),
`tilt_live.py` (live proxy). Outputs: `lean2.out`, `rule_grid*.csv`, `hist_bt.csv`, `live_proxy.csv`, `bt/*.csv`.
Notation: fb_n = full_buy_eur / cap_mw, team_n = daily PnL / cap_mw. "Lean" = b_fb in team_n ~ fb_n + |fb_n| (the |fb| term absorbs
trend-day skill; without it the rule regressions are confounded, and US shows the same t as the leaders).

## Findings
**1. The lean is a step change at the 20→60 MW phase switch, not a smooth adaptive rule.**

| phase | aLLMonds | gex | Els Q | fritez. | 2Good | top-5 | US |
|---|---|---|---|---|---|---|---|
| 20 MW (211 d) lean b_fb (t) | −0.21 (−3.7) | −0.30 (−5.8) | −0.36 (−7.1) | −0.34 (−7.6) | −0.41 (−11.6) | −0.29 (−8.1) | −0.10 (−2.1) |
| 60 MW (92 d) lean b_fb (t) | +0.24 (+3.0) | +0.37 (+6.0) | +0.32 (+5.5) | +0.31 (+5.1) | +0.04 (+1.3) | +0.26 (+5.6) | +0.14 (+1.9) |

The rolling 20-day b_fb (monthly median) is −0.6..−0.95 for every top team from Apr to Jul, including July, when the market level was
already flat (fb_n −23/MW/day, hourly_bias positive). It turns to −0.1..+0.3 in Aug–Oct. October's level is ≈0 (fb_n −0.3), but the top 5 still win on big **long** days
and lose on big **short** days: they agree with a long position on 70 % of days with |fb_n|>150, while the market was long on only 44 % of them.
So the 60 MW long lean persists when the market is not long. That fits a per-phase stance (a manual regime call, or a config chosen for the 60 MW round),
not a tracking rule.

**2. Timing at 07-31.** aLLMonds' daily PnL is exactly ±full_buy on most days (one direction all day). It sold all day on 07-25, 26, 27, 29 and 31,
bought all day on 08-01, then bought all day on 08-02..05, 08-08 and 08-09. The switch came 1 day after the phase change, and 1 day after the first long day (07-31, fb +526/MW).
gex switched with the same lag. That matches the known "sign of D−1 morning spread" day rule. It does not match a slow level rule: the 20-day market level
only crossed 0 on 07-31..08-08, and it flickered.

**3. Turn lags.** The 20-day market level changed sign 24 times (many are flicker near 0). Leader lean turns are rare (gex 6, top-5 6)
and their lags to market turns are spread over −29..+134 d. There is no stable lag. corr(lean20_top5, level20 shifted k days) peaks
at k = 0..+5 d (0.745/0.747) and falls slowly (−10 d 0.52, +20 d 0.58). This is overlapping-window smear with no identifiable rule.

**4. Rule inference (t of fb·sign(EWMA past fb_n), with |fb| control).**

| phase | signal | hl 1 | 3 | 7 | 14 | 20 | 30 | 45 | 60 |
|---|---|---|---|---|---|---|---|---|---|
| 20 MW top-5 | lag 2 (gate-legal) | 6.2 | 8.0 | 6.6 | 8.3 | 7.4 | 8.4 | 7.4 | 7.3 |
| 20 MW **US** | lag 2 | 3.3 | 4.3 | 3.5 | 7.2 | 6.4 | 7.5 | 6.4 | 6.3 |
| 60 MW top-5 | lag 2 | 1.2 | 1.4 | 2.1 | −0.9 | −2.2 | −0.4 | 2.0 | −1.2 |
| 60 MW top-5 | lag 1 (D−1 full day, NOT legal) | 5.3 | 3.2 | 2.8 | 1.0 | 0.7 | 2.2 | 2.8 | −1.0 |

At 20 MW, every team leans with the trailing level, including us (our v2rb drift shift already does this), so it is not a leader edge.
At 60 MW, no gate-legal EWMA (hl 1..60 d) explains the leaders' lean: t flips sign across half-lives. Only the most recent day (lag 1, hl 1) is significant.
At the gate, that corresponds to D−1 00–10 UTC, the known day-sign rule, and copying it failed (−1.8M on history).

## Gate-legal tests (Ŝ tilts; history = engine via `research/leaders60/bt.py` machinery, 550 d, 60 MW; base 7.890M reproduced)
Live = analytic proxy (q = sgn·min(cap,|Ŝ|/2K), K 0.0195, cap 20 MW before 07-31 and 60 MW after), Ŝ_live = logged Ŝ_v2r + v2rb shift.
Level = EWMA of daily mean spread over days ≤ D−2.

| variant | hist Δ k (t, ex-top-5) | live all Δ k (t) | live 20 MW | live 60 MW | verdict |
|---|---|---|---|---|---|
| ew20_0.25 (Ŝ+0.25·L20) | −70 (−0.55, −236) | −15 (−0.27) | +23 | −38 | FAIL |
| ew45_0.5 | −221 (−1.33, −414) | −73 (−0.85) | +1 | −75 (t −3.0) | FAIL |
| ew90_0.5 | −275 (−2.09, −427) | −68 (−0.81) | −13 | −55 | FAIL |
| es20_6 (Ŝ+6·sign L20) | −319 (−0.97, −582) | +154 (+0.89) | +63 | +90 | FAIL (hist) |
| es90_6 | −832 (−2.56, −1081) | −121 (−0.63) | −9 | −112 | FAIL |
| et45_6 (threshold \|L\|>5) | −251 (−1.32, −481) | −3 (−0.03) | +31 | −35 | FAIL |
| hb10_3 (Ŝ+3·HB_h·sign EWMA block) | **+273 (+2.07, +144)** | −77 (−1.08) | −60 | −16 | FAIL (live) |
| hb60_3 | +259 (+2.07, +147) | −54 (−0.77) | −40 | −14 | FAIL (live) |
| cst3 (constant +3, "long call") | +350 (+1.87, +228) | −34 (−0.36) | −68 | +34 | FAIL |
| cst6 | +390 (+1.12, +167) | −13 (−0.07) | −145 | +132 | FAIL |
| cst−3 | −260 (−1.45, −427) | −2 (−0.02) | +16 | −18 | FAIL |

Full grids are in `hist_bt.csv` and `live_proxy.csv`. History favours a static long and day-shape tilt (cst3, hb*_3), but live 20 MW punishes it (the market was short).
The 60 MW proxy favours cst6 (+132k), which is the leaders' stance, but that is a one-phase, after-the-fact call (n = 55 d, t 0.86).

## Regime definitions used
Phase: 20 MW (≤ 07-30) / 60 MW (≥ 07-31). Market level: trailing 20-day mean fb_n; sign turns = market turns. Big day: |fb_n| > 150 EUR/MW.

## Ranked candidates
1. **None passes.** Slow/thresholded/sign level rules with hl 20–90 d are negative on history (t −0.55..−2.56) and ≤ 0 live in 60 MW.
   This extends the sf60_level FAIL (hl 3–14) to long half-lives. Leaders do not run a slow EWMA level rule.
2. *hb10_3 / hb60_3* (day-shape tilt signed by the trailing block spread): history t 2.07, ex-top-5 +144k, but live −54..−77k (20 MW phase). Not deployable.
   It is essentially the static hbs tilt again, since the sign is almost always +.
3. *Per-phase manual long call (cst3..6)*: this is what leaders appear to do at 60 MW (live 60 MW +34..+132k, t ≤ 0.86). It is live-only and phase-picked,
   it fails history t ≥ 2, and it cost −68..−145k in the 20 MW phase. If the team wants to act on it, it is a human regime decision, not a model fix.
4. The only significant timing signal is the previous day (lag 1). Its gate-legal form is the D−1 morning sign, already tested and failed as a copy.
   Remaining idea, untested here: use it as a *size/confidence* modulator for one-direction days (aLLMonds trades ±cap all day), not as a Ŝ copy.
