# sf_r8_hf: hourly profile of DA − D̂ and a per-hour limit bias

Research only. No bot/ edits, no orders, no sf-* service touched, no API calls (all inputs already on disk).
Question: do the block underfills seen in sf_r8_sb (last 100 d: buys 10–15 UTC fill 0.34–0.46, sells 16–23 UTC
0.44–0.68, vs ~0.72–0.78 overall) come from the hourly profile of DA − D̂, given that v2rd prices every limit off
D̂ + one 7-day mean bias? And does a per-hour bias recover PnL?

## Step 1: profile (descriptive, `profile.py` → `out/profile.txt`, run before the pre-registration below)
Live D̂ = `runs/live/v2rd_dhat.jsonl` (the D̂ the live book used), DA from the sf_r8_sb hourly frame
(data/krejzac, ≤ 2026-07-20). 60 MW, 232 days 2025-12-01..2026-07-20. Residual r = DA − D̂, "rd" = r minus its
daily mean (the part a per-hour bias changes relative to the single bias).

| block (UTC) | live rd €/MWh | live H1 / H2 | history rd (550 d, wf_v2rb) |
|---|---|---|---|
| 06-09 | −3.8 | −5.5 / −2.2 | −0.1 |
| 10-15 | **+21.2** | +12.4 / +30.1 | +1.9 |
| 16-19 | **−15.2** | −12.2 / −18.2 | −3.6 |
| 20-23 | −12.9 | −0.9 / −24.8 | −2.3 |
- Live: D̂ is ~21 € too low at midday relative to the day and ~13–15 € too high in the evening. With one global bias,
  buy limits in 10–15 sit ~21 € below where they should and sell limits in 16–23 ~13–15 € above: exactly the
  underfilling sides. The profile is very persistent: month-to-next-month correlation of the 24 h profile median
  +0.98 (min +0.85); H1/H2 correlation +0.82. It grew from Dec (±10) to May–Jul (±30): solar season.
- History (walk-forward v2rb D̂, 2023-07..2024-12): the profile is small (per-hour sd 2.6 vs 17.8 live) and less
  stable (month-to-month corr median +0.58). So history can only be a sign check; it cannot show a large effect.

## PRE-REGISTRATION (written 02:20 UTC, before any re-clear / PnL number for these variants)

Prior tests (not redone): global aggression (sf_re_re6: MKT/AGG lose, PAS +701 t 1.57, H13 deployed), level/bias
corrections of Ŝ (sf60_level FAIL, live_recal KILL), NODRIFT (sf_r8_sb KILL). None changed the *hourly shape* of the
limit anchor. Side, size and Ŝ stay exactly as live (H13 ladder, cap 60, n = 10, night 00–05 off); only the anchor
d = D̂ + bias moves.

Candidates (3, fixed now; no others will be added after seeing results):
- **HB7**: anchor D̂ + b_h, b_h = mean(DA − D̂) over deliveries of the same UTC hour with gate − 7 d ≤ t, t + 1 h ≤ gate
  (same causality as v2rd.bias). Falls back to the global bias if fewer than 3 such hours.
- **HB14**: same with 14 days.
- **SIDE14**: block-level (00-05/06-09/10-15/16-19/20-23) trailing-14-day bias b_B, applied only when it makes the
  limit more aggressive: shift = b_B − b_global if sgn(Ŝ)·(b_B − b_global) > 0, else 0. (The "extra offset only on
  the underfilling side" variant, without hard-coding which blocks underfill.)

Live test: `reclear.py`, sf_r8_sb method (base curve = released curve minus our logged orders, anchor inferred from
the logged passive half, books via strategy_v2rs.ladder with WEAK_S 13, `bot._v2_backtest.clear_book`,
realised' = real − K·(net_arm − net_act)). Baseline = rebuilt live H13 book (BASE). Only hours where the inferred
anchor matches D̂ + v2rd global bias within 1 € (i.e. the live book really used v2rd's bias) are used; other hours
keep BASE = arm. Paired daily Δ arm − BASE at K 0.0087 / 0.02 / 0.028, ex-top-5, months +/−, two calendar halves.
History test: 2023-07..2024-12 (550 d), walk-forward v2rb frame (`research/spring_check/wf_v2rb_feeds.parquet`:
s_hat, d_hat, d_bias), H13 ladder at cap 60, n = 10, hours 06–23, cleared on `data/history` DA curves (we are not
in them), realised' = real − K·net. Same Δ statistics.

Decision rule (per candidate, at all three K; K 0.02 is the headline):
- **Tier A** (big change): history t ≥ 2 AND live Δ ≥ 0 AND live ex-top-5 > 0.
- **Tier B** (small tweak): combined z = (t_hist + t_live)/√2 ≥ 2, live Δ > 0 at all three K, history Δ ≥ 0,
  live ex-top-5 > 0.
- **Tier L** (live-only): each live calendar half t ≥ 2 and ex-top-5 > 0, history Δ not negative.
- With 3 candidates, a pass is noted as such but flagged if it would not survive a ×3 Bonferroni (t ≥ 2.4).
- Anything else → **KILL**. A pass is a recommendation to the user only; nothing goes live without their explicit OK.

## Results
(written after running)
