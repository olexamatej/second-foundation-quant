# s_rank_size PREREG (written 2026-11-29 ~06:20 UTC, before any results)

Question: we trail EQF by ~0.46M with ~150 game days left. Does a higher-variance book raise P(finish ahead of EQF)?

Configs (all as a market-order increment over the logged live net q_own, clipped to ±cap, exact curve re-clear with
the rhat_mm_verify harness at k 0.02 and 0.028, curve days 2026-04-01..2027-12-19; S26 = 2026-05..09 (60 MW),
S27 = 2027-05..09 (180 MW)):
- G125 / G150: target = clip(1.25·q_own) / clip(1.5·q_own). Caveat: only the clipped net is logged, so hours already at
  the cap stay at the cap (this equals "scale before the ±180 cap" for every hour below the cap).
- GUARD (the live post-loss guard, which is the reverse of "disable"): target = 0.75·q_own on days D whose D-2 team PnL
  ≤ −34,951 EUR. The guard only acts at 180 MW (code returns None otherwise), so it is scored on S27 and on all 180 MW
  curve days. S26 is shown as information with the threshold scaled by 1/3.
  Disabling the guard has Δ = −Δ(GUARD).
- L25 / L50: target = clip(q_own + f·sc·(jump_day 80·z·w + jump_night 40·z + C2_12)), f = 0.25 / 0.5, sc = 1/3 at 60 MW.
  This is "scale only the proven legs by 1.25× / 1.5×". Caveat: C2 was not in the logged book, so its scaling is
  measured as an extra f·C2 on top of the logged book.

Score: per-day Δ €/d, t, ex-top-5 mean, combined z = (t_S26 + t_S27)/√2, Δsd of the daily PnL.
Pass (Tier B): z ≥ 2, both summers positive, ex5 positive in both, placebo (circular shift of the leg/trigger by
5..59 d) share ≥ real < 10 %.

Rank game: P(us − EQF > 0 after 150 d) starting at −0.46M, 5-day block bootstrap (20k paths) of the daily us−EQF gap
from /tmp/sfk/cmp/daily4.csv (2028-01-15..05-14). Config effect is added in two ways: (i) the 2028 linear-proxy daily
increment (K 0.0195, logged net and spread from r3new.csv) on the same dates; (ii) summer-re-clear-calibrated:
gap' = gap + Δmean_S27 + (sd ratio − 1)·(our pnl − our mean), i.e. our own daily PnL rescaled.
