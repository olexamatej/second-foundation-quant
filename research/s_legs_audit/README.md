# s_legs_audit — summer readiness of the live book (research only, nothing deployed)
Linear-impact proxy (K 0.0195; 0.03 within ±0.4k), legs re-simulated on history, clipped to the era cap (60 MW R2, 180 MW R3),
impact split per leg as q_i·(y − K·Q). Data: /tmp/sfk/full_r2 + full_r3 + r3_tail (2025-07-31..2028-03-18).
Files: legs.py/legs.out (per-leg, by season), months.out, tweaks.py/tweaks.out, PREREG.md (written before tweak results).

## Leg PnL €/day by season (K 0.0195)
| season | n | S_hat β0.025 | shape14x2 | day jump 80 | night jump 40 |
|---|---|---|---|---|---|
| summer 2026 (60) | 183 | +0.92k (t2.4)* | −0.45k (−0.6) | +4.79k (2.2) | +1.84k (3.6) |
| summer 2027 (180) | 183 | +0.57k (0.8) | +0.45k (0.4) | +0.79k (0.3) | +1.34k (2.8) |
| winter 26/27 | 182 | n/a* | +1.91k (2.4) | +9.26k (3.1) | +1.71k (2.4) |
| winter 27/28 | 152 | +1.11k (2.0) | −1.00k (−1.3) | +7.09k (2.0) | +3.05k (3.2) |
| spring 2028 (Mar) | 18 | +0.07k | +12.4k (1.8) | −7.6k (−1.2) | −1.0k (−0.7) |
*v2rb_shat.jsonl covers only ~48 % of hours (gaps 2025-11..2026-06, 2026-09..2027-03), so the S_hat leg is partial.
Not re-simulated: rhatu0.6 MM execution, thermal/nuclear, holiday load, sat-weak-buy0 (no historical trace of their
current form; 'rest' = actual net − legs is only meaningful from 2027-04 onward and was not used).

Findings
- Wind does not disappear in summer: sd(J) summer 2026 2340 / summer 2027 2020 vs winter 2340–3000; mean |z| 0.69–0.82 vs 0.81–1.09.
- The day jump is the leg that weakens in summer: +0.8k/d in summer 2027 vs +7–9k/d in winters. Month signs: 5/6 summer months
  positive, and one month (2027-08, −11.3k/d) erases the gain. Summer 2026 at 60 MW is still +4.8k/d (t 2.2). It is weak, not dead.
- The night jump (00–05) is the most robust leg: positive in every season except the 18 days of spring 2028 (t −0.7).
- Shape14 is not systematically bad in spring or summer (summer 2026 −0.45k, summer 2027 +0.45k). The +12k/d in Mar 2028 is
  18 days.

## Pre-registered tweaks (Δ vs the live legs, K 0.0195)
| config | summer 2026 | summer 2027 | spring 2028 | all | ex-top5 | worst Δ | combined-summer z | verdict |
|---|---|---|---|---|---|---|---|---|
| T1 shape 7 d in Mar–May | −1.01k (−1.7) | +0.41k (0.6) | +0.91k (0.4) | −0.07k | −0.28k | −45.8k | −0.74 | KILL |
| T2 jump z / trailing-60 d sd(J) | −0.36k (−2.5) | −0.09k (−0.2) | +1.53k (1.1) | −0.41k (−2.2) | −0.56k | −43.2k | −1.89 | KILL |
| T3 shape 7 d in Apr–Sep | −1.48k (−1.8) | +1.40k (1.3) | 0 | −0.08k | −0.32k | −68.8k | −0.38 | KILL |
No placebo was needed because nothing passed. The summers disagree in sign for T1 and T3. A shorter window helped only in
2027, which is the pattern of in-sample luck. T2 loses in most eras.

## Recommendation
Change nothing. There is no season-gated tweak to the shape or jump legs that holds on both summers. Do NOT scale down the
day jump for summer: it is still positive in both summers, and the weak 2027 summer comes down to one month, so this
would be a recent-window flip. Expect less from the jump this summer (~+1–5k/d instead of +7–9k/d) and rely on the night
jump plus whichever solar/MM work passes elsewhere.
