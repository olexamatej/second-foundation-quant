# Saturday weak-buy limits on Round 2

## Preregistration

The VM writer is inactive. Its available receipts identify `v2rs-kguard-nosolar-thermal-nuc-nolag1`, whose VM v2rs file has no `WEAK_S`. Strategy Lab's current-strategy query returned no reconciled strategy label for the latest indexed days. Use the exact available checked-in proxy from `a878ec9ab809656130dc49b2b58513385cfa062d`, with selector SHA-256 `a7012b2f0c0fec0cd94fea2dc370ce6735fe58ac8fa4de12f3d4eb4bda864886` and original v2rs SHA-256 `cfd1799169ceb52502808e7aa44905752ba9dbea10457d5e141199a4ed502aec`. Its selector retains the H13 weak spread rule, omits 00:00–05:00 UTC products and caps each book at 60 MW. Use the selector's defaults. The model archive is the incumbent's existing fixed recipe. Gate histories and sequential bias state use only captured Round 2 releases from July 31, 2025 onward, filtered by publication capture and simulated gate. Captured opening briefs omit separate forecasts and notices.

Test one default-off v2rs flag, `SF_V2RS_SATURDAY_WEAK_BUY_NO_EXTRA`. For each Saturday UTC product with `0 < s_hat < WEAK_S`, change only the aggressive tranche's extra offset to zero. Hold the forecast, direction, total volume, tranche sizes, and passive limits fixed. The hypothesis is that this skips enough harmful marginal fills to gain about one paired MDE, with gains confined to Saturday buys.

Pin the snapshot before evaluation. Use all matched, complete 60 MW Round 2 days through August 16, 2026 UTC for attribution and viewed-window diagnosis, and August 17 through September 2 UTC for the prospective comparison. Use identical inputs for the frozen incumbent, flag off and flag on. Require equality with the unpatched source when the flag is off, price-only target changes, and prefix invariance. Before the prospective gate, run a viewed-window ceiling that selectively accepts the new limits only when the realised payoff improves. KILL if the observed-window ceiling rules out upside, or if the prospective paired dev gate fails or tags NOISE or WORSE. KEEP for research requires prospective PASS with gains in the predicted regime. A shipping check separately requires fresh actual-book curve re-clearing, all configured impact coefficients, top-five removal, the archive sign check and the relevant cap regimes. This research does not activate the flag.

## Incumbent proxy attribution

Run `20261129T022208Z_dev_round2_transfer_incumbent_160e8e` covers 151 settled days, including 22 Saturdays and 22 Sundays, from 2025-07-31 through 2026-08-16 UTC. [Hourly attribution](h13_attribution.csv) gives the full split by UTC day type, hour and order side.

| Day | Side | Offered MWh | Filled MWh | Wrong-side filled MWh | Wrong-side PnL EUR | Profitable offered MWh that missed its limit |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Saturday | Buy | 11,618 | 5,811 | 3,019 | −110,501 | 2,668 |
| Saturday | Sell | 10,813 | 7,872 | 2,397 | −117,358 | 1,586 |
| Sunday | Buy | 9,929 | 4,599 | 3,258 | −147,550 | 3,169 |
| Sunday | Sell | 12,243 | 9,425 | 4,386 | −224,385 | 1,972 |

The largest Saturday wrong-side buy loss was at 06:00 UTC (−€11,148). For profitable Saturday sells missed because of limits, the largest hours were 21:00, 22:00 and 20:00 UTC. At 11:00 UTC, Saturday sell capacity left unoffered had the largest fixed-price hindsight value (€24,972). There were 181 Saturday and 187 Sunday hours with a negative spread and no sell offer. Hindsight sell capacity includes the selector's deliberately inactive overnight block and assumes a fixed clearing price and full use of the cap. These values measure separate failure modes and can overlap across sides.

The latest exact reconciled VM receipt found was August 6, 2026 and belonged to the pre-H13 `nolag1` policy. The August 8 receipt status was `revision_mismatch`. Current-strategy queries returned a mixed-strategy warning. The hourly results above describe the frozen H13 replay proxy.

## H13 proxy result

The 17 matched prospective 60 MW days spanned 2026-08-17 through 2026-09-02 UTC. This included two Saturdays. Both the August 22 and August 29 execution endpoints returned `unavailable` for accepted-book reconciliation. The comparison used recorded clearing prices and the fixed-price fill rule. The saved summaries share fingerprint `04c3fbbe8b76c1d7`.

- Incumbent `20261129T022222Z_dev_round2_transfer_incumbent_903387` earned €9,752.65 total.
- Flag off `20261129T022351Z_dev_round2_saturday_weak_buy_9ae58d` was identical to the unpatched reference.
- Flag on `20261129T022406Z_dev_round2_saturday_weak_buy_f733af` earned €9,724.41 total. At 06:00 UTC on August 29, it skipped a 0.75 MWh buy worth €28.25. This was the only changed fill.
- The viewed-window oracle `20261129T022334Z_dev_round2_saturday_weak_buy_ceiling_98d811` had upside of €50.07/day versus `20261129T022321Z_dev_round2_transfer_incumbent_f5fcd7` under fixed prices.

```text
GATE[dev]: FAIL vs 20261129T022222Z_dev_round2_transfer_incumbent_903387 | raw_Δ=-1.6615 | trimmed_Δ=+0.0000 | boot_p5=-4.9846 | DM(lag=2) p=0.2983 | risk_adj_Δ=-1.9839 | tail_Δ=+0.0000 | cvar_ok=True(info)
VERDICT: t=-1.08 vs req=1.75 (deflate n=1) | shrink_Δ=-3.4269 (tried #2) | MDE=3.8772  <- NOISE: t below required, do not chase
```

**KILL for the H13 parent.** Nine fresh product books changed. The order audit verified exact prepatch parity with the flag off, that only the aggressive tranche's prices changed in target hours, that forecasts, side and volume were identical, and that prefix truncation preserved earlier orders.

## HB14 portability preregistration

Commit `1b2ef600694d1ccd99ff82e63d0a2e65f082eac7` enables HB14 in the live selector and is newer than the initial pinned H13 proxy. Freeze that exact selector and all its defaults. The selector SHA-256 is `9da818b1e750ec8ec175db1d5258016aa1be7f3e211b10fc1f310d1baf3ae894`. The resolved name is expected to be `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60-hb14`. Use the identical flag code, 17 scoring dates and pinned Round 2 database against unpatched HB14. Repeat the older incumbent attribution with HB14 to match the model being tested. The Aug 17 to Sep 2 outcomes have already been viewed for H13. An HB14 PASS with the predicted Saturday-only gain would be held for untouched data. A failing gate or NOISE kills this fixed transfer. Require the same parity and scope checks as H13. Actual current-writer receipt identity is still unverified, so HB14 is the latest available checked-in proxy.

The HB14 and H13 baselines have the same later-panel PnL at the precision shown by the harness. Check whether the HB14 hourly correction actually reaches emitted orders. If it has no effective later exposures, use the already-viewed earlier window for an additional HB14 diagnostic with the same frozen flag, and report how many Saturday hours had both an hourly correction and a weak-buy trigger. That earlier check does not supply prospective evidence or change the decision rule.

## HB14 portability result

The VM resolved `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60-hb14` with `HOUR_DAYS=14`, `WEAK_S=13` and `WEAK_OFF=10`.

- [HB14 hourly attribution](hb14_attribution.csv) comes from `20261129T022533Z_dev_round2_transfer_incumbent_e4dba9`. On the 22 viewed Saturdays, losing buys filled 3,019 MWh for −€110,501. Limits left 1,586 MWh of offered profitable sells unfilled. On the 22 viewed Sundays, losing buys filled 3,348 MWh for −€158,319, and profitable sell offers left 1,972 MWh unfilled.
- The unpatched later-panel reference was `20261129T022546Z_dev_round2_transfer_incumbent_b2a477`. Flag-off `20261129T022646Z_dev_round2_saturday_weak_buy_33a2cc` was identical to the unpatched books and daily scores. The enabled run was `20261129T022700Z_dev_round2_saturday_weak_buy_afae4b`.
- The enabled HB14 replay changed nine fresh product books. Its only daily PnL difference was again −€28.25 on August 29. Target-only price changes, forecast and volume preservation and prefix invariance passed.

```text
GATE[dev]: FAIL vs 20261129T022546Z_dev_round2_transfer_incumbent_b2a477 | raw_Δ=-1.6615 | trimmed_Δ=+0.0000 | boot_p5=-4.9846 | DM(lag=2) p=0.2983 | risk_adj_Δ=-1.9839 | tail_Δ=+0.0000 | cvar_ok=True(info)
VERDICT: t=-1.08 vs req=1.75 (deflate n=1) | shrink_Δ=-3.4269 (tried #2) | MDE=3.8772  <- NOISE: t below required, do not chase
```

The scope audit found zero later days with an effective hourly HB14 correction. Earlier replay orders had effective per-hour corrections on two days, but none coincided with a Saturday weak buy. Thus this capture verifies the flag's execution through the HB14 selector and its effect under fallback pricing. It supplies no joint exposure to the weak-buy rule and an effective HB14 correction. The two fresh Saturdays lack reconciled accepted books, so the report uses fixed-price fills. The failed dev gate ends the research before the shipping checks.

The earlier HB14 diagnostic `20261129T022752Z_dev_round2_saturday_weak_buy_b1ba27` against `20261129T022533Z_dev_round2_transfer_incumbent_e4dba9` also returned `FAIL / NOISE` over 151 viewed days. It moved mean PnL by −€10.60/day, with t −0.26 versus 1.66 required. **KILL** the frozen Saturday adjustment on the evaluated H13 and HB14 references.
