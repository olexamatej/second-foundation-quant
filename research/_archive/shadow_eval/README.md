# shadow_eval: live counterfactual evaluator for ladder candidates

Purpose: judge a candidate book on fresh live rounds without deploying it. For each live day, the script
reconstructs the live book's inputs (Ŝ, limit reference). It removes all our live tranches from that day's live DA
curve (all teams' orders), adds the candidate's tranches, re-clears with the multi-order version of
`bot/impact.clear_with_order`, and settles the result against the live realised price.

## Pre-registered decision rule (written 2026-11-28 23:05 UTC, before any result was looked at)
Candidates: **A** = live v2rs (K_REAL 0.0195, +20 € on half the book). **B** = v2rb (no +20, `SF_V2RS_OFF=0`).
**C** = v2rs with K_REAL 0.010. **D** = v2rs with K_REAL 0.028.

Evidence: the paired daily Δ(X − A) in €/day, on live days whose strategy is `v2rs*`. It is computed at the
**60 MW / 10-order** and **180 MW / 10-order projections** on the live curves, for each realised-side self-impact
K ∈ {0.0087, 0.0195, 0.028} €/MWh per MW.

**Switch A → X only if all of the following hold:**
1. t ≥ 2.5 and Δ > 0 at **both** 60 and 180 MW, **at every K**: all 6 cells (2 sizes × 3 K).
2. Δ stays > 0 after dropping X's top-5 days, in every one of those cells.
3. Where there are actual-limit rounds with ≥ 10 days at that size (60 MW / 10 orders from 23:00 UTC), Δ at the
   actual limits is not negative at any K.
4. If more than one candidate passes, choose the one with the larger minimum t over the 6 cells.

Otherwise **keep A**. The report always gives the months +/− count. A pass here is only the live half of the
AGENTS.md gate; the history sign check (2023-07..2024-12) still has to be run before deploying.
20 MW actual-limit results are reported but are not decision evidence (AGENTS.md). At 1 order, B ≡ A by
construction (`v2rs.ladder` falls back to `v2.ladder` for n < 2).

## Method
- **Live inputs** (`$SF_SNAP`, default `/tmp/sfx/shadow`, copied read-only from `sf-vm:…/runs/live/`):
  `pnl.jsonl` (the last non-voided revision per day: tranches, fills, DA, realised), `v2rd_dhat.jsonl` (the live D̂
  store), `bot.jsonl` (fuel-anchor mode and sides per day), and `fuel_anchor.json` (base vs fuel limit per changed
  tranche, last 28 days).
- **Limit reference.** ref = D̂_store + bias, where bias = `bot.strategy_v2rd.bias` over the live D̂ store and the
  DA that was known at the gate. On a side where the fuel anchor was active, ref moves by (fuel − base) from
  `fuel_anchor.json`. Day-sides that were fuel-active but have no record are dropped.
- **Ŝ.** On uncapped hours (q < cap), |Ŝ| = 2·0.0195·q exactly and ref is read off the live limits. That gives an
  independent check of the D̂ + bias rebuild. On capped hours, |Ŝ| is solved from the live limits given ref.
  Ŝ already contains everything live adds (drift, wind, thermal, solar while it was on), so A, B, C and D differ
  **only** in the ladder. They are produced by the real `bot.strategy_v2rs.ladder`, with `v2.K_REAL` and
  `v2rs.OFF` set per candidate.
- **Settlement.** Remove all our live tranches from the curve, add the candidate's tranches, and clear. Fills
  strictly in the money fill fully; marginal tranches fill pro rata with the step, as in
  `bot/impact.clear_with_order`. DA impact comes **only** from the re-clear. Realised' = realised_live +
  K·net_live − K·net_cf, with K the **realised-side** self-impact only.
- **Audit fix vs `research/solar_live_eval`.** That evaluator re-cleared the DA *and* moved the realised by
  0.028·net. Since 0.028 = K_real 0.0195 + K_DA 0.0087 (`research/live_impact`), the DA part was counted twice.
  Here the realised gets only the realised-side K. 0.0195 is the central value; 0.0087 and 0.028 are the
  sensitivity bounds.
- PnL = Σ_tranches side·fill·(realised' − DA').

## Rerun (one command)
```
research/shadow_eval/run.sh          # scp live logs (read-only) -> /tmp/sfx/shadow, then evaluate
```
Curves are read from `data/orders_decode/curves/` and `research/scripts/live_impact/cache/`. Days without a curve
file are skipped and listed. Fresh curves need the GET-only `research/orders_decode/fetch.py` (API key). The 60 MW /
10-order rounds start at 23:00 UTC. Outputs go to `out/{summary,reproduction,daily}.csv`, and the console prints
the report.

## Results (run 2026-11-28 23:20 UTC, live days 2025-03-29..07-28 with curves: 121 days, 2,904 h)
Skipped: 06-01 (the fuel anchor was active but no `fuel_anchor.json` copy covers it). 07-29..08-11 have no curve
file yet: their books were reproduced but not settled. So **no actual-limit 60 MW day is settled yet**, and rule 3
is vacuous for now.

**Reproduction of A (live v2rs):**
| check | result |
|---|---|
| curve with the live tranches put back, re-cleared | DA max \|Δ\| 0.0000 €, fill max \|Δ\| 0.0005 MW (3,240 h) |
| uncapped hours: rebuilt D̂ + bias vs ref read off the live limits | n 145, max \|Δ\| **0.009 €** (DA of D−1 00–11 h known at the gate; a 2-day lag gives 2.98 €, so that is rejected) |
| A vs live, 20 MW / 1 order (2,952 h) | side **100 %**, MW max \|Δ\| 0.000, limit max \|Δ\| **0.000 €** |
| A vs live, 60 MW / 10 orders (288 h, 12 days, from 07-31) | side 100 %, tranche count 100 %, MW max \|Δ\| 0.000, limit max \|Δ\| **0.010 €** |

On capped 1-order hours, Ŝ is solved from the live limit, so the 20 MW limit match is partly by construction. The
independent evidence is the uncapped D̂ + bias check (≤ 0.009 €) and the 10-order books, which test the whole v2rs
split structure.

**Paired daily Δ(X − A), €/day (t), 121 days.** K = realised-side self-impact. Months: +/− of 5.
| setting | K | A €/d | B Δ (t) | C Δ (t) | D Δ (t) |
|---|---|---|---|---|---|
| 20 MW/1 actual | 0.0195 | 4,505 | 0 (≡ A) | −5 (−0.21) | −14 (−0.73) |
| 60 MW/10 proj | 0.0087 | 12,844 | −230 (−0.57) | −5 (−0.05) | −80 (−0.91) |
| 60 MW/10 proj | 0.0195 | 12,361 | −180 (−0.45) | −23 (−0.23) | −66 (−0.74) |
| 60 MW/10 proj | 0.028 | 11,981 | −141 (−0.35) | −36 (−0.37) | −54 (−0.61) |
| 180 MW/10 proj | 0.0087 | 31,329 | −513 (−0.39) | +544 (0.76) | −386 (−0.66) |
| 180 MW/10 proj | 0.0195 | 26,368 | +19 (0.01) | +54 (0.08) | +63 (0.11) |
| 180 MW/10 proj | 0.028 | 22,464 | +438 (0.33) | −332 (−0.46) | +416 (0.71) |

Drop-top-5 is negative in every projected cell for every candidate (B −662..−2,423, C −143..−1,105,
D −154..−1,102 €/day). Months +/−: B 1–2/3–4, C 3–4/1–2, D 2/3. The full grid is in `out/summary.csv`.

**Verdict (pre-registered rule): keep A.** No candidate reaches t ≥ 2.5 in any cell (max |t| 0.91). The sign of
each Δ flips with K, and no candidate survives drop-top-5. B (dropping the +20 €) costs 141–230 €/day at
60 MW. Rerun once the 60/180 MW curves are cached.
