# Nova v3 dev evaluation

Use the upstream active book at `96e46c4` as control in both rounds, with the original caps and a fresh strategy state per run. The thresholds, window and coefficient cap below are fixed before scoring.

- Cut orders on `|Ŝ| < 25 EUR/MWh`, where `Ŝ` is the final signal passed to the ladder. The Nova exploration sample motivates this threshold.
- Halve each midday BUY tranche from 09 through 14 UTC, rounding down to the volume tick. Keep the original limit prices and affect BUY orders only.
- Fit the F3 deviation from the four-provider auction load blend on the prior 45 days, with at least 14 complete matched days required. Regress the realized spread residual on hour effects, the incumbent signal and the F3 deviation. Apply a half-strength, hour-centered F3 contribution capped at ±10 EUR/MWh. Use only spreads through the gate and observations recorded at earlier gates.
- Restore `SIZE_BETA=0.10` on signals at or above 25 EUR/MWh in absolute value. The upstream selector sets beta to 0.05 and uses no additional volume cap. The replay keeps the caps from each round brief. This tests selective restoration without changing the sizing of weaker signals.

Round 2 tests transfer on all available receipt-verified 60 MW days. Round 3 confirms on receipt-verified 180 MW days from 2027-01-22 onward. Earlier Round 3 data can warm the model. Both rounds use original official opening briefs and forecast vintages issued by gate closure, with the organizer's simulated product-end settlement convention. Scoring strips the final accepted book, validates the original price and fills by adding it back, and scores the complete verified days on the published curves. The comparable baseline is the reconstructed active policy on the same inputs and dates. Receipt parity verifies the clearing inputs. Exact attribution to the historical writer requires original process configuration and order-generation telemetry.

A flag advances only with a clean dev PASS, gain in the expected regime, paired live daily t ≥ 2.5, positive combined results at all three incremental settlement impact settings (0.0087, 0.02 and 0.028 EUR/MWh per MW), a positive result after dropping the five best delta days, and a nonnegative 2023-07 through 2024-12 history comparison. Report positive and negative month counts. Run all comparisons offline on the VM. No select or holdout queries are needed for this study.

## Reproducing the study

On the VM, overlay `replay.py` and `sf_harness/strategies/nova_v3.py` on revision `96e46c4`. Set `SF_NOVA_OFFICIAL` to the continuous official opening/settlement snapshot from 2025-07-31 through 2027-02-23 and `SF_NOVA_FEEDS` to the matching organizer forecast, notice, book and curve exports. Use the official combined snapshot through 2026-12-12 and the December extension through 2027-02-23, keeping the common game and history revision and setting the merged manifest's exclusive stop to 2027-02-24.

```sh
strategy=sf_harness.strategies.nova_v3:strategy
python -m research.nova_v3.replay ablate --problem nova_v3_r2 --strategy "$strategy"
python -m research.nova_v3.replay ablate --problem nova_v3_r3 --strategy "$strategy"
```

## Round 3 result

The 180 MW study matched 33 complete delivery days from 2027-01-22 through 2027-02-23. The reconstructed active policy averaged −€6,595.59 per day at K = 0.02. All comparisons below use the [same active control](../../runs/summary/20261129T034048Z_dev_nova_v3_e8267e.json).

| Flag | Δ €/day at K = 0.0087 / 0.02 / 0.028 | t at K = 0.02 | Ex-top-five €/day at K = 0.02 | Positive / negative months | Dev gate |
| --- | ---: | ---: | ---: | ---: | --- |
| [Weak-signal cut](../../runs/summary/20261129T034113Z_dev_nova_v3_241f80.json) | +1,084.19 / +1,085.35 / +1,086.16 | 1.04 | −758.11 | 2 / 0 | FAIL, NOISE |
| [Half-size midday buys](../../runs/summary/20261129T034253Z_dev_nova_v3_4c0e2b.json) | +946.53 / +949.87 / +952.24 | 2.26 | +58.28 | 2 / 0 | PASS |
| [F3 load](../../runs/summary/20261129T034142Z_dev_nova_v3_05371f.json) | −355.90 / −358.86 / −360.95 | −1.67 | −760.81 | 0 / 2 | FAIL, NOISE |
| [Restore strong-signal sizing](../../runs/summary/20261129T034158Z_dev_nova_v3_b7c98f.json) | −5,847.00 / −6,090.94 / −6,263.65 | −2.25 | −9,350.65 | 0 / 2 | FAIL, WORSE |
| [All four](../../runs/summary/20261129T034215Z_dev_nova_v3_2738e1.json) | −4,460.73 / −4,694.42 / −4,859.86 | −2.35 | −7,572.76 | 0 / 2 | FAIL, WORSE |

The standalone midday confirmation reproduced the gain entirely within 09–14 UTC. It cleared the harness dev gate and fell short of the live promotion threshold of t ≥ 2.5. The strong-sizing loss came predominantly from 15–23 UTC, at −€5,409.65/day in the primary impact scenario. The weak-signal cut lost money after removing its five largest winning days at every K.

## Round 2 result

The 60 MW study matched 480 complete delivery days from 2025-07-31 through 2026-11-22. The [reconstructed control](../../runs/summary/20261129T034048Z_dev_nova_v3_387684.json) averaged +€2,963.63 per day at K = 0.02.

| Flag | Δ €/day at K = 0.0087 / 0.02 / 0.028 | t at K = 0.02 | Ex-top-five €/day at K = 0.02 | Positive / negative months | Dev gate |
| --- | ---: | ---: | ---: | ---: | --- |
| [Weak-signal cut](../../runs/summary/20261129T034232Z_dev_nova_v3_e3ff0b.json) | −625.45 / −680.12 / −718.83 | −2.41 | −955.63 | 6 / 11 | FAIL, WORSE |
| [Half-size midday buys](../../runs/summary/20261129T034314Z_dev_nova_v3_c15b5a.json) | −552.81 / −548.77 / −545.91 | −3.14 | −688.12 | 5 / 12 | FAIL, WORSE |
| [F3 load](../../runs/summary/20261129T034354Z_dev_nova_v3_8e56e3.json) | +222.31 / +217.80 / +214.61 | 1.70 | +90.06 | 8 / 8 | PASS |
| [Restore strong-signal sizing](../../runs/summary/20261129T034437Z_dev_nova_v3_911272.json) | +395.96 / +366.25 / +345.22 | 2.29 | +212.98 | 10 / 7 | PASS |
| [All four](../../runs/summary/20261129T034517Z_dev_nova_v3_d1f444.json) | −344.40 / −416.47 / −467.48 | −1.24 | −736.01 | 6 / 11 | FAIL, NOISE |

The [standalone sizing eval](../../runs/summary/20261129T034622Z_dev_nova_v3_239cd8.json) and [standalone F3 eval](../../runs/summary/20261129T034535Z_dev_nova_v3_e37686.json) reproduced the Round 2 dev passes. The F3 confirmation carried the harness's `LIKELY WINNER'S CURSE` tag. Both effects reverse on the fresh Round 3 window and fall short of the live promotion threshold. Round 2 also shows that midday BUY attenuation must be evaluated for each market regime.

The all-flags-off configuration was identical to the pinned active strategy in [Round 2](../../runs/summary/20261129T034519Z_dev_bot_active_10fc58.json) and [Round 3](../../runs/summary/20261129T034442Z_dev_bot_active_fc90cf.json).

The pinned baseline predates upstream commits `6a07af4`, `72b19ae` and `9b3d97f`, which added the 0.025 sizing and 10–13 UTC BUY veto, the hourly shape adjustment, and the wind jump adjustment. The results apply to the 0.05 parent. The earlier change from 0.10 to 0.05 is recorded in `fb5181c`; its first effective writer round was outside the available process telemetry. No candidate qualified for a history sign check or live promotion.

## Expanded Round 3 weak-signal benchmark

The benchmark froze the original `<25 EUR/MWh` rule and `0.05` parent. The additional-data window starts the day after the prior study. The full window covers every complete Round 3 day indexed when the benchmark was pinned. All included hourly auctions passed accepted-book and fill reproduction. The overlapping days reproduce the original control and candidate scores exactly.

| UTC delivery dates | Days | Δ €/day at K = 0.0087 / 0.02 / 0.028 | t at K = 0.02 | Ex-top-five €/day at K = 0.02 | Positive / negative months | Dev gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [2027-02-24 through 2027-04-25](../../runs/summary/20261129T035559Z_dev_nova_v3_90e331.json) | 61 | −926.12 / −909.60 / −897.89 | −0.97 | −2,270.02 | 0 / 3 | FAIL, NOISE |
| [2026-11-23 through 2027-04-25](../../runs/summary/20261129T035603Z_dev_nova_v3_e734d5.json) | 154 | −170.17 / −168.58 / −167.45 | −0.28 | −758.82 | 2 / 4 | FAIL, NOISE |

The fresh-window loss was largest in 15–18 UTC at −€450.21/day at K = 0.02. The cutoff also lost in 06–08 and 09–14 UTC, on weekdays and on weekends. Fresh-window CVaR10 improved from −€40,030.37 to −€33,038.53 per day. The fresh and full windows agree on every shared day's score, with [fresh control](../../runs/summary/20261129T035532Z_dev_bot_active_110bdf.json) and [full control](../../runs/summary/20261129T035532Z_dev_bot_active_5fc826.json) evaluated independently. The expanded evidence supports leaving the global cutoff disabled on this parent.

To reproduce, use the same frozen setup with the official and feed snapshots through April 25. Set `SF_NOVA_R3_START` to `2027-02-24` for the additional days or `2026-11-23` for all Round 3, and `SF_NOVA_R3_STOP=2027-04-26` for both. Run the active control and the single `cut_weak` flag with separate paired baselines for each window.

## Reversing weak signals

The independent `flip_weak` flag negates final signals with `0 < |Ŝ| < 25 EUR/MWh` before the native ladder. The ladder prices the opposite side around the original DA center and uses that side's cap. Strong signals keep their usual side. The baseline is the same pinned `0.05` parent. Both windows reuse dev data from the expanded cutoff benchmark.

| Round 3 window | Days | Δ €/day at K = 0.0087 / 0.02 / 0.028 | t at K = 0.02 | Ex-top-five €/day at K = 0.02 | Positive / negative months | Dev gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [Feb 24 through Apr 25](../../runs/summary/20261129T035918Z_dev_nova_v3_fa57d5.json) | 61 | −2,018.81 / −2,047.00 / −2,066.96 | −1.10 | −4,908.34 | 0 / 3 | FAIL, NOISE |
| [Nov 23 through Apr 25](../../runs/summary/20261129T035918Z_dev_nova_v3_45fb5c.json) | 154 | −393.30 / −449.70 / −489.64 | −0.38 | −1,639.82 | 2 / 4 | FAIL, NOISE |

The two windows agree on every overlapping day's score. The largest loss on the 61-day panel came from 15–18 UTC at −€965.14/day. The flag-off replay was [identical to the active control](../../runs/summary/20261129T035936Z_dev_nova_v3_93f182.json). This rejects reversing the full weak-signal band on this parent and leaves other thresholds unevaluated.

## Lowering the cutoff to €13/MWh

The cutoff experiment kept the pinned `0.05` parent and changed the skip boundary from 25 to 13. The existing H13 pricing boundary set the level before replay. The primary window contains the next 29 settled 180 MW days, with all 696 hourly auctions passing accepted-book and fill reproduction. The prior window provides a direct comparison to the earlier €25 benchmark.

| Round 3 window | Days | Δ €/day at K = 0.0087 / 0.02 / 0.028 | t at K = 0.02 | Ex-top-five €/day at K = 0.02 | Positive / negative months | Dev gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [Apr 26 through May 24](../../runs/summary/20261129T040458Z_dev_nova_v3_adbad7.json) | 29 | −170.51 / −161.31 / −154.80 | −0.39 | −1,039.69 | 0 / 2 | FAIL, NOISE |
| [Nov 23 through Apr 25](../../runs/summary/20261129T040251Z_dev_nova_v3_4dd8f0.json) | 154 | −67.11 / −66.86 / −66.69 | −0.37 | −219.45 | 4 / 2 | FAIL, NOISE |

On the shared 154-day panel, the €13 rule lost €66.86/day versus the active control at K = 0.02, while the €25 rule lost €168.58/day. On the fresh panel the €13 rule was negative in each active hour block. The largest loss was 15–18 UTC at −€91.41/day. The [fresh control](../../runs/summary/20261129T040431Z_dev_bot_active_869963.json) is pinned to the same parent. The lower rule remains disabled.

To reproduce, set `cut_weak=true` and `weak_cutoff=13`. The default cutoff is 25 for earlier runs with `cut_weak=true`.
