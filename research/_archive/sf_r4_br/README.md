# sf_r4_br: what broke Ŝ at 07-31? The teams' aggregate DA position now enters the realised price at 60 MW

Research only. Nothing was deployed, no orders were sent, no sf-* service was touched, and I made no API calls. Inputs: `/tmp/sfrefit` round data (outlook, realised fundamentals and market, 2025-01..2026-03), `data/shat_full.parquet` (traded-Ŝ chain), `research/sf_r4_cr/out/hours.parquet` (decoded team net per hour, 05-16..01-27) and the 2023–24 history frame.

Scripts, each writing an `out_*.txt`:
- `comp.py`: check 1.
- `live_frame.py` and `inputs.py`: checks 2 and 3.
- `teams.py`: realised-imbalance residual vs team net.
- `decomp.py`: edge decomposition.
- `cands.py`: Tier-L candidates and check 4.
- `lagcheck.py`: lag1 as a crowd signal.

`out/` is git-ignored.

## Root cause (one paragraph)
Ŝ did not break. It still predicts the **fundamentals spread** as well as before. What changed is the target: realised − DA now contains a term **−K·net_teams**, where K ≈ **0.029 €/MWh per MW** of all teams' net DA position. About 0.022 of that sits in the realised price, as unfilled team MW settled as system imbalance; the other ~0.007 is the DA move.
- At 20 MW the teams' net had sd ≈ 150 MW and moved 6.4 MW per € of Ŝ.
- At 60 MW it has sd ≈ 470–500 MW and moves **18–20 MW per € of Ŝ**, with corr(net, Ŝ) = 0.77.
- So the crowd, trading the same public signal as we do, gives back K·c1 ≈ 0.52–0.58 of every € of Ŝ edge. The pooled slope falls from ≈0.8 (fundamentals) to 0.10–0.26.
- The game docs predicted exactly this (`HACKATHON_DEEP_RESEARCH.md` §2: unfilled team MW are physical imbalance, k_real ≈ −0.0195/MW). It switched from small to dominant when the cap tripled.

## Evidence
**A. The realised-price mapping gained a noise term at 60 MW, and it is the team position.**
Spread ~ realised imbalances (solar, wind, load, thermal vs the DA view), `inputs.py`:
| period | c_solar | c_wind | c_load | c_th | R² | resid sd |
|---|---|---|---|---|---|---|
| hist 2023 / 2024 | −19.1 / −19.8 | −19.2 / −19.0 | 20.9 / 21.5 | −11.3 / −10.3 | 0.93 / 0.94 | 13.0 / 13.6 |
| 2025 Jan–Jun (20 MW) | −18.5 | −18.3 | 21.2 | −10.3 | 0.93 | 14.3 |
| Jul 1–30 (20 MW) | −20.1 | −18.7 | 22.1 | −13.2 | 0.93 | 15.8 |
| 60a 07-31..10-31 | −18.4 | −17.6 | 20.9 | −8.2 | **0.85** | **20.7** |
| 60b 11-01..01-25 | −17.1 | −16.3 | 20.1 | −10.2 | **0.86** | **20.0** |

- The coefficients did not change. That includes wind: the earlier "spread reacts 2× to wind" finding was about the *gate forecast error*, not this mapping.
- The monthly residual sd steps from 14–16 to 21 **in August 2025**, the first 60 MW month, and stays there.

Residual (spread − history-fitted mapping) regressed on decoded team net (`teams.py`):
| phase | sd net | hour b (€/GW) | t | R² hour | day-level R² | within-day b (t) | DA within-day b |
|---|---|---|---|---|---|---|---|
| 20 MW (05-16..07-30) | 165 | −24.0 | −11 | 0.06 | 0.40 | −5.7 (−1.8) | — |
| 60a | 467 | **−29.4** | −40 | **0.42** | **0.69** | −28.2 (−30) | +6.9 |
| 60b | 503 | **−29.8** | −45 | **0.49** | **0.78** | −26.1 (−29) | +5.6 |

- K is the same in every phase; only the size of the team position changed.
- sqrt(21² − 14.5²) ≈ 15 €/MWh of new residual sd, and 0.029 × 480 MW ≈ 14. That accounts for the whole added noise.
- The day-mean residual sd doubled (6.7 → 12.5–14.8), because the team position is mostly a day-level level bet.

**B. Against the crowd-cleaned target fund = spread + 0.029·net, Ŝ_final keeps its skill** (`decomp.py`):
| phase | corr(Ŝ, spread) | **corr(Ŝ, fund)** | b fund | edge \|Ŝ\| 10–25: spread / fund / crowd | edge 25+: spread / fund / crowd |
|---|---|---|---|---|---|
| 20 MW May16–Jun | 0.28 | 0.33 | 1.03 | +17.1 / +22.6 / −5.5 | +28.2 / +35.7 / −7.4 |
| 20 MW Jul | −0.05 | 0.00 | 0.02 | +8.8 / +13.6 / −4.8 | −14.1 / −7.6 / −6.5 |
| 60a | 0.03 | **0.22** | 0.68 | −0.2 / **+11.2** / −11.4 | +8.2 / **+23.9** / −15.6 |
| 60b | 0.11 | **0.30** | 0.78 | +2.8 / **+14.0** / −11.2 | +10.9 / **+27.3** / −16.3 |

Monthly corr(Ŝ, fund) at 60 MW is 0.23 / 0.25 / 0.14 / 0.21 / 0.41 / 0.16 (Aug–Jan), against 0.39 / 0.29 in May–Jun. The edge lost in the 10–25 bucket, +8..+14 → 0, matches the crowd term of −11 almost exactly.

**C. Component break (check 1, `comp.py`).** Every stage loses skill together, and the v2 core first:
| | Apr–Jun | Jul 1–30 | 60a | 60b |
|---|---|---|---|---|
| v2 core corr | 0.22 | 0.02 | 0.04 | 0.15 |
| v2r (+ lag1) corr | 0.23 | −0.04 | 0.04 | 0.11 |
| final corr | 0.23 | −0.05 | 0.03 | 0.11 |
| lag1 increment slope | +1.20 | −1.62 | +0.14 | −0.99 |
| drift increment slope | +1.01 | −3.77 | −2.61 | −2.52 |
| thermal increment slope | +1.79 | 0.05 | +2.36 | +2.73 |

- No single stage carries the break.
- Thermal is the only increment that kept its sign. Drift has been harmful since July.
- The best single breakpoint in daily proxy PnL is **07-02** (z 2.7); in within-day corr it is **07-18** (z 3.6, the same for v2 and final). The rolling 30-day corr fell from ≈0.2 in May–Jun to about 0 from late June.
- **July is a separate event.** It was still 20 MW, with a normal crowd term (−5), but the fundamentals skill itself was zero (corr(Ŝ, fund) 0.00). From 07-31 on the fundamentals skill came back (0.22–0.30) and the crowd term tripled. The 07-31 loss is crowd. The July loss is an unexplained one-month fundamentals miss; a Feb–Mar 2025 dip of the same kind recovered.

**D. Inputs and feeds (check 2).**
- Missingness is zero in every month.
- Monthly means of all outlook and realised fields are smooth: installed capacity drifts up, thermal_announced is stable, there is no unit or timezone jump.
- Provider − DA-blend biases move by ≤0.3 GW month to month, with no step at 07-31.
- DA and realised definitions are unchanged: the DA mapping on realised imbalances stays at R² ≈ 0.01–0.02, as in history.
- Git: no model change at the switch. The v2 model is a frozen 2023–24 fit (`_v2_core.training_arrays` is history-only). The only 60 MW-era config changes were lag1 off/on (10-09..10-29) and H13 (01-26).

**E. lag1 is a crowd signal** (`lagcheck.py`):
- At 60 MW the teams' net moves **24 MW per € of the lag1 increment**, compared with 18–21 per € of s_v2. At 20 MW those figures were 10 and 6.
- Against the fundamentals target, the lag1 increment still has slope +0.91 in 60a. Against the traded spread it has only +0.14.
- In 60b it is −0.11 on fund and −0.99 on spread. So in 60b lag1 is also weak on fundamentals; the crowd only makes it worse.
- **Do not flip lag1 on this.** The 60a evidence says the knob is fine on fundamentals and is mostly eaten by the crowd. Per prior paired tests the nolag1 episode (10-09..10-29) lost to the leaders.

## Check 4: target drift / refit (`cands.py`, PROXY q = clip(Ŝ/2K0, ±60)·spread, no re-clear)
- A spread-on-Ŝ ridge fitted per half gives slopes **0.10 (60a) and 0.19–0.22 (60b)**, against 0.68 in Jan–Jun. The coefficients change because the target now includes −K·net, and net is about 18·Ŝ.
- Refits out-of-sample: corr 0.03–0.09.
  - A→B proxy: +1.6k/d, t 0.24.
  - B→A proxy: +6.8k/d, t 1.79.
  - Both are in effect a level and intercept shift, and neither half reaches t 2. **FAIL Tier L.**

## Fix candidates (ranked), all on PROXY, live-only, so Tier L applies
Ŝ_eff = Ŝ − K·net_hat, where net_hat is a ridge of team net on gate-legal features fitted on the other half. The features are Ŝ, net(D−1, same hour) and daymean net(D−1) from the D−1 curve released at the gate, and recent_y12.

| # | candidate | A→B Δ €/d (t, ex5) | B→A Δ €/d (t, ex5) | Tier L |
|---|---|---|---|---|
| 1 | net~Ŝ+lag, K 0.029 | +2839 (0.84, +164k) | +4335 (**1.92**, +154k) | **FAIL**: both halves positive with ex5 > 0, but t < 2 |
| 2 | net~Ŝ, K 0.029 (a shrink plus a long intercept) | +1750 (0.63, +233k) | +3167 (1.61, +192k) | FAIL (t) |
| 3 | net~lag only (crowd persistence, orthogonal to Ŝ) | +1551 (0.56, −63k) | +3169 (1.69, −6k) | FAIL (t, ex5) |
| 4 | per-half spread refit (check 4) | +1571 (0.24) | +6765 (1.79) | FAIL |

- A K = 0.0145 variant is smaller and steadier: t 0.67 / 1.62.
- With **realised** net (`ORACLE`) the result is worse, B −5.6k/d. The realised net carries the informed part of the leaders' flow, which predicts fund positively. That is why sf_r4_cr found K ≈ 0 "with Ŝ as a control".
- Only the **gate-predictable** part of net, the consensus, should be subtracted.
- **Candidate #1 is the best lead: consistent sign, both ex5 > 0, but it fails Tier L on t.** It needs:
  1. a re-clear with the H13 book;
  2. a check that it is not just a long-intercept bet (flips 0.16, mostly small |Ŝ| hours towards long);
  3. more days. Curves after 01-27 would add the H13 period.
- **Structural implication.** Any public consensus signal is now taxed about 55%. The remaining edge has to come from signal the crowd does not trade: thermal increment (still positive), fundamentals skill above the crowd's, or fading predicted crowd overshoot. More weight on the consensus parts of Ŝ (lag1, the level) will not help.

## Correction to sf_r4_cr
- Crowd impact is **real and large**: K = −0.029/MW, t −40, identified against realised fundamentals.
- It is invisible in "spread ~ Ŝ + crowd" because the unexpected part of the crowd is informed, and the two effects cancel.
- cr's verdict that "fixed K WF doesn't pass" still holds. Its explanation, "crowd is not the cause", does not.

## Could not check
- The 60 MW rules text itself. I found no rule doc in the repo beyond `HACKATHON_DEEP_RESEARCH.md`, and I made no API reads.
- Hidden 1200 market buys and ambiguous steps are missing from the decoded net. Both attenuate K.
- Net after 01-27 (no curves), so the H13 window has n = 48 h.
- Any re-clear or H13-ladder PnL, and any history test: history has no teams, so Tier A/B cannot apply. Only Tier L does.
- The cause of the July 2025 fundamentals miss.
- note-mcp was down.
