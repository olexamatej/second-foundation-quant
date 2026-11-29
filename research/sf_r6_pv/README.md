# sf_r6_pv: provider skill-tilt overlay on Ŝ at 60 MW (research only, nothing deployed)

Read-only. No sf-* service touched, no orders, no API calls (all inputs already on disk).

## Prior work checked (not redone)
- **da-ref-live: finished, KILLED** (FINDINGS 2026-11-29). Overlay slope·(blend_DA_WEIGHTS − blend_live) at coef 1: +20.6 €/d, t 1.18, 6/307 days change, ex-top-5 −0.7 €/d. Run 2 (coef 3.87) was registered too. Not duplicated: this candidate does not model the auction's blend. It models which provider is *right* recently.
- **wrong-side-fix-online-refit / -local-replay: KILLED.** A full online ridge refit (hl 21/45 d, many coefficients) won only on Aug–Sep 2025 (in-sample regime). It lost everywhere else: 11-22..04-06 −754k, March −25k, archive. The hourly sign hit rate did not rise out of sample. Lesson: don't refit many coefficients on a recency window. This candidate fits **one scalar**. The provider weights come from a fixed rule (inverse recency MSE, fixed half-life), not from fitting to the spread.
- **live-provider-bias-regimes:** registered only (HYPOTHESIS, no result in FINDINGS). **wind_tail** (1 GW provider-envelope SELL veto): KILLED. **Provider revision agreement:** KILLED (t −1.37 in MW).
- **sf_r5_nh crowd-tax Ŝ_eff:** KILLED. Its re-clear infrastructure (`out/hours_base.pkl`, live H13 rebuild 91.6 % exact) is reused read-only here.

## Candidate (fixed before results)
For each tech τ ∈ {wind, solar, load}, hour h of delivery day D, there are four gate-outlook providers f_{τ,p}(h). On live data these come from the round data's `outlook`; on history from `outlook_hourly`.
- **Skill weights** w_{τ,p}(D) ∝ 1/MSE_{τ,p}(D). MSE is the exponentially weighted mean of (f − realised)², over all hours of delivery days ≤ D−2, with **half-life 14 d fixed a priori** (not tuned). D−2 is fully settled before the gate at D−1 12:00, so the weights are gate-legal.
- **Deviation** dev_τ = Σ_p w_{τ,p} f_{τ,p} − Σ_p DA_WEIGHTS_{τ,p} f_{τ,p} (MW). DA_WEIGHTS is the frozen auction blend in `bot/features.py`, which frozen v2 is built on.
- **Physical overlay** o = Σ_τ SPREAD_PER_MW_τ · dev_τ (€/MWh). The per-MW slopes are the frozen ones in `bot/features.py` (wind −0.0191, solar −0.0195, load +0.0211). This step has zero fitted parameters.
- **Ŝ_new = Ŝ_live + γ·o.** γ is the only fitted parameter. It is fitted walk-forward per test day D as the OLS coefficient on o in spread ~ 1 + Ŝ + o, over all hours 06–23 of days 2025-01-01..D−2. It is clipped to [0, 3] and needs ≥ 60 training days. **Primary = walk-forward γ.** Sensitivity = γ ≡ 1 (pure physical, 0 parameters).
- Book: live H13 ladder (WEAK_S 13 from 2026-01-26, before that 0 as logged), night 00–05 dropped. Re-cleared on the base curve (released curve minus our logged orders), `bot/_v2_backtest.clear_book`, with realised' = realised − K·(net_alt − net_act) for K ∈ {0.0087, 0.02, 0.028}. The engine and hours are the same as sf_r5_nh/evalc.py.

## Pre-registered decision rule (result → label; action is report-only in every case)
Windows: full 07-31..04-25; H1 / H2 = split at the median test day. Primary K = 0.02; all three K are reported.
1. **Tier L PASS** (live-only): full-window paired daily Δ t ≥ 2 at all three K, Δ > 0 on both halves, ex-top-5 > 0, and |corr(o, decoded crowd net)| < 0.3.
2. **History sign check (550 d, 2023-07..2024-12):** a fixed-price proxy, because there is no team-curve re-clear on history. Daily PnL of sign(Ŝ+γo)·60 MW·spread vs sign(Ŝ)·60 MW·spread, with Ŝ = out-of-sample v2 `research/overlay/hist_shat.parquet`, hours 06–23, and γ fitted walk-forward the same way starting 2023-01. Reported as t_hist.
3. **Tier A:** t_hist ≥ 2 AND live not worse AND ex-top-5 > 0. **Tier B:** same sign hist and live, z = (t_hist + t_live)/√2 ≥ 2, no half with t < −1, ex-top-5 reported.
4. **AGENTS gate:** live t ≥ 2.5, hist Δ ≥ 0, all three K positive, ex-top-5 > 0, months +/− reported. The history condition is only a proxy here, so a PASS would still need a harness re-clear.
5. If the γ≡1 physical version and the walk-forward version disagree in sign on the live full window, label it **fragile** whatever the t.
6. Otherwise (t < 2) → FAIL, with the sign recorded as a lead or not.

Results below this line were written after running.

## Verdict (by the pre-registered rule): FAIL on every tier. KILL as a 60 MW change. Not deployed.

The overlay shows a positive but non-significant live point estimate, carried by tails: Jan-22, Jan-11 and two August days hold more than the whole gain. Ex-top-5 is negative, and it loses in the H13 window (01-26..04-25). On history its sign is wrong. It is also **not uncrowded**: corr(o, decoded crowd net) = +0.36.

Run: `build.py` → `evalc.py` (`out_eval.txt`, 2 s). Re-clear: 253 days, 4484 hours, 07-31..04-25. Baseline H13 re-cleared +3.46k/d at K 0.02.

### Inputs check
- The round-data `outlook` equals the latest pre-gate provider run in `data/live_forecasts` (2025-11-15: 288 values, max |diff| 0.00 MW, gate D−1 12:00). Weights use realised data only through D−2. Gate-legal.
- The inverse-MSE (hl 14 d) skill weights are **almost equal**: 0.19–0.31 per provider in every quarter of 2025Q1..2026Q2. So the "skill blend" is in practice the equal-weight provider mean, and o is mostly (equal mean − DA_WEIGHTS blend). The wind DA_WEIGHTS put 0.664 on f1, so dev_wind ≈ "f2–f4 vs f1" (sd 573 MW live, 453 MW history).
- Walk-forward γ (live, from 2025-01) is stable at 0.47–0.64 over 07-31..04-25. On history the same fit gives **γ = 0** (clipped: the 2023–24 coefficient is ≤ 0).

### Re-clear: paired daily Δ vs live H13 (Ŝ_new − H13)
| arm | window | K 0.0087 | K 0.02 | K 0.028 | ex-top-5 (K 0.02) | months +/− |
|---|---|---|---|---|---|---|
| **wf γ (primary)** | full 07-31..04-25 (253 d) | +985/d t 1.22 | **+938/d t 1.16** | +904/d t 1.12 | **−50k (−203/d)** | 5/5 |
| | H1 07-31..12-13 (126 d) | +1037 t 1.02 | +999 t 0.98 | +972 t 0.96 | −53k | 4/2 |
| | H2 12-14..04-25 (127 d) | +933 t 0.74 | +877 t 0.70 | +837 t 0.67 | −121k | 2/3 |
| | H13 live era 01-26..04-25 (84 d) | | **−914 t −0.97** | | −154k | 0/4 |
| γ ≡ 1 physical | full | +1182 t 0.98 | +1076 t 0.90 | +1001 t 0.83 | −157k | 6/4 |
| | H1 / H2 | | +1778 t 1.09 / +380 t 0.22 | | −83k / −275k | |
| | H13 era | | −2547 t −1.74 | | −315k | 0/4 |

- Months, wf γ, K 0.02 (k€): Jul +1, Aug +95, Sep +44, Oct −3, Nov −40, Dec +44, **Jan +153**, Feb −32, Mar −18, Apr −6.
- Top-5 days: 01-22 +106k, 01-11 +55k, 08-19 +53k, 08-12 +42k, 01-17 +31k = 288k, more than the 237k total.
- wf γ flips 8.7 % of hours. On the flipped hours the new side is right **51.7 %** (γ≡1: 50.9 %), a coin flip. The gain is size-on-a-few-days, not a better sign.
- Both arms have the same sign, so pre-registered rule 5 ("fragile") is not triggered.

### History 550-d sign check (fixed-price proxy, 60 MW sign book, hours 06–23, 489 d)
| arm | Δ | t | ex-top-5 | months +/− |
|---|---|---|---|---|
| wf γ | −121/d | −0.65 | −148k | 4/6 (γ fits to 0, flips only 1.6 %) |
| γ ≡ 1 | −1359/d | **−1.87** | −1016k | 6/11 |
| same proxy on live 07-31.. (wf γ) | +998/d | +0.96 | −104k | 4/6 |

This confirms FINDINGS: provider-vs-DA information has the wrong sign or none in 2023–24, and only live 2025 likes it. A 2025-only edge, with H2 and the H13 era fading or negative, is the same signature as the killed online refit.

### Crowd correlation (07-31.., 06–23 UTC, n 4722)
- **corr(o, net) = +0.364**, corr(o, crowd ex-us) +0.372. For scale, corr(Ŝ, net) +0.768 and corr(o, Ŝ) +0.284.
- It is all wind: corr(dev_wind, net) −0.362; solar −0.05; load +0.06. The crowd's book leans the way the non-f1 wind providers lean. This composite is therefore **partly crowded**, which contradicts the "uncrowded deviations" premise at the composite level. The per-provider deviations in FINDINGS were measured one by one; the blend gap is what the crowd trades.
- corr(o, spread) +0.12; corr(o, spread − b·Ŝ) +0.096. The marginal signal exists hour by hour, but it does not survive the book's sign quantisation and the fills.

### Tiers / gate
- **Tier L:** FAIL. t 1.16 < 2, ex-top-5 < 0, |corr(o, net)| 0.36 > 0.3.
- **Tier B:** FAIL. History is negative (−0.65 / −1.87) while live is positive, so the signs disagree.
- **Tier A:** FAIL. **AGENTS gate:** FAIL (t < 2.5, history proxy negative, ex-top-5 < 0). All three K are positive on the full window but negative in the H13 era.

### What this closes / leaves open
- Closed: inverse-recency-MSE provider reweighting vs DA_WEIGHTS as a Ŝ overlay, with 1 parameter or 0. Equal-ish skill weights mean there is little to tilt, and what is left is crowded (wind) and history-negative.
- Not tested (would need new data, not more fitting): per-provider *bias* (level) correction rather than MSE weights. That is live-provider-bias-regimes, still only registered. It has the same history-flip risk.
