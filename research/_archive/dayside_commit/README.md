# dayside_commit: commitment / anti-cancellation of the hourly book

Read-only research. No API calls, nothing under `bot/`, `runs/live` only read (live order log for order removal).
Large outputs: `data/dayside_commit/`.

## Question
About half our days are "mixed position" (long and short hours cancel). Top teams take full one-sided days.
(1) How much PnL do our minority-side hours (sign(Ŝ_h) ≠ sign of our day mean Ŝ) make or lose, split by whether the
day turned out one-sided or mixed? (2) Do day-level commit rules built ONLY from our own gate Ŝ help?

## Gate legality
Every rule uses only Ŝ'_h of day D (the bot's own gate output; Panel.S = Ŝ_v2r + drift + thermal, all computed from
spreads delivered before gate D−1 12:00, `sh.masked` asserts it) and D̂ + v2rd bias (DA of products ended by the gate).
No realised data of D or later is used by any rule. Realised spreads enter only the PnL. Asserted in code
(`assert` that the inputs to the rule are the 24 gate Ŝ values and nothing else, and that masked spreads end before the gate).

## PRE-REGISTRATION (written before any number was computed)
Trading hours T = 06..23 UTC (night 00–05 off, as live). m_D = mean_{h∈T} Ŝ'_h. share_D = fraction of h∈T with
sign(Ŝ'_h) = sign(m_D). Minority hours = h∈T with sign(Ŝ'_h) ≠ sign(m_D).
Commit gate G_D: share_D ≥ 2/3 (≥ 12 of 18 hours) AND |m_D| ≥ 10 €/MWh. Thresholds fixed a priori, no tuning.

Variants (book = v2rs ladder incl. H13, 60 MW, 10 orders; only Ŝ'_h is changed):
- **C1 zero-minority**: on G days the minority hours are not traded; other days = base.
- **C2 flip-minority**: on G days minority hours get Ŝ'_h := m_D (traded on the majority side); other days = base.
- **C3 shrink a = 0.5**: every day, Ŝ'_h := 0.5·Ŝ'_h + 0.5·m_D for h∈T.
("Majority to full cap": the ladder already sizes q = min(60, |Ŝ|/2K) = 60 MW for |Ŝ| ≥ 2.34, so upsizing is a no-op
for almost all majority hours on G days; reported as a fact, not a separate variant.)

Evaluation
- **Live**: re-clear on released DA curves (research/sf_mayjun/cf.py method: our live orders removed — 2026 from the
  live order log, 2025 our krejzac filled net as a price-insensitive order — variant tranches added, realised = settle
  + K·net_live − K·net_var). All days 2025-03-01..2026-07-16 with curves and complete spreads. Cap 60 MW. Headline
  K = 0.0195; 0.0087 / 0.028 reported.
- **History**: fixed-price proxy on research/overlay/hist_shat.parquet (out-of-sample v2 Ŝ), 2023-07-01..2024-12-30,
  q = clip(Ŝ/2K, ±60), pnl_h = q·(spread − K·q), K = 0.0195, hours 06–23.
- Paired daily Δ = variant − base (€/day), t, ex-top-5-days mean, months +/−, first/second half t.
- Verdict: Tier A (t_hist ≥ 2, live not worse, ex-top-5 > 0) or Tier B (same sign hist & live, z = (t_h + t_l)/√2 ≥ 2,
  no half with t < −1). Otherwise KILL.

Diagnostics (descriptive): on the base book per day, PnL of majority vs minority hours; day "turned out one-sided"
if share of T hours with sign(spread) = sign(mean_T spread) ≥ 0.75, else mixed.

## Results
Run 2026-11-29. Full output: `out_table.txt` (`run.py table`). Live 503 days 2025-03-01..2026-07-16 re-cleared at
60 MW (base re-cleared +5,728 €/day); history 549 days proxy (base +10,444 €/day).

Diagnostics (base book, K 0.0195 live / proxy history):
- Our Ŝ is rarely mixed: share < 2/3 on 19% of live days (26% history); G fires on 59% live (40% history); 3.1 minority
  hours/day live (4.2 history). 91% of trading hours already sized at the 60 MW cap (|Ŝ| ≥ 2.34), so "size the majority
  to full cap" is a no-op.
- Minority hours are not a drag: live +819 €/d on one-sided days, +120 €/d on mixed days; history +547 / +2,507.
  On one-sided days where our day mean was right (150 live d) minority hours cost −4,378 €/d, but where our day mean was
  wrong (119 live d, 44% of one-sided days) they save +7,369 €/d (hit 0.92). History: −7,167 / +13,065.
- On G days minority hours: live −199 €/d (hit 0.445), history +442 €/d (hit 0.546): no stable sign.
- Reading: the trend-day gap is day-direction accuracy (our mean is on the wrong side on 44% of one-sided days, base
  −29k €/d on those), not hour cancellation. Cancellation is a hedge that pays for itself.

Paired Δ vs base (€/day, K 0.0195 live / proxy K 0.0195 history):
| rule | live Δ (t) ex5, halves | history Δ (t) ex5, halves | verdict |
|---|---|---|---|
| C1 zero-minority | +117 (+0.89) ex5 −24; mo +10/−7; halves +1.72/+0.01; 2026 +28 (t 0.10) | −177 (−1.36) ex5 −312; mo +5/−13; halves −1.50/−0.34 | KILL (signs differ) |
| C2 flip-minority | +241 (+0.83) ex5 −50; halves +1.51/−0.03; 2026 −8 | −474 (−1.70) ex5 −761; mo +5/−13; halves −1.81/−0.52 | KILL (signs differ) |
| C3 shrink a 0.5 | −544 (−1.46) ex5 −843; mo +7/−10; 2026 −1,190 (t −1.83) | −998 (−1.99) ex5 −1,450; mo +4/−14 | KILL (both negative) |
K 0.0087 / 0.028 do not change any sign. None passes Tier A or B.
