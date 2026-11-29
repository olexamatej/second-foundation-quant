# sf_r4_cr: does crowd arbitrage explain the lost 60 MW edge? VERDICT: KILL (live-only evidence)

Read-only. No orders, no sf-* services, no API calls (curves already on disk up to 2026-01-27; no newer curves fetched).
Scripts: `build.py` (decode crowd per hour → `out/hours.parquet`, not committed; rebuild in ~35 s), `analyse.py` → `out/analyse.txt`,
`robust.py` → `out/robust.txt`, `cands.py` → `out/cands.txt`.

**Crowd measure.** For each released live curve 2025-05-16..2026-01-27 (257 d), `research/orders_decode/decode.extract_day` gives the
decoded team steps (limit, market sells, merged buys; `ambig` excluded). `crowd = decoded team net − our logged fill`, in MW/h, with + meaning long.
- Hidden market buys at 1200 merge with load and are missed. As a check I also used `xcap = demand@1200 − load forecast`; results do not change.
- **Validity:** within day, DA rises with crowd by +0.013 (t 3.2, 60a) and +0.023 (t 7.3, 60b). The measure sees the mechanical DA impact, so it is not noise.
- Ŝ and the spread come from `data/shat_full.parquet`.
- Phases: 20 MW 05-16..07-30 (76 d); 60a 07-31..10-31 (93 d); 60b 11-01..01-27 (88 d).

## 1. The crowd is the consensus. It does not eat the spread.
| | 20 MW | 60a | 60b |
|---|---|---|---|
| mean crowd / \|crowd\| MW/h | −167 / 194 | −76 / 363 | −30 / 402 |
| agree with sign(Ŝ), hourly | 0.73 | 0.78 | 0.78 |
| corr(day-mean crowd, day-mean Ŝ) | +0.78 | +0.79 | +0.75 |
| persistence of day mean, corr(D, D−1) | 0.55 | 0.36 | 0.56 |
| **K hour level, spread ~ Ŝ + crowd + day FE** | +0.059 (t 3.0) | +0.008 (0.9) | +0.006 (0.9) |
| **K day level, spread ~ Ŝ + crowd** | −0.007 (−0.1) | −0.000 (0.0) | +0.002 (0.1) |
| same as above with total = crowd + ours | −0.007 | −0.003 (−0.2) | +0.001 (0.1) |
| naive: day (spread − Ŝ) ~ total | −0.063 (−1.7) | **−0.030 (−3.2)** | **−0.030 (−2.9)** |
| same with Ŝ as a control | −0.007 | −0.003 (−0.2) | +0.001 (0.1) |

- The hypothesis needs K ≈ −0.02 (−0.028 including the DA part).
  - Hour level, pooled 60 MW: K = +0.006 ± 0.005. That rejects −0.02 by more than 5 SE.
  - Day level: +0.001 ± ~0.01, which rejects it at about 2 SE.
- **Why earlier work found an "impact" of about −0.02:** it is the naive row. The crowd is roughly 16·Ŝ, and the spread responds to Ŝ with slope ~0.1, not 1. So the Ŝ error regressed on crowd picks up the Ŝ over-prediction. Once Ŝ is a control the coefficient is 0. This likely also contaminates live_impact's −0.0205 at 60 MW and crowd_mech's −0.03..−0.045; that is a hypothesis I did not re-run.
- **Direct test: within each |Ŝ| bucket, the edge *rises* with the crowd on our side.** Impact predicts that it falls. The table shows 60 MW hourly sign(Ŝ)·spread by tercile of crowd·sign(Ŝ):

| \|Ŝ\| | crowd against/low | mid | crowd with us/high |
|---|---|---|---|
| <10 | +0.41 (−285 MW) | −0.68 (+98) | −2.17 (+485) |
| 10–25 | +0.20 (−24) | +0.66 (+361) | **+3.53 (+687)** |
| 25+ | +4.80 (+221) | +8.32 (+510) | **+12.21 (+773)** |

  Regressing edge on crowd·sign(Ŝ) with bucket FE gives +0.001 (t 0.2).
- The impact-implied cost at K = −0.02 is −8..−10 €/MWh at |Ŝ| ≥ 15, which has about the size of the lost edge. That match is the only support for the hypothesis. It is a one-time phase break and cannot be told apart from anything else that changed at 07-31. Within-phase variation in crowd is large (sd 314–353 MW day mean) and shows no cost.
- **Lost edge by bucket (60a → 60b):** 15–25: +2.2 → +2.6; 25+: +8.2 → +8.6; 6–15: −2..−3 → +3..+4. 60b is less bad than 60a, but crowd on our side is the same or larger in 60b (408/513 against 404/483).

## 2. Gate-legal candidates (live 60 MW, 07-31..02-16, 191 d, A = ..10-31 (91 d), B = 11-01.. (100 d))
**PROXY:** hourly PnL = q·spread, where q = our logged net fill under the H13 book as traded. Alternatives change only the sign or size of q.
- This ignores the DA re-clear (own impact 0.3–0.5k/day, sf_r2_k1).
- **I did not run the sf_re_re6 re-clear.** The proxy deltas are far from the bar, so the re-clear would not change any verdict.
- Base proxy: A −409/d, B +1303/d.

| candidate | A Δ €/d (t, ex5) | B Δ €/d (t, ex5) | passes? |
|---|---|---|---|
| cut \|Ŝ\|<13 (q = 0) | +3715 (2.14, +1167) | −369 (−0.30, −1938) | no: B negative |
| flip \|Ŝ\|<13 (contrarian) | +7430 (2.14, +2335) | −738 (−0.30, −3876) | no |
| half size \|Ŝ\|<10 | +1523 (2.22, +548) | −246 (−0.58, −724) | no |
| cut \|Ŝ\|<6 | +2421 (2.60, +927) | −341 (−0.60, −999) | no |
| level shrink Ŝ' = 0.5·daymean + shape | −111 (−0.11) | +436 (0.47, −783) | no |
| level removed (shape only) | −2148 (−0.76) | +2294 (0.80, −1472) | no |
| **WF Ŝ_eff = Ŝ + K̂·crowd_hat, day K̂** (A→B / B→A) | OOS +2598 (1.37, −59) | OOS +467 (0.14, −4414) | no |
| WF, hour K̂ | OOS +443 (2.40, +99) | OOS +85 (0.91, −70) | no (B t < 2) |
| WF, fixed K = −0.02 | OOS +1350 (2.05, +276) | OOS +375 (0.36, −1154) | no (B t 0.36, ex5 < 0) |

- crowd_hat = c0 + c1·Ŝ + c2·crowd(D−1, same hour). The D−1 curve is released at D−1 12:00, which is the gate for D. Fitted c1 = 15–17 MW per €, c2 = 0.17–0.20.
- The fitted K̂ is never significant: day level −0.03..−0.04 (t −0.5); hour level −0.004 / +0.008.
- **Every "less confidence at small |Ŝ|" variant wins only in A.** A is the 07-31..08-28 strongly long market, where our small-|Ŝ| shorts lost. All of them lose in B.
  - That is a regime effect, not crowd. It matches the earlier 60a edge of −2..−3 at |Ŝ| 6–15, which is positive in 60b.

## 3. Live-only acceptance rule (proposed) and result
All four must hold:
1. Fit on one live 60 MW half, evaluate on the other, in **both** directions.
2. Paired daily t ≥ 2 on **each** held-out half.
3. ex-top-5 > 0 on each held-out half.
4. Both halves positive.
- Add a re-clear check with the H13 book on the base curve before any deploy.
- The rule is necessarily live-only: history has no crowd. Label it Tier "L" (live-only). It is weaker than Tier A/B.
- **Result: no candidate passes.** The best is the fixed K = −0.02 walk-forward: B→A t 2.05, but A→B t 0.36 with ex5 −1154. The best threshold rules fail B.

## Candidates (ranked) and tier
1. None deployable. **KILL crowd arbitrage as the explanation.** The crowd agrees with Ŝ, and more crowd on our side means *more* edge, not less.
2. For whoever continues: the 60 MW loss is in Ŝ's skill itself, b 0.65 → 0.28. Check what changed in the Ŝ inputs or the market rules at 07-31. Do not attribute it to crowd impact.
3. Methodological: regressing the Ŝ error on crowd or our flow without an Ŝ control produces a spurious K ≈ −0.02 to −0.03. Re-check the live K_real estimates (live_impact, crowd_mech) with Ŝ as a control before relying on K0 = 0.0195's "realised" part.

Caveats:
- Decoded crowd misses hidden 1200 buys and excludes ambiguous steps (145–231 MW/h at 60 MW). That attenuates K but cannot flip its sign. The xcap check is null.
- Curves end at 2026-01-27; B uses spreads to 02-16 with crowd(D−1) missing after 01-28 (cr1 coverage 0.90).
