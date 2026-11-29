# s_legs_audit pre-registration (written before any tweak result was seen)
Base: re-simulated live legs (S_hat beta 0.025 where logged, shape14x2, day jump 80·z·w(h), night 00-05 jump 40·z) +
residual (actual net − reconstructed legs) held fixed. Linear-impact proxy K 0.0195 and 0.03, clip to era cap.
Tweaks (increment vs base, judged on summer 2026, summer 2027, spring 2028 separately):
- T1 shape window 7 d in Mar–May delivery months, 14 d otherwise.
- T2 seasonally adaptive jump scale: z = (J − 300)/sd60, sd60 = std of J over the 60 days ending D−1 (gate-known), floor 1000.
- T3 shape window 7 d in Apr–Sep, 14 d otherwise.
No other configs. Placebo (circular day shift) for anything passing.
