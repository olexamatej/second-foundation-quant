# sf60_diag/rollback: which config to run in the 180 MW phase

Angle E: a ranked shortlist of at most 3 deployable configs for 180 MW. Each is evaluated the same way on
history (550 d) and on the live days. No new engine: both scripts are thin wrappers around existing harnesses.

## Candidates (fixed before any result was looked at, 2026-11-28 ~23:45 UTC)
| id | config | what changes in the book |
|---|---|---|
| **A** | live `v2rs-kguard-nosolar-wind-level-thermal-nuc` | nothing (control) |
| **B** | v2rb ladder (`strategy_v2rs.OFF = 0`) | no +20 € aggressive half |
| **R** | A with size × 2/3 (cap 120 MW at 180, 40 at 60) | `cap_mw` × 2/3 in every hour |
| **N** | A with night hours halved | `cap_mw` × 0.5 on UTC hours 0–5 and 20–23 |

We do **not** evaluate "overlays off" (wind-level / thermal-nuc) here. Live Ŝ already contains drift + wind + thermal,
and splitting those apart needs a drift-store rebuild that does not fit the 45-minute time box. Existing evidence:
thermal-nuc has history +2,190 €/d at 180 MW (t 3.43, FINDINGS.md) and was live only from 2025-08-29, so it cannot be
behind the 60 MW losses. wind-level is HOLD: live dev +659 €/d (t 2.13), archive −261 €/d (t −1.59, 20 MW).

## Pre-registered decision rule
Use the AGENTS.md gate against A:
- live paired t ≥ 2.5 at the 180 MW/10 projection, at all K ∈ {0.0087, 0.0195, 0.028};
- history Δ ≥ 0 at 180 MW at all K ∈ {0.0087, 0.02, 0.028};
- drop-top-5 > 0 in every one of those cells;
- months +/− reported.

**If no candidate passes all of these, the recommendation is A (no change).** Rank the rest by the minimum live
180 MW Δ over K, and use the history Δ as a sign check only. N is the variant shaped by the live hour pattern
(hours 0–5 and 20–23 lose). That pattern was picked from the same live data, so N needs history Δ ≥ 0 just to stay
on the list. A size cut like R gives up expected PnL to lower variance. Since the score is total € PnL, R ranks
above A only if its €/day Δ is > 0.

## Run
```
research/sf60_diag/rollback/run.sh       # read-only scp of the live logs -> /tmp/sfx/rollback, then both evaluations
```
- `hist180.py`: the `research/sizing/evaluate.py` engine (DA-curve re-clear + realised self-impact) via
  `research/own_impact/sizing180.py` sizers, 2023-07..2024-12, 180 MW/10, K ∈ {0.0087, 0.02, 0.028}.
- `live.py`: `research/shadow_eval/evaluate.py`, whose live Ŝ is inverted from the live limits. Remove our tranches,
  add the candidate's, re-clear with `bot.impact` (multi-order `clear_with_order`), and settle. Projections at
  60/180 MW with 10 orders, plus the actual limits per round.

## Results (run 2026-11-28 ~23:55 UTC)
Live: 158 days settled (2025-03-29..09-03), including **35 actual 60 MW/10 days** (07-31..09-03). 09-04..09-08 had no
curve, and 06-01 was skipped because of a missing fuel record. The A book reproduces live exactly: 60 MW/10 side 100 %,
limit max |Δ| 0.010 €, DA put-back max |Δ| 0.0000. Ignore the "C/D SWITCH-candidate" lines that
`shadow_eval`'s report prints: C and D are not in this candidate set, so those checks pass on empty sets.

**Paired Δ(X − A), €/day (t).** History = 550 d at 180 MW/10, K = realised-side 0.0087 / 0.02 / 0.028.
Live p180 = 158 live days re-cleared at the 180 MW/10 projection, K 0.0087 / 0.0195 / 0.028.
| cand | hist 180 Δ (t) | hist drop-top-5 | hist months +/− | live p180 Δ (t) | live p180 drop-top-5 | live p60 Δ (t) | actual 60 MW (35 d) Δ (t) | 60 MW last-15 Δ |
|---|---|---|---|---|---|---|---|---|
| A | 0 (39.1k / 33.5k / 29.4k €/d) | – | – | 0 (25.5k / 20.9k / 17.2k €/d) | – | 0 | 0 (A 3,444 €/d) | 0 (A −4,373 €/d) |
| B | −116 (−0.19) / +450 (0.74) / +851 (1.39) | −707 / −146 / +252 | 10/8, 11/7, 12/6 | +181 (0.14) / +706 (0.54) / +1,120 (0.85) | −1,541 / −1,027 / −623 | +32..+103 (≤0.26) | +419..+426 (0.42) | +1,930 (2.2) |
| R | −11,082 (−8.6) / −8,135 (−6.4) / −6,049 (−4.8) | all < 0 | 1–2 / 16–17 | −6,711 (−2.3) / −4,095 (−1.4) / −2,036 (−0.7) | all < 0 | −2.8k..−3.3k (−2.6..−3.1) | −735..−993 (−0.4) | +1,720..+1,970 (0.5) |
| N | −6,546 (−8.4) / −4,929 (−6.3) / −3,785 (−4.9) | all < 0 | 0–1 / 17–18 | −2,475 (−1.5) / −1,050 (−0.65) / +71 (0.04) | all < 0 | −1.2k..−1.4k (−2.0..−2.5) | **+2,215..+2,332 (2.35..2.47)** | +2,510..+2,620 (1.9–2.0) |

## Verdict (by the pre-registered rule): **keep A, no change to bot/**
- **N (night halved): KILL.** It wins only on the 35 actual 60 MW days that suggested it (t ≤ 2.47, below 2.5). At
  180 MW it loses 3.8–6.5k €/day on history (0–1 positive months of 18, t −4.9 to −8.4) and loses on the live 180 MW
  projection. The pattern that night hours lose is specific to this window. It is not a structural property.
- **R (size × 2/3): KILL.** It is negative almost everywhere. Cutting size only helps on the last-15 losing days.
- **B (v2rb, OFF=0): HOLD, the closest runner-up.** It is mildly positive on live at 180 MW (t ≤ 0.85) and +1.9k
  €/day on the last 15 days at 60 MW (t 2.2). It fails the gate: live t < 2.5, the history Δ is negative at
  K 0.0087, and drop-top-5 is negative at every live K. It is not a fix for the wrong-sign days: B keeps the same side
  and the same q, and only removes the +20 € on the aggressive half, so it can only shave the loss on adverse days.
- Why the 60 MW phase went bad: the hit rate fell to 0.1–0.3, which means Ŝ has the wrong sign. No ladder or size
  config can fix that. Sizing changes cost more on good days than they save on bad ones (history 550 d, live 158 d).
  The lever is the signal (drift / wind-level overlay), not the book. That is not tested here (see Candidates).

If the team wants B anyway (for example, as a variance argument on the latest regime), it is a one-line env change
on the VM (`SF_V2RS_OFF=0`) or `OFF = 0.0` in `bot/strategy_v2rs.py:28`. It does not pass the gate.
