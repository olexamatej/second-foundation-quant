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
