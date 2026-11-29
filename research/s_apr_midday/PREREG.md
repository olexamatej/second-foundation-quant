# PREREG (written after the leg attribution, before any fix result)
Increment over logged live net, midday 08-15 UTC only, market-order dq at 180 MW (R2 60 MW days dq/3), exact curve re-clear
(research/rhat_mm_verify harness via research/t_summer_solar/reclear.py, k 0.02/0.028) on summer 2026 + summer 2027; linear proxy K 0.0195/0.03
on 2028-01-01..04-25 (r3new.csv). sh14/sh28 = mean(spread - day mean) per hour over the 14/28 days ending D-2.
b3 = mean 08-15 solar err (realised - da_view, GW) over D-4..D-2; b14 = same over D-15..D-2.
- F1 SHCAP20: dq = clip(2*sh14, ±20) - 2*sh14
- F2 SHFLIP:  dq = -2*sh14 on days with sign(b3) != sign(b14) and |b3| >= 0.3 GW (else 0)
- F3 SH28MID: dq = 2*(0.5*sh14 + 0.5*sh28) - 2*sh14 = sh28 - sh14
Pass: Tier A or Tier B (combined z >= 2 over the two summers) AND positive on both summers. Placebo (circular day shift) only if pass.
