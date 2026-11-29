# sf_r8_dd: day-direction model at the gate + day-level tilt overlay

Read-only research. No orders, no sf-* service touched, nothing under `bot/` edited. No API calls (all inputs local:
`data/history` archive + `runs/research/sizing/rec_*.parquet` for history; `data/krejzac/days/*.json` hourly DA/realised,
`runs/live/v2rb_shat.jsonl` live Ŝ, `runs/live/v2rd_dhat.jsonl` live D̂, `runs/live/pnl.jsonl` logged books,
`data/orders_decode/curves/` released curves for live).

## Gate legality (checked before any fit)
- Gate = D−1 12:00 UTC (`bot/strategy_v2._gate`, brief `simulated_gate_at`). Live settlement is released only after the
  whole hourly product ends (`kit/05_data-reference.md` "Missing values and point-in-time use"), so at the gate D−1 hours
  00..11 can be settled. **We use D−1 hours 00..10 only (1 h margin)**: `m010`. The live bot itself ignores D−1
  (`bot/_v1_core.recent_spreads` uses `.shift(2)`), so m010 is information the bot does not use yet.
- DA of D is **not** known at the gate (it is the auction). DA of D−1 is known (cleared at D−2 gate).
- Ŝ(D) and D̂(D) are the model's own gate outputs (logged at the gate).
- No wind/solar/load vintages for live 2025-26 are stored locally in a usable joined form within the time budget, so
  forecast revisions are NOT used (stated limitation).

## PRE-REGISTRATION (written 2026-11-29 ~02:20 UTC, before any fit or out-of-sample number was computed)
**Target.** r_D = mean over the 24 h of D of (spread − Ŝ): the day-level part of the spread our model misses.
Also reported: sign of day sum spread (one-sided days = `regime` from teams_all ≠ mixed, where available).

**Features (z-scored on the training window):** m010; r7 = mean daily spread D−7..D−2; da1 = mean DA(D−1) minus
mean DA over D−29..D−2; dda = mean DA(D−1) − mean DA(D−2); shm = mean Ŝ(D); dgap = mean D̂(D) − mean DA(D−1);
wkend (D Sat/Sun). Model: ridge (λ = 10 on z-scores), linear, no search over feature sets.

**Fitting.** History 2023-07-01..2024-12-31 (550 d): expanding window, refit every 30 d, first 120 d train-only;
history OOS = days 121..550. Live: model frozen on all 550 history days (PRIMARY); expanding refit on history+live
(secondary, descriptive).

**Overlay.** Ŝ'_h = Ŝ_h + w·r̂_D for every hour of D, book = v2rs ladder (half +20 €, H13 +10 € when |Ŝ'| < 13).
**Primary w = 1.0** (r̂ is a forecast of the additive day-level residual). w = 0.5 reported, not used for the verdict.
- History: leaders60 gate engine (DA re-clear on archive curves + realised self-impact kreal), 550 d (first 120 d use
  r̂ = 0, i.e. no overlay), caps 60 and 180, kreal ∈ {0.0087, 0.02, 0.028}.
- Live: re-clear on released curves with our logged orders stripped (re6 method), paired daily Δ = book(w) − book(0)
  on the *rebuilt* v2rs+H13 book from logged Ŝ/D̂ (so the Δ isolates the tilt), 60 MW days with logs+curves, caps 60/180,
  kreal ∈ {0.0087, 0.02, 0.028}. Proxy (no curves, q = clip(Ŝ'/2K0, ±cap), pnl = q·(spread − K·q)) on all live
  60 MW days with Ŝ, as a secondary check.

**Decision rule (primary w = 1.0, cap 60, kreal 0.02 as headline; "all K" = each of the three):**
0. Signal gate: history OOS corr(r̂, r) > 0 with t ≥ 2 AND live OOS corr > 0. If not → **KILL** (no overlay claim).
1. **Tier A** (proposal-worthy, still needs the AGENTS.md live t ≥ 2.5 gate before any deploy): history Δ t ≥ 2 at all K,
   live re-clear Δ ≥ 0 at all K, ex-top-5 > 0 on history and on live.
2. **Tier B** (small tweak): combined z = (t_hist + t_live)/√2 ≥ 2 at kreal 0.02, live Δ not negative at any K,
   ex-top-5 > 0 on live.
3. Otherwise **KILL**. A pass at 180 only, or only at w = 0.5, is reported but is not a pass.

## PRE-REGISTRATION 2 (written ~03:05 UTC, after the main KILL, before running the test below)
Diagnostic from step A (not a test): the slope of day-mean spread on day-mean Ŝ is 0.87–0.96 on history (2023, 2024)
but 0.24–0.34 in **every** live 60 MW sub-window (07-31..11-02 0.30, 12-01..03-31 0.25, 04-01..07-31 0.31). The live Ŝ
day level is ~3× too large; the within-day shape is what earns money.
**Candidate S1 (day-level shrink):** Ŝ'_h = Ŝ_h − (1 − β)·shm_D, shm_D = mean Ŝ over D (gate-known), hour shape unchanged.
- β estimated ONLY on live 60 MW 2025-07-31..2026-01-31 (= 0.24). Test window: 2026-02-01..latest (re-clear
  02-01..06-06 on logged-book days; proxy 02-01..07-19). History run = sign check (AGENTS.md: history Δ must not be negative).
- Pass (Tier B, research only, no deploy): OOS re-clear Δ > 0 at all three K with t ≥ 2 at K 0.02 and ex-top-5 > 0.
  If history Δ is negative, it FAILS the AGENTS.md deploy gate regardless, and is reported as "live-only lead".

## RESULTS (computed after both pre-registrations; scripts a.py → h.py, outputs in out/*.txt)
**VERDICT: KILL** (main model and the S1 follow-up). Nothing to deploy.

### 1. Day direction is not predictable at the gate on live 60 MW (step A, `out/a.txt`)
| | history 2023-07..2024-12 (550 d) | live 60 MW 2025-07-31..2026-07-19 (306–327 d) |
|---|---|---|
| lag-1 autocorr of day-mean spread | **+0.34** | **+0.09** |
| corr(m010, day-mean spread D) | +0.25 (t 6.1) | **+0.02 (t 0.4)** |
| corr(r7, day-mean spread D) | +0.19 (t 4.5) | +0.03 (t 0.7) |
| corr(da1 = DA(D−1) vs 28 d, y) | +0.20 (t 4.7) | +0.10 (t 2.2) |
| corr(mean Ŝ(D), y) / slope y on mean Ŝ | +0.36 (t 9.0) / 0.94 | +0.13 (t 2.9) / **0.33** |
| sign hit on day direction: sign(m010) / sign(r7) / sign(mean Ŝ) | 0.58 / 0.57 / 0.60 | 0.54 / 0.48 / 0.54 |
| ridge r̂ (residual y − Ŝ) OOS corr | +0.067 (t 1.38), walk-forward | +0.073 (t 1.27) frozen; +0.169 (t 2.99) expanding |
| sign(Ŝm + r̂) day hit vs sign(Ŝm) | 0.606 vs 0.604 | 0.552 vs 0.539 |

One-sided live 60 MW days (teams_all `regime`, n 125–134): hit on the day side is m010 0.507, r7 0.448, da1 0.522,
dda 0.545, mean Ŝ 0.496, Ŝm+r̂ 0.504. **No gate-legal feature calls the side of a one-sided day better than a coin.**
The persistence the leaders' stance follows (m010, sf_r7_ps) carried day direction on history but not on live.

Signal gate (pre-reg step 0): history OOS t 1.38 < 2 → **KILL** already here. The overlay was still run (descriptive).

### 2. Overlay Ŝ' = Ŝ + w·r̂ (paired daily Δ vs w = 0, v2rs+H13 book)
| test | cap | w = 1.0 (primary) Δ €/day, t, ex-top-5 k€ | w = 0.5 |
|---|---|---|---|
| history 550 d, K 0.02 | 60 | +203, t 0.43, −70 | +318, t 1.24, +53 |
| history 550 d, K 0.02 | 180 | −892, t −0.66, −1046 | +300, t 0.43, −188 |
| live re-clear 173 d (12-01..06-06), K 0.02 | 60 | +263, t 0.25, −103 | +392, t 0.73, −24 |
| live re-clear 173 d, K 0.02 | 180 | +299, t 0.11, −377 | +1074, t 0.83, −58 |
| live proxy 306 d (07-31..07-19), K 0.02 | 60 | −827, t −0.69, −588 | −437, t −0.69, −305 |
| live proxy 306 d, K 0.02 | 180 | −1933, t −0.62, −1417 | −491, t −0.33, −581 |
K 0.0087 / 0.028 change these by < 10 % (full tables `out/c.txt`, `out/e.txt`; months +/−: history 8/7, live re-clear 4/3,
proxy 5/7 at w 1.0 cap 60). Combined z (w 1.0, cap 60, K 0.02) = (0.43 + 0.25)/√2 = 0.48. **Fails Tier A and Tier B.**
The expanding-refit variant (x1.0) is worse on live (re-clear −663 €/day, t −0.66).
Validation: re-clear of the logged book on the stripped curves reproduces the logged DA in 3539/3539 h; the rebuilt
v2rs+H13 base correlates 0.915 daily with logged ACT (it ignores kguard/nonight/thermal overlays, so Δ isolates the tilt).

### 3. S1 day-level shrink (pre-reg 2), `out/h.txt`
β = 0.24 from live 07-31..01-31. OOS 2026-02-01..: re-clear 111 d cap 60 K 0.02 **−667 €/day (t −0.36), ex5 −336k**;
cap 180 +553 (t 0.10), ex5 −802k. Proxy 169 d cap 60 −954 (t −0.45). History sign check: **−2740 €/day (t −3.27)** at
cap 60, −8353 (t −3.49) at 180. β = 0.5: re-clear −520 (t −0.44), history −641 (t −1.35). **KILL.** Shrinking the Ŝ
day level does not help even though its live slope is 0.33: the day-level part of our PnL is ≈ 0 either way.

## Interpretation
- At 60 MW, live day-level spread has almost no persistence (lag-1 0.09 vs 0.34 on history), so every feature built on
  recent spreads (m010, r7) loses its day-direction power; DA-level features keep a weak edge (da1 t 2.2) that is too small
  to pay after the book.
- The leaders' day stance follows m010 (sf_r7_ps), but m010 does not predict day direction on live. Their day-level
  gains on trend days are therefore either information we don't have at the gate here (live forecast vintages, not
  tested) or luck; this test cannot tell which.

## Ranked candidates
1. **None deployable.** Day-direction overlay: KILL (signal t 1.38 hist, overlay z 0.48). S1 shrink: KILL.
2. Only untested lead: gate-known **forecast revisions** (wind/solar/load between issues) as a day-direction feature on
   live; needs the live vintage cache joined per day (not done here, see Gate legality). round2_daily_level tried a
   forecast-conditioned day residual before; check its verdict first.
3. Do not retry m010/r7 persistence tilts at any κ or w on live 60/180 MW: day persistence is gone.
