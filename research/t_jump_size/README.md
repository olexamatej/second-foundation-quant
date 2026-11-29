# t_jump_size: midnight wind-jump leg sizing vs live 80/40 (research only, no deploy)

Pre-registration: PREREG.md (4 configs: J100 = 100/50, J120 = 120/60, CONVEX = z|z|^0.5, AGREE = ×1.25/0.85; the last two are
scaled to the 80/40 mean |leg| using R2 days only, scales 0.935 and 0.867).
Harness: reclear_jump.py (exact curve re-clear, own book stripped), report.py. Outputs: out_report.txt, out_placebo.txt.

Key mechanism finding: since 2027-07-01 the live book is the rhatu **unified** ladder, not a MW market leg. The jump enters
q_target, and the convex MM centre is R_hat + α·q_target (α 0.55, then 0.60 from 2027-09-11), plus the MM's own +25·jz
(night) and +12·jz (evening) €. So 80→100 means shifting all of hour h's ladder prices by α·20·z·w(h) €. The proxy
(a standalone MW leg) and the earlier v2rs eras (market-order Δ) do not model this.

## Δ vs J80, k 0.0195 (k 0.03 has the same signs)
| era | J100 | J120 | CONVEX | AGREE |
|---|---|---|---|---|
| R2 60 MW v2rs, 469 d (mkt Δ, leg/3) | +475 t3.5, ex5 +338, new60 −41 | +890 t3.5 | +145 t1.1 | +64 t0.9 |
| R3 180 v2rs, 215 d (mkt Δ) | +2,015 t2.9, ex5 +1,249, 8+/0− | +3,574 t2.7 | +935 t1.5 | +486 t1.3 |
| **R3 unified (live mechanism, exact)**, 131 d | **−465 t−0.5, ex5 −1,475** | −954 t−0.6 | −739 t−0.9 | −602 t−1.5 |
| combined z | 3.39 | 3.25 | 1.02 | 0.41 |

Worst day / max DD in the unified era: J80 −154k / −629k; J100 −169k / −668k; J120 −213k / −710k; CONVEX −189k / −688k;
AGREE −149k / −630k. P(day < −150k): J80 1.5 %, J120 3.1 %, AGREE 0 %. CVaR5: J80 −135k, J100 −152k, J120 −169k.
Certainty equivalent on all R3 days (mean − var/2T): at T = 1M, J120 > J100 > J80; at T = 300k, J80 is best; at T = 100k,
J80 is best by more.

Placebo (circular z shift by 37, 91 or 173 days): in the v2rs eras J100 Δ ≈ 0 or below (t −0.07..−1.3), so the real
+3.5/+2.9 there is real. In the unified era the placebo t ranges −2.7..+2.2, so a 131-day window cannot resolve a ±1k/d
effect. The real −0.5 there means "no evidence of gain", not proof of a loss.

## Verdict
KILL for all 4 on the live book. No config passes Tier A, since the live-mechanism era is negative and ex5 < 0 for
all. J100 and J120 meet Tier B on paper (z 3.4), but only through the old market-leg mechanism that is no longer live, and
they raise the worst day and the drawdown. With a ~0.09M lead, the variance cost outweighs an unconfirmed gain.
If the book ever goes back to a v2rs market-type execution (RHAT_UNIFIED_ALPHA = 0), J100 would be a valid Tier-B candidate.
