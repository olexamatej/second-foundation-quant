# sf_r8_li: imitate the leaders' day stance at our gate?

Read-only. Data: public `GET https://sf.krejzac.cz/api/agent/v1/teams?days=all` (snapshot in `/tmp/r8li/`, not committed). No orders, no sf-* service touched, nothing under `bot/`.

## 0. Pre-registration (written 2026-11-29 ~02:05 UTC, before any predictive number was computed)
- **Stance** of team i on day X: `s_iX = clip(pnl_iX / full_sell_X, −1.5, 1.5)`, complete days only (`complete` and `settled_hours == 24`), ourselves excluded.
- **Info at gate D** (D−1 12:00 UTC): complete days ≤ D−2. Partial D−1 (hours 00–11) is visible in the feed at the gate, but its history is not stored, so it can't be backtested here.
- **Signals** (all use only days ≤ D−2, team selection included):
  - `TOP5`: mean stance on D−2 of the 5 teams with the highest trailing 60-day published PnL.
  - `BEST`: stance on D−2 of the single best trailing-60-day team.
  - `ORACLE`: stance on D−2 of the team whose past stance_X best correlated with sign(full_sell_{X+2}), over the last 90 pairs fully known at the gate.
  - Control `MKT`: sign(full_sell_{D−2}) (plain market momentum, no team info).
- **Overlay PnL** (normalized to 60 MW): `w · clip(sig, −1, 1) · full_sell_D · (60 / cap_mw) · f`, with w = 1 and f = 18/24 (NIGHT 00–05 isn't traded). This is paired vs no overlay, frictionless, and ignores the cap interaction with our book.
- **Split:** dev = 2025-01-03..2025-12-31. Held-out = 2026-01-01..last complete day, cut into halves H1 and H2 by day count.
- **Decision rule:**
  1. A signal goes to held-out only if its dev t ≥ 2 (overlay PnL > 0) and its dev t exceeds the `MKT` control's dev t. Otherwise → KILL (held-out is printed only for information).
  2. A held-out candidate passes **Tier L** only if each held-out half has t ≥ 2, ex-top-5 > 0 and total > 0. Then re-clear with impact (`research/sf_re_re6/reclear.py`) before it is proposed. Otherwise → KILL.
- **Addendum (02:08 UTC, still before any predictive number):** the snapshot at 01:57:36 (just before gate 07-21, about 01:58:00) already shows the *final* team PnL for D−2 = 07-19. The feed's `full_sell` for D−2 then covered only 12 settled hours (7.4k against 19.1k final), so the D−2 stance denominator may not be fully known at the gate. Every signal therefore runs at two lags:
  - lag 2: D−2, optimistic about the denominator;
  - lag 3: D−3, strictly legal.
  The decision rule applies to lag 3. Lag 2 is informational.

## 1. Timing (Q1)
- A game round lasts about 30 s. For example, bot `runs/live/bot.jsonl` submitted day 07-21 at 01:57:38 with `left_s` 22.7, so the gate was about 01:58:01.
- The krejzac snapshot `fetched_at` 01:57:36, just before gate 07-21, contained:
  - D−2 (07-19): **final** per-team PnL (identical to the later complete value), but `full_sell` covered only 12 h (7.4k against 19.1k final).
  - D−1 (07-20): partial team PnL (for example −7.2k against −15.1k final), `full_sell` = None.
- So at gate D, the leaders' D−2 PnL is known, but the denominator of the D−2 stance (the whole-day market) probably is not. The D−3 stance is fully legal. The partial D−1 value can't be backtested, because the feed stores only final values.
- Caveat: the krejzac mirror adds polling latency, and a bot reading the game screen directly would see the same data or more.

## 2. Results (`a.py` → `out_dev.txt`, `out_all.txt`; `b.py` → `out_diag_*.txt`)
Overlay PnL in €/day at 60 MW, traded 18/24 h, w = 1, frictionless.
| signal | dev 2025 (n 344) t | H1 2026-01..04-14 t | H2 04-15..07-27 t | 60 MW all t |
|---|---|---|---|---|
| TOP5 lag 3 (pre-reg) | +1.05 | −0.13 | +2.80 | +2.09 |
| BEST lag 3 | +0.97 | −0.78 | +2.09 | +1.36 |
| ORACLE lag 3 | +0.05 | −0.75 | +1.08 | +0.20 |
| MKT lag 3 (control) | +1.28 | −0.05 | +1.00 | +1.05 |
| TOP5 lag 2 | +0.74 | −0.98 | +1.87 | +0.97 |
| (diag) TOP5 lag 0, same day, unobservable | **+4.20** | held-out all +0.96 | | |
| (diag) TOP5 mean D−3..D−7 | +2.17 | held-out all −1.12 | | |
| (diag) leaders − field, D−3..D−7 | +1.29 | held-out all −1.84 | | |
- Base rates: sign autocorrelation of full_sell is +0.03 at lag 2 and +0.05 at lag 3. Day direction has almost no memory.
- The dev regression fs_D ~ TOP5 + MKT gives TOP5 t 0.57 at lag 3. The leaders add nothing beyond market momentum.
- The "oracle" team keeps rotating (Haminka, U235, Bazar, …). No persistent oracle exists.

## 3. Verdict
**KILL** under the pre-registration. No signal reaches dev t ≥ 2, so the pre-registered held-out test doesn't run. The held-out numbers are informational only, and even there TOP5 lag 3 fails Tier L (H1 t −0.13).
- The same-day stance proxy works (dev corr +0.26, t 4.2), so the method is sound. The information is in what the leaders know at *their* gate on day D. Their stance from two or more days back doesn't carry over.
- The only diagnostic that passed dev (D−3..D−7 mean) reversed sign in held-out.
