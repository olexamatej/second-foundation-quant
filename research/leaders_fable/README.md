# leaders_fable — how do EQF and Meow pull away at 180 MW?

Independent research thread. Research only, nothing live changed. All numbers: r3 = 300 days
2026-11-23..2027-09-18 (`data/lead180_runaway/`), "run" = 2027-05-15..2027-09-18,
r2 = 480 days 2025-07-31..2026-11-22 (`data/live180_incr/r2_*.csv`).

Increment scoring (`panel.py: incr_table`): `q1 = clip(our_net + delta, ±180)`, `d = q1 − our_net`,
`inc = d·spread − K·d·q1` (the observed spread already contains the impact of `our_net`), `our_net` NaN = flat.

## Short answer

1. **Meow is real, persistent skill. EQF's runaway is not distinguishable from the luckiest of 21 high-variance books.**
   (`luck.py`) Excess-over-field t over 300 days: Meow 4.39 (pre 3.57, run 2.69), EQF 2.53 (pre 1.02, run 2.74).
   Sign-flip null for the run window: P(best team ≥ EQF) = 0.14, P(second ≥ Meow) = 0.05.
   EQF made +24.7k/d from 05-15 to 08-31 and then lost 575k in 18 September days (−31.9k/d).
   Half of EQF's and 44 % of Meow's run-window PnL sits in 5 days.
2. **About half of their run-window PnL is a static block book** (`attrib.py`): EQF +75 MW solar block, −73 night,
   −69 evening explains 10.4k of 16.7k/d; Meow +47 solar, −102 late explains 6.5k of 13.0k/d. EQF held the
   opposite solar sign (−92 MW) before May. This is a seasonal shape bet, sized near the cap.
3. **One new gate-legal signal with a real r3 increment, but it fails old history**: RESD, the trailing level of the
   residual component (below). r3: +2.9k/d, t 3.2. r2: −0.5k/d, t −1.5. Not deployable on current evidence.
4. **The leaders load on D−1 information, not D−2.** EQF's book loads on `c_wind` at lag 1 (t 7.1 pre, 4.3 run) and
   zero at lag 2. Our research rule "realised lags ≥ 2 days" is stricter than the live feed: at the gate D−1 00–11 is
   already settled and released (`bot/_v2r_core.py`, AM_HOURS = 12). The bot uses only `recent_y12` from it.

## Hypotheses, ranked

| # | hypothesis | test | result | verdict |
|---|---|---|---|---|
| 1 | Luck + size: a static seasonal shape at the cap, best of 21 | `luck.py`, `attrib.py` | see short answer 1–2 | EQF: mostly yes. Meow: no, real skill |
| 2 | RESD: the residual component (crowd footprint + DA noise) has a slow level; fade it | `cand_res.py`, `robust.py`, `r2_split.py` | r3 +2.9k/d t 3.2; r2 −0.5k/d t −1.5 | r3-only, fails history |
| 3 | Leaders use D−1 AM realised fundamentals (legal in the feed, excluded by our lag-2 rule) | `attrib.py`, `attrib_ampm.py`, `screen.py` | loading on lag 1 strong, lag 2 nil; but D−1 AM → D error persistence is weak gross (wind 0.12, load 0.34 all / 0.04 run) | open; most of the lag-1 loading needs D−1 PM, which nobody has |
| 4 | Midnight wind-jump day leg stopped paying | `screen.py` | gross unit t, all hours: 3.6 pre, 0.3 run, −0.7 newest 60; night hours 3.5 / 2.3 / 1.6 | observation only; needs a paired test, do not flip on a recent window |
| 5 | Crowd over-chases trailing fundamental biases | `robust.py` §4 | trailing solar / load component means as increments: t −1.9 each; "residual − fundamentals" +3.1k/d t 2.3 | weak, same family as #2 |
| 6 | Trailing raw spread level (placebo for #2) | `cand_res.py` | −2.0k/d t −1.9 (g2), −5.4k/d t −2.1 (g5) | KILL, and shows #2 is not plain momentum |

## Candidate RESD

```
lvl_D   = mean over days D−(n+1) .. D−2 of (day-mean of c_residual)      # n = 30
delta_h = g · lvl_D   for all 24 hours                                    # g = 2 MW per €/MWh
q_h     = clip(our_net_h + delta_h, ±180)
c_residual = spread − (c_wind + c_solar + c_load + c_thermal)             # needs realised fundamentals of D−2
```

Gate-legal under the strict lag-2 rule if the D−2 realised fundamentals are in the feed (they are: `realised_fundamentals`).

Increment over the live book, r3:

| config | K | €/d | t | newest 60 (t) | ex-top-5 | worst day | H1 | H2 | run | mean \|d\| MW |
|---|---|---|---|---|---|---|---|---|---|---|
| RESD_30_g2 | 0.0195 | +2939 | 3.15 | +2090 (3.30) | +1892 | −45.5k | +3773 | +2105 | +2257 | 12.0 |
| RESD_30_g2 | 0.03 | +2878 | 3.09 | +2095 (3.30) | +1833 | −45.9k | +3697 | +2060 | +2219 | 12.0 |
| RESD_21_g2 | 0.0195 | +2819 | 2.77 | +2185 (3.06) | +1767 | −65.2k | +3234 | +2405 | +2471 | 13.1 |
| RESD_21_g2 | 0.03 | +2754 | 2.71 | +2194 (3.07) | +1704 | −65.3k | +3147 | +2361 | +2436 | 13.1 |
| RESD_14_g2 | 0.0195 | +2924 | 2.61 | +3284 (2.25) | +1766 | −56.5k | +2777 | +3071 | +3338 | 14.2 |
| RESD_14_g2 | 0.03 | +2857 | 2.55 | +3288 (2.26) | +1703 | −56.4k | +2688 | +3025 | +3303 | 14.2 |
| RESD_30_g2, hours 6–23 | 0.0195 | +2710 | 3.36 | +1759 (2.92) | +1807 | −39.7k | +3384 | +2035 | +2220 | 9.0 |
| RESD_30_g5 | 0.0195 | +6928 | 2.98 | +5184 (3.28) | +4324 | −115.7k | +8941 | +4914 | +5378 | 30.0 |
| RESD_30_g5 | 0.03 | +6556 | 2.83 | +5176 (3.28) | +3966 | −117.8k | +8485 | +4626 | +5159 | 30.0 |

Robustness inside r3 (`out_robust.txt`):
- Circular-shift placebo: n=30 real t 3.15 vs placebo max 2.22; n=21 real 2.77 vs max 1.78 (none of the shifts reaches the real value).
- Sign-only (±20 MW): n=30 +3217/d t 2.69, ex-top-5 +2330.
- Not already in our book: corr of the signal with our day-mean net −0.06 .. +0.11. Day-level IC against day-mean spread 0.18 / 0.20 / 0.24 (n 14 / 21 / 30).
- Months (RESD_21_g2 €/d): Dec +9.6k, Jan +5.1k, Feb −1.0k, Mar +5.6k, Apr +0.1k, May +7.4k, Jun −0.2k, Jul +1.5k, Aug +0.4k, Sep +5.4k. For n=30 December is +23.7k/d on about 8 signal days — the full-sample number leans on it.
- Hour-matched variant RESH is stronger full-sample (RESH_14_g2 +4390 t 3.35) but weak in the newest 60 (t 1.5 and 0.9).

**Pre-180 history: fails** (`out_robust.txt` §6, `out_r2_split.txt`). The residual is built identically (checked on the r3 overlap: corr 1.0000, zero difference).
- r2, cap 60, g scaled to the same share of cap (0.67): RESD_14 −440/d t −1.51; RESD_21 −524/d t −1.87; RESD_30 −502/d t −1.82. IC −0.08 .. −0.11.
- r2 "cap 20" label days: ≈ 0 (t −0.4 .. +0.5), IC 0.00 .. 0.06. The cap label there is not exact (our book reaches 60 on those days).
- Whole r2 at g=2: −0.5k .. −0.9k/d, t −0.9 .. −1.6, second half and 2026 Q4 clearly negative (gross unit t −2.7).
- The residual itself looks the same in both regimes: day-mean lag-2 autocorrelation 0.30 (r2) vs 0.29 (r3), and the same seasonal level (negative Aug–Dec, positive Feb–Aug in both years). What differs is whether that level shows up in the spread.

Verdict: r3-only. Combined z across r3 and r2 is about 1.2, so it passes neither tier. A possible reason it could be
real only at 180 MW is that the crowd footprint (k × aggregate team net) is three times larger and no longer
offset by the fundamentals part, but this is a story, not a tested mechanism. Worth a shadow log, not a deploy.

## Not tested, and what it needs

- **D−1 PM realised values** (12–23): by far the strongest predictor in every screen (spread_PM1 gross t 2.1 / 2.7 / 1.9,
  c_wind_PM1 night t 2.6 / 4.1 / 2.8). Not released before the gate as far as we know. Worth one check of the feed
  timestamps: is anything of D−1 PM (nowcast, realised fundamentals, a later forecast run) visible before our order goes in?
- **Jump de-noised with D−1 AM provider errors**: err(D,00) = Δactual + err(D−1,23) − jump. Needs D−1 AM realised
  fundamentals per provider at gate time; legal in the feed, outside our lag-2 research rule.
- **Forecast runs −17h / −9h / −1h**: revisions between runs for solar and load (we only use the wind midnight jump).
  Needs the per-run forecast history; the VM panel stores one vintage.
- **Aggregate DA curves of past days** (include all teams' orders): direct read of the crowd's hourly net instead of the
  residual proxy in RESD. Needs the curve history pulled from the VM.
- **Thermal outage notice revisions**: thermal error autocorrelation is 0.28 at lag 1 and ≈ 0 at lag 2, so only a
  D−1 notice revision could carry it. Needs the notice revision history.
- **Leaders' hourly positions**: only day PnL is visible, so the block attribution has R² 0.2–0.5 even with oracle
  components. Hourly positions of rivals would settle the question; not available.

## Files

`panel.py` loader + increment table · `attrib.py`, `attrib_ampm.py` bilinear attribution of team day PnL ·
`screen.py` gross persistence screen · `cand_res.py` RESD / RESH / spread placebo · `robust.py` months, sign-only,
placebo, component split, IC, r2 · `r2_split.py` r2 by cap + residual definition check · `luck.py` luck test · `out_*.txt` outputs.
