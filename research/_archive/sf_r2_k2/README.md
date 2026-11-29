# sf_r2_k2: does the ladder's K0 (0.0195) matter? A+H13 with K0 varied, and size K split from spacing K

**Verdict: no.** None of the variants passes Tier A or Tier B. A lower K0 (0.002–0.012, the values re6 measured)
is slightly negative on history at engine K ≥ 0.02 and on live. The best combined result is a *wider* spacing,
kp = 0.03 (z 1.24), which also fails. Keep K0 = 0.0195.

## Why the effect is small (mechanics)
- **Size.** q = min(cap, |Ŝ|/2K0) is below the cap only when |Ŝ| < 2·K0·cap. At K0 = 0.0195 that means |Ŝ| < 2.34 at 60 MW
  (1.0% of live 60 MW hours) and |Ŝ| < 0.78 at 20 MW (0.0%). Lowering K0 can therefore only change size in about 1% of
  hours, and in practice it changed q in 0.2% of hours. Size is already at the cap almost everywhere.
- **Spacing.** The rung step is 2·K0·q/m. On each 30 MW half (m = 5) that is 0.234 € at 0.0195, 0.092 € at 0.0077 and
  0.024 € at 0.002, so the whole passive ladder moves by under 1 €. Fills changed in about 2.3% of hours.
- Raising K0 (0.05 or 0.08) is really |Ŝ|-scaled sizing: q drops below the cap for |Ŝ| < 6 or |Ŝ| < 9.6, which affects
  11% or 23% of hours. That is the S13/S21 family that re6 and the brief already rejected.

## Method
- `kbooks.py`: the H13 book with the size K (ks) and spacing K (kp) as separate parameters, named `H13_<ks>_<kp>`.
  `H13_0.0195_0.0195` matches `research/sf60_fills/books.py` 'H13' exactly on history; `analyse.py` asserts this.
- `hist.py`: `research/sizing/evaluate.py` over 550 d at 60 MW/10. The engine's own impact (`--kreal`, clear_book on
  the history curves) is fixed at 0.0087, 0.02 or 0.028 while only the book's K0 varies.
- `live.py`: the re6 re-clear. For each traded hour we strip our logged orders from the released curves, take Ŝ from
  the v2rb_shat logs, and recover D̂ from the logged book. We keep the hour only if the rebuilt base book reproduces the
  logged prices to ≤0.011 € and the logged volumes to ≤0.002 MW. Kept: **4703 h, 232 days (76 at 20 MW, 156 at 60 MW),
  2025-05-16..2026-01-27**. Dropped: 726 h (no Ŝ log, kguard/night caps that do not rebuild, or no matching round, e.g.
  10-30..11-08). On kept hours the re-clear reproduces the logged DA to ≤5e-5 € and the logged PnL to ≤0.04 €/h.
  Realised' = realised − kr·(net_alt − net_logged), kr ∈ {0, 0.02}; the two give the same ranking. The baseline uses the
  H13 rule on all days. No new curves were fetched (the local curves reach 2026-01-25, the logs 01-28).
- The k1 re-measure of K had not landed by the deadline. The grid 0.002–0.08 brackets every plausible value.

## Key table: paired daily Δ vs A+H13 (ks = kp = 0.0195), €/day (t), ex-top-5
History base: 14.4k/day at engine K 0.02. Live base: 2.69k/day at 60 MW, 3.57k/day at 20 MW.

| variant (ks_kp) | hist engK 0.0087 | hist engK 0.02 | hist engK 0.028 | live 60 MW (kr 0) | live 20 MW | live Aug–Oct | live Nov–Jan | z (hist .02, live 60) |
|---|---|---|---|---|---|---|---|---|
| 0.002_0.002 | +43 (0.55) −21 | −4 (−0.05) −67 | −37 (−0.47) −99 | +15 (0.22) −77 | −24 (−0.62) | −90 (−1.15) | +113 (1.06) | +0.12 |
| 0.004_0.004 | +20 (0.29) | −21 (−0.30) −76 | −50 (−0.71) | −4 (−0.06) −80 | +2 | −102 (−1.41) | +89 (0.93) | −0.25 |
| 0.0077_0.0077 | +16 (0.30) | −14 (−0.25) −55 | −36 (−0.64) | −15 (−0.29) −80 | +10 | −111 (−1.81) | +75 (0.93) | −0.38 |
| 0.012_0.012 | +6 (0.17) | −14 (−0.38) −43 | −27 (−0.76) | −13 (−0.37) −58 | +2 | −92 (−2.09) | +61 (1.14) | −0.53 |
| **0.03_0.03** | −4 (−0.11) | **+22 (0.56) −12** | +41 (1.03) +7 | **+33 (0.79) −17** | −7 | +57 (1.27) | +8 (0.11) | **+0.95** |
| 0.05_0.05 | −72 (−0.71) | +5 (0.05) −77 | +58 (0.58) | +116 (0.79) −74 | −46 | +423 (2.15) | −185 (−0.87) | +0.59 |
| 0.08_0.08 | −388 (−2.20) | −239 (−1.36) −374 | −134 (−0.76) | +436 (1.39) +35 | −76 | +1068 (2.15) | −170 (−0.44) | +0.02 |
| spacing only 0.0195_0.002 | +10 (0.40) | +3 (0.11) −21 | −2 (−0.09) | −22 (−0.36) −95 | −24 | −90 (−1.15) | +42 (0.48) | −0.18 |
| spacing only 0.0195_0.0077 | +0 (0.02) | −4 (−0.24) −21 | −7 (−0.42) | −44 (−0.97) −93 | +10 | −111 (−1.81) | +18 (0.28) | −0.86 |
| **spacing only 0.0195_0.03** | +5 (0.38) −9 | **+9 (0.72) −5** | +12 (0.96) −2 | **+29 (1.04) −13** | −19 (−0.87) | +13 (0.43) | +45 (0.95) | **+1.24** |
| size only 0.002_0.0195 | +41 (0.53) | +2 (0.02) −61 | −26 (−0.33) | +38 (1.17) ±0 | 0 | 0 | +73 (1.17) | +0.84 |
| size only 0.0077_0.0195 | +16 (0.31) | −9 (−0.17) −48 | −27 (−0.51) | +30 (1.22) ±0 | 0 | 0 | +60 (1.22) | +0.74 |
| size only 0.03_0.0195 | −11 (−0.29) | +12 (0.30) −23 | +28 (0.71) −7 | +4 (0.11) −44 | +12 (1.62) | +36 (1.05) | −30 (−0.52) | +0.29 |

The live 60 MW column is the paired t over 156 days. The kr = 0.02 live numbers differ from kr = 0 by ≤ 10 €/day (see
`out/analyse.txt`). The full output is in `out/analyse.txt`.

## Size vs spacing decomposition (live, all kept hours, € total over 232 days)
| coupled K0 | ΔPnL from size (hours where q changed) | ΔPnL from spacing (other hours) | net |
|---|---|---|---|
| 0.002 | +5.7k (0.2% of hours, ≈ 9 h) | −5.2k | ≈ 0 |
| 0.0077 | +4.5k | −6.1k | −1.5k |
| 0.012 | +3.0k | −4.9k | −1.9k |
| 0.03 | +2.8k (3.2% of hours) | +1.8k | +4.7k |
| 0.08 | +63.9k (22.6% of hours) | −1.6k | +62k (but history −239/day, t −1.36) |

- **Lower K0.** The size effect is a handful of hours with |Ŝ| < 2.3 going to the full cap. It is positive on live, but
  it rests on about 9 hours (ex-top-5 = 0) and is noise on history. The spacing effect of a tighter ladder is
  negative on live (−5..−6k) and neutral on history. The two cancel.
- **Higher K0.** The small gain at 0.03 comes from both parts in roughly equal measure. At 0.05/0.08 the size effect
  dominates, and it fails history.
- On live, every lower-K0 variant **loses in Aug–Oct (t −1.2..−2.1)** and gains in Nov–Jan (t +0.9..+1.1). That is a
  regime flip, not a robust edge.

## Ranked candidates (tiers per the R2 brief)
1. **Spacing-only kp = 0.03** (ks stays 0.0195): history +9 €/day (t 0.72, ex5 −5), live 60 MW +29 (t 1.04, ex5 −13).
   Same sign on both, z = 1.24 < 2, ex5 < 0 → **fails Tier B**. It is worth at most +10–30 €/day, which is noise
   against a 2.7k/day base.
2. **Coupled K0 = 0.03**: history +22 (t 0.56), live 60 MW +33 (t 0.79), z 0.95, ex5 < 0 → **fails Tier B**.
3. **K0 = 0.0077 or 0.002 (the measured DA K)**: z −0.38 and +0.12, Aug–Oct live t −1.8 → **fails**. Do not "correct" K0 to
   the measured mean or median.
4. **K0 ≥ 0.05**: this is disguised |Ŝ| sizing. History −1.36 (0.08) and Nov–Jan negative → **fails Tier A**.

**Conclusion.** The ladder's K0 is not a lever. At 60 MW the cap binds in 99% of hours, and the spacing it controls is
under 1 € per half-book. The measured DA K (0.0077) does not need to match K0. K0 no longer acts as an impact model:
it is a sizing threshold plus a cosmetic rung spread.

Run order: `hist.py` (~3 min), `live.py` (8 s), `analyse.py`.
