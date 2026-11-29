# Round 4 E3: allocating MW across hours (per-hour / per-block caps)

## Headline
- **No candidate passes the round-4 rule.** Upsizing midday is real but under-powered on the holdout. At the 180
  game cap, all three budget-neutral tilts (Σ cap ≤ 1080 MW) beat flat Q60-HB14 in both windows: C1 +1.33k/+1.22k,
  C2 +1.64k/+1.33k, C3 +2.07k/+1.74k €/d (TUNE/HOLD). TUNE t is 1.9–2.2 and holdout t only 0.95–1.24, so all miss
  the holdout t ≥ 1.5 bar (REPLAY).
- The whole gain is 10–15 UTC MW above 60 (TUNE +1.5..+2.1k/d, HOLD +1.3..+1.8k/d). Cutting the MW in other hours
  adds nothing or loses (06–09 −80..−540 €/d). At the 60 book cap the tilts can only cut MW, and they lose
  (−64..−488 €/d, t < 0.8). So under QMAX 60 the flat schedule is right.
- Measurements (TUNE, REPLAY): 10–15 UTC has the highest signal edge (+8.8 €/MWh, 13–14 UTC +12–14), the highest
  realised €/MWh (+10.7), the lowest crowd lean (15.2 MW/€ Ŝ vs 16–18), and a marginal MW still +5.6 €/d at 90→120.
  20–23 and night have marginal MW < 0 above 30–45 MW. Fill rates are flat across blocks at about 0.83 under HB14.
- **Night 00–05 with HB14 (C4): the filter stays.** TUNE −403 €/d (t −0.67, night only testable from 2025-11-23 when
  the D̂ log starts), HOLD +161 €/d (t +0.21, ex-top-5 −78k) (REPLAY).
- Post-hoc and not pre-registered: "10–15 at 90, everything else Q60" (Σ 1260, +180 MW) gives TUNE +1164 (t 2.51)
  and HOLD +980 (t 1.28, ex5 +37k, 6/7 months +, Aug −894). It is the cleanest form, so it is worth shadowing at
  the 180 cap. Live is β 0.10 now, which already lifts big-|Ŝ| hours, so check the overlap first.

## Setup (frame, written 02:58 UTC)
- Frame `research/deep_audit/r4_E3/prep.py` → `/tmp/r4_E3/hours.pkl`: 401 live days 2025-07-31..2026-10-11, the last
  day with released curves. Base curve = released curve minus our logged orders. Day hours need a full 10-order
  logged book with Ŝ on the logged side; night hours use the released curve.
- Ŝ: `runs/live/shat_final.jsonl` (what live traded, 2026-06-29 on, 2175 h) else the r3_OOS walk-forward recompute
  (6471 h, to 2026-08-29). Feeds end 08-25, so days after that come only from the live log.
- **Baseline = live H13 ladder + HB14 anchor at flat Q60** (WEAK_S 13, n 10), as the brief says. HB14 anchor = D̂ +
  `bot.strategy_v2rd.hour_bias` (14 d, ≥3 pts, else global 7-day bias), applied when the logged anchor equals D̂+g7
  or D̂+h14 within 1 € (65 % of TUNE hours). The live D̂ log has a gap 2025-03-29..11-08, so on TUNE days before
  ~11-23 the anchor stays the plain logged one. That is the same for every arm, so the comparison stays paired.
- Check: the plain logged anchor re-cleared at 60 reproduces logged fills, median |Δ| 0.000 MW, 92 % within 0.5 MW (REPLAY).
- Note: live today is `…-b0.1-hb14` (β 0.10 sizing, QMAX None, since 2026-10-03), not q60-hb14. Per the brief I
  test against Q60-HB14.
- PnL = net·(real − K·(net − net_act) − clear), K 0.0195 (REPLAY).

## Step 1: measurements (TUNE window 2025-07-31..2026-04-25 only, 253 d; `measure.py`)
crowd/Ŝ = OLS slope of decoded crowd net (excl. us; r3_OOS `hours.parquet`) on Ŝ, MW per €. edge = sign(Ŝ)·(real−DA)
€/MWh (signal, all hours). fill = |net|/ordered at Q60-HB14 (REPLAY) and the logged filled/ordered (FILLS).
€/MWh = re-cleared PnL per filled MWh at Q60. mv = Δ€/day per extra MW of cap per hour-slot (REPLAY). Night rows are
hypothetical (we did not trade 00–05), HB14 anchor.

| block UTC | crowd MW/€Ŝ | edge €/MWh (signal) | fill HB14 / logged | €/MWh at Q60 | €/d at Q30 / 45 / 60 / 90 / 120 | mv 30→45 / 45→60 / 60→90 / 90→120 |
|---|---|---|---|---|---|---|
| 00-05 | 18.2 | −0.90 | 0.84 / 0.84 | −2.2 | −143 / −262 / −403 / −773 / −1240 | −2.1 / −2.5 / −3.2 / −4.1 |
| 06-09 | 16.2 | +1.68 | 0.84 / 0.86 | +2.5 | 286 / 393 / 474 / 537 / 499 | +1.9 / +1.4 / +0.5 / −0.3 |
| **10-15** | **15.2** | **+8.77** | 0.83 / 0.80 | **+10.7** | 1619 / 2337 / 2994 / 4158 / **5120** | **+8.3 / +7.6 / +6.7 / +5.6** |
| 16-19 | 17.5 | +3.06 | 0.83 / 0.77 | +4.6 | 500 / 708 / 854 / 1009 / 1037 | +3.6 / +2.5 / +1.3 / +0.2 |
| 20-23 | 17.7 | +0.75 | 0.81 / 0.81 | −0.1 | 38 / 23 / −17 / −170 / −455 | −0.3 / −0.7 / −1.3 / −2.5 |

Per hour (full table `/tmp/r4_E3/measure_hour.csv`): mv at 90→120 is +4.7..+8.3 in every hour 10–15. It is
negative in 06, 08, 09, 18–23. Hours 22–23 lose money even at Q30 (−20..−23 €/d), and hour 19 is about zero.
Flat caps over 06–23 give 2443 / 3461 / 4305 / 5534 / 6200 €/d at 30 / 45 / 60 / 90 / 120 (REPLAY, TUNE).
- Reading: the edge per MWh is concentrated at midday (13–14 UTC: 12–14 €/MWh signal, 13–15 €/MWh realised). The
  crowd leans least on Ŝ there (14–15.7 MW/€ vs 17–18.5 at the edges of the day). The edge holds up as size grows.
  The edge hours (20–23, night) are where the crowd is heaviest and the edge is about zero.

## PRE-REGISTRATION (frozen 02:59 UTC, before any candidate PnL and before any holdout number)
Total MW: Σ caps over 06–23 ≤ 1080 = 18 × 60 for C1–C3. Each schedule is reported at the 180 game cap as written
(max 120). It is also reported at the 60 book cap, clipped to min(cap, 60), which lowers MW. Ladder, anchor and Ŝ are
unchanged from the baseline; only the per-product cap changes.
- **C1 BLOCK-TILT** (block caps): 06-09 45 · 10-15 100 · 16-19 45 · 20-23 30 · night off. Σ = 1080.
- **C2 MID120** (block caps): 10-15 120 · every other day hour 30 · night off. Σ = 1080.
- **C3 DP-HOUR** (per-hour caps from `alloc.py`: exact DP on the TUNE €/d table, grid {0,30,45,60,90,120}, Σ ≤ 1080):
  06 45 · 07 60 · 08 0 · 09 45 · 10–15 120 · 16 90 · 17 60 · 18 60 · 19–23 0. Σ = 1080 (TUNE in-fit €/d 6371).
  This is the most overfit candidate by construction, kept as an upper bound.
- **C4 NIGHT-ON-HB14**: flat Q60 + HB14 on all 24 hours, i.e. the night 00–05 filter off. This is the re-check the
  brief asks for. It adds 360 MW of cap (Σ 1440), so it breaks the MW budget on purpose. At the 180 game cap it is
  flat Q60 too, because the question is the filter, not size.
Pass rule (brief): TUNE HAC t ≥ 2 AND holdout same sign, t ≥ 1.5 AND ex-top-5 > 0 in both windows. Baseline at the
same book cap = flat Q60-HB14, night off. Holdout = 2026-04-26..2026-10-11.

## Results
Written 03:05 UTC. `evaluate.py` → `/tmp/r4_E3/eval.csv`. Δ vs flat Q60-HB14 night-off at the same book cap, K 0.0195,
HAC t on daily Δ. TUNE 253 d (2025-07-31..2026-04-25), **HOLD 142 d (2026-04-26..2026-10-11)**. All REPLAY.
Baseline: TUNE +4305 €/d (t 2.28), HOLD +3843 €/d (t 1.66). Sanity: HB14 vs the plain anchor at Q60 gives TUNE
+985 (t 2.87) and HOLD +1560 (t 1.72), the same sign and size as sf_r8_hf +2.35k on its live window.

| cand | cap | Σ cap | TUNE Δ €/d (t) | TUNE ex5 | TUNE pos / months | HOLD Δ €/d (t) | HOLD ex5 | HOLD pos / months | MWh/d vs base (HOLD) | pass |
|---|---|---|---|---|---|---|---|---|---|---|
| C1 BLOCK-TILT | 180 | 1080 | +1332 (2.22) | +198k | 0.60 / ++++-++++- | +1224 (1.24) | +52k | 0.58 / +-++-+- | 859 vs 858 | no (HOLD t) |
| C1 BLOCK-TILT | 60 | 840 | −173 (−0.41) | −149k | 0.51 | −64 (−0.15) | −92k | 0.51 | 675 vs 858 | no |
| C2 MID120 | 180 | 1080 | +1638 (1.88) | +214k | 0.57 / ++++--+++- | +1328 (0.95) | +13k | 0.56 / +-++-+- | 853 vs 858 | no |
| C2 MID120 | 60 | 720 | −488 (−0.77) | −280k | 0.45 | −474 (−0.75) | −188k | 0.49 | 580 vs 858 | no |
| C3 DP-HOUR | 180 | 1080 | +2066 (2.12) | +301k | 0.57 / ++++-++++- | +1739 (1.04) | +52k | 0.59 / +-++-+- | 847 vs 858 | no (HOLD t) |
| C3 DP-HOUR | 60 | 690 | −144 (−0.18) | −220k | 0.53 | −73 (−0.10) | −159k | 0.51 | 553 vs 858 | no |
| C4 NIGHT-ON-HB14 | 60 = 180 | 1440 | −403 (−0.67) | −226k | 0.31 | +161 (+0.21) | −78k | 0.47 / ++-+--+ | 1146 vs 858 | no |

Δ by block, cap 180, €/d TUNE | HOLD:
- C1: 06-09 −81 | −253 · 10-15 +1505 | +1288 · 16-19 −146 | −111 · 20-23 +54 | +300
- C2: 06-09 −188 | −536 · 10-15 +2126 | +1802 · 16-19 −355 | −239 · 20-23 +54 | +300
- C3: 06-09 −79 | −472 · 10-15 +2126 | +1802 · 16-19 +2 | −35 · 20-23 +17 | +444
In every tilt the holdout months go −, in May, August and October.

### Post-hoc decomposition (NOT pre-registered; `decomp.py`; vs Q60-HB14, REPLAY)
| arm | TUNE Δ (t) / ex5 | HOLD Δ (t) / ex5 | HOLD months 04..10 |
|---|---|---|---|
| 10-15 at 90, rest Q60 | +1164 (2.51) / +188k | +980 (1.28) / +37k | +2672 +361 +1021 +2948 −894 +1491 +264 |
| 10-15 at 120, rest Q60 | +2126 (2.32) / +326k | +1802 (1.20) / +52k | +4738 +955 +1768 +5900 −1813 +2553 +370 |
| 20-23 at 30 | +54 (0.20) / −51k | +300 (1.02) / −13k | mixed |
| 20-23 off | +17 (0.03) / −127k | +444 (0.74) / −47k | mixed |
| flat 90 (06-23) | +1229 (1.36) / +104k | +1151 (1.00) / −31k | Aug, Sep weak |
| flat 120 (06-23) | +1895 (1.06) / +73k | +1811 (0.80) / −128k | Aug, Sep − |
- Midday-only upsizing beats flat upsizing in t and ex-top-5 in both windows: the same € with less tail. Cutting
  the evening is noise. Caveats: the re-clear holds the crowd fixed. A bigger midday book would be seen by the
  other teams over time, so the 180 MW numbers are an upper bound. Live already runs β 0.10 sizing, and its overlap
  with "midday 90" is untested here.

## Verdicts
C1 BLOCK-TILT: NOTHING · C2 MID120: NOTHING · C3 DP-HOUR: NOTHING · C4 NIGHT-ON-HB14: NOTHING (keep the night filter) · post-hoc "10-15 at 90 under 180 cap": SHADOW
