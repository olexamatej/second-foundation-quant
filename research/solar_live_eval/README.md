# solar_live_eval: live verdict on the solar-geometry term in v2rs (c4962e2), 2026-11-28

**Verdict: ROLLBACK (recommendation only, nothing deployed).** Both pre-registered rules fire on the live sample
(01-29..05-12, 104 days):
- **Flip-hour hit rate 36.6 % on 134 flipped hours** (binomial p = 0.001 vs 50 %).
- **Δ(ON − OFF) = −473 €/day, t = −1.72 at the live 20 MW** (60 MW: −1,058, t −1.37; 180 MW: −897, t −0.45).

The post-deploy window alone (14 days, 20 flipped hours) is too short to decide on its own, but it points the same
way: Δ < 0 at all sizes, flip hit rate 5/20.

## What was run
- `build.py`: rebuilds the live v2rs inputs for each day. It builds the brief as `research/thermal_feeds/live.py`
  does, calls `v2r.predict(physical_solar=True)`, and computes the drift with `core_b.shift` (K = 0.5). From 03-20
  the drift uses the live Ŝ store (`v2rb_shat.jsonl`, which starts 03-15); before that it uses the rebuilt store.
  The bias comes from `v2rd.bias` over the live D̂ store. OFF Ŝ = Ŝ_v2r + drift. ON Ŝ = OFF + solar adjustment.
- `evaluate.py`: the live limit is 1 order per side per product (every live round has 24 orders), so the v2rs
  path is exactly `v2.ladder`. For each hour, our live order is removed from the live DA curve (all teams' orders),
  the counterfactual order is added, and `bot/impact.clear_with_order` re-clears the curve to give the DA price and
  our fill. Realised = live realised + 0.028·(our live net position) − 0.028·(counterfactual net position).
  PnL = side·fill·(realised − DA). Caps are 20 MW (live), 60 MW and 180 MW. Days run from 01-29, the date the live
  bot started getting feeds.
- Data: snapshot `/tmp/sfx/snapI` (copied from the VM 21:55 UTC, read-only), cached curves to 05-15, feeds to 05-12.
  The binding limit is the feeds, so the post-deploy window is **04-29 (rev 2, 21:27:45) .. 05-12 = 14 days**.
  Retro = 01-29..04-28 (90 days).

```
.venv/bin/python research/solar_live_eval/build.py     # ~12 s -> out/hours.parquet (01-01..05-12)
.venv/bin/python research/solar_live_eval/evaluate.py  # -> out/{summary,monthly,flips,reproduction,hours_settled}.csv
```

## Reproduction (all checks pass)
| check | result |
|---|---|
| rebuilt Ŝ_v2r vs live Ŝ store | n = 1416 h, max \|Δ\| = **0.0000** |
| live curve with our live order put back, re-cleared | DA max \|Δ\| 0.28 €/MWh, fill max \|Δ\| 0.0006 MW (n = 2496 h) |
| **post-deploy live books vs ON** (14 d, 336 h) | side **100 %**, limit max \|Δ\| **0.03 €** (mean 0.01) |
| pre-deploy live v2rs books (03-29..04-28) vs OFF | side 100 %, limit max \|Δ\| 2.31 €, falling to 0.03 by 04-22 (early D̂ store seeding moves only the bias, never the side) |
| post-deploy live books vs OFF (control) | side 94 %, limit max \|Δ\| 17.4 €. The bot really did trade ON after the deploy |

Confounders: the fuel overlay (8dab5a8) first shows up at sim day 2025-05-24 (`fuel_anchor` in bot.jsonl, still
"warming"), which is after all the data used here, so it is not active on any evaluated day. The SF_V2RB_K guard
(85af36f) does not matter because K = 0.5 live and the script asserts it. Before 03-29 the live strategy was v2/v2rb,
so those retro days are a counterfactual v2rs, but OFF and ON are paired against the same curve and the same realised
price.

## Daily Δ(ON − OFF), €/day
| MW | period | days | OFF €/d | **Δ €/d** | **t** | % days + | % days − |
|---|---|---|---|---|---|---|---|
| 20 | retro (01-29..04-28) | 90 | 5,123 | −438 | −1.47 | 34 % | 46 % |
| 20 | **post-deploy** | 14 | 2,196 | −696 | −0.97 | 36 % | 43 % |
| 20 | **all live** | 104 | 4,729 | **−473** | **−1.72** | 35 % | 45 % |
| 60 | retro | 90 | 13,495 | −861 | −1.04 | 42 % | 46 % |
| 60 | post | 14 | 5,306 | −2,322 | −1.07 | 57 % | 36 % |
| 60 | all | 104 | 12,393 | −1,058 | −1.37 | 44 % | 44 % |
| 180 | retro | 90 | 25,799 | −488 | −0.23 | 44 % | 47 % |
| 180 | post | 14 | 1,712 | −3,527 | −0.53 | 50 % | 43 % |
| 180 | all | 104 | 22,557 | −897 | −0.45 | 45 % | 46 % |

(The remaining days are ties: ON and OFF trade identically.)

## Hours 09–15 UTC vs the other hours (ON − OFF, all live days)
| MW | 09–15 Δ €/d (t) | other hours Δ €/d (t) |
|---|---|---|
| 20 | −326 (**−1.95**) | −147 (−0.84) |
| 60 | −893 (**−1.91**) | −165 (−0.34) |
| 180 | −1,464 (−1.12) | +567 (+0.51) |

The loss sits in the solar window, which is exactly where the term is largest. In 09–15, only 18–27 % of days are
positive.

## By month (ON − OFF, €/day, t)
| month | days | 20 MW | 60 MW | 180 MW |
|---|---|---|---|---|
| 2025-01 (29–31) | 3 | +123 (0.17) | +2,028 (0.69) | +11,042 (1.56) |
| 2025-02 | 28 | −482 (−1.03) | −872 (−0.66) | +87 (0.02) |
| 2025-03 | 31 | −510 (−0.72) | −970 (−0.50) | −1,360 (−0.30) |
| 2025-04 | 30 | −315 (−1.05) | −800 (−0.95) | −1,025 (−0.42) |
| 2025-05 | 12 | −896 (−1.09) | −3,135 (−1.27) | −4,662 (−0.60) |

Every month from February on is negative at 20 and 60 MW, and the loss grows into May. That fits `sf-solar-spring`,
where the Ŝ calibration in the spring 09–15 window was inverted. At 180 MW the 3 January days alone carry
+11k/day, which is why the 180 MW total is the weakest of the three sizes.

## Flip hours (sign ON ≠ sign OFF)
| book | period | flipped h | ON hit rate | flips/day | share in 09–15 |
|---|---|---|---|---|---|
| ON | retro | 114 | 38.6 % (p = 0.009) | 1.27 | 40 % |
| ON | post | 20 | 25.0 % (p = 0.02) | 1.43 | 20 % |
| **ON** | **all live** | **134** | **36.6 % (p = 0.001)** | 1.29 | 37 % |

Sign accuracy over all hours: OFF 0.600 vs ON 0.585 (post-deploy: 0.586 vs 0.557). corr(adj, spread − Ŝ_OFF) =
−0.002, so the adjustment explains none of the live residual. Live, the term flipped about 1.3 hours/day, fewer than
the 2–4 seen in the dev check.

## Placebo: geometry shifted ±2 h within the day (np.roll over the 24 h)
| MW, all live | ON Δ (t) | shift −2 h Δ (t) | shift +2 h Δ (t) |
|---|---|---|---|
| 20 | −473 (−1.72) | −539 (−1.97) | −444 (−1.40) |
| 60 | −1,058 (−1.37) | −1,338 (−1.72) | −1,082 (−1.11) |
| 180 | −897 (−0.45) | −1,519 (−0.81) | −1,345 (−0.57) |

The flip hit rate is 39.0 % for the −2 h shift and 43.4 % for +2 h. **There is no gain for the placebo to remove.** The
correctly timed term is statistically indistinguishable from the shifted ones, so live it behaves like noise added to
Ŝ. It flips the side in small-|Ŝ| hours, and there the OFF side was right about 63 % of the time.

## Variants tried (honest count)
- **Primary:** 1 test (ON vs OFF) × 3 sizes × 2 periods (retro / post), plus 2 placebo shifts. Breakdowns (hour
  block, month, flips) are cuts of the same run. One settlement model (0.028 €/MWh per MW in both directions, n = 1 as
  live). Nothing was tuned.
- **Second window:** the first run also included 01-01..01-28, because cache_feeds exists from 01-01 even though the
  live bot did not get feeds then. On that 132-day window the result is weaker but has the same sign: 20 MW Δ −323
  €/day, t −1.45; flip hit rate 40.6 % on 155 hours (p = 0.012). So the flip rule fires on both windows. The Δ rule
  fires only on the in-scope window (01-29+).
- I did not run a 10-order v2rs split. Live is 1 order/product, so the split is not the live path.

## Limits
- The post-deploy window is 14 days and 20 flipped hours, which alone is below the brief's ≥ 30-hour threshold. The
  verdict rests on the pooled live sample. That is valid because the geometry is deterministic and gate-legal (its fit
  ends 2024-01-01), so the retro days are not in-sample for it.
- Others' fills are held fixed when we swap our order. Realised impact is the linear 0.028 €/MWh per MW.
- The cached curves/feeds end 05-15/05-12. Live is now at 05-27. Extending the window needs a new GET-only fetch
  (`research/scripts/live_impact/fetch.py`), which this task did not allow.
- The history 60/180 MW gate is run by "SF A" and is not duplicated here.

## Rollback (if the operator agrees; not done by this agent)
See note `sf-solar-geometry-deploy`: `git revert c4962e2` but keep the 85af36f K guard (resolve the conflict in
`strategy_v2rb.py` so `if K == 0.0: return v2rd.decide(...)` stays), run `deploy/vm-sync.sh`, and restart right after
a submit.
