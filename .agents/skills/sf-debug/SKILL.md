---
name: sf-debug
description: "Triage a surprising result in order: measurement, where it loses, what the forecast misses, execution, then the premise. Use on an unexpected Δ, `[Δ=0 NOT IDENTICAL]`, or `FRAGILE` / `UNSTABLE` in `diagnose`."
---

# sf-debug

Order matters: a wrong measurement makes every later step fiction. Stop at the first step that explains the surprise.

1. **Measurement.** Did the number change because the scorer, data or split changed? `selfcheck` PASS; data fingerprint equal (`diagnose` refuses otherwise); all flags off prints `[IDENTICAL]`. `[Δ=0 NOT IDENTICAL]` = a flag leaks into the base path. `ledger` shows crashes, timeouts and causality failures the leaderboard hides.
2. **Where we lose:** `diagnose <base> <cand>`.

   | Line | Pattern | Means |
   |---|---|---|
   | Drop-top-5 | `FRAGILE` | gain lives in 5 days → reject or explicit regime flag |
   | Half-split | `UNSTABLE` | sign flips over time → drift; shorter window or regime flag |
   | By Regime | wins one, loses another | two mechanics → two flags |
   | `trimmed_Δ < 0 < raw_Δ` | | outliers carry it; not real |
   | Worst/best 5 | clustered dates | an event (holiday, DST, outage); check the data that day |

3. **What the forecast misses** (Residuals block; only when `y_pred` is a forecast):

   | Signal | Fix |
   |---|---|
   | `bias` ≠ 0, or one dow/hour far from 0 | missing dow/hour term, or level drift → shorter calibration |
   | `|ACF period|` or `|ACF week|` > 0.2 | daily/weekly structure unmodelled → lag one period / one week |
   | ACF1 high | normal for day-ahead (one fit per day), not a bug |
   | `|corr(resid, feature)|` > 0.1 | feature under-used → wrong lag or scaling, too much regularisation, or a missing nonlinearity / hour interaction |

4. **Execution** (bidding problems; these `extras` exist only if the adapter's `score` emits them, as `auction_sim` does):

   | Pattern | Means | Action |
   |---|---|---|
   | many fills, `edge_per_fill ≤ 0` | trading without edge | bid only where edge > fee + buffer |
   | `adverse_sel < 0` | fills on worse hours (auction winner's curse) | condition the bid on expected `C`, shade |
   | `capture` low, `missed_edge` high | edge real, too timid | widen bids/volume on strong signal |
   | `capture` ≈ L1 capture (`oracle_signal`) | signal is not the bottleneck | work on execution (L1 → L2 gap) |
   | gain only in `regime=null` | fewer losses, not alpha | fine, label it an abstain flag |

5. **Attack the premise.** Steps 1–4 clean and still surprised → the hypothesis was wrong, not the code. Name the assumption it rested on (the regime exists, the feature is known in time, the scorer rewards this) and test that assumption directly with one `eval` or one `discover` look.

Exit: one cause, backed by a line of harness output.

**Reply:** cause · the output line that shows it · fix as one flag (then `sf-experiment`), or KILL.
