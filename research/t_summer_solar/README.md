# t_summer_solar: a season-gated solar leg (SolAnom / p1dev) as an increment over the live book

Research only. Nothing in `bot/` changed, nothing deployed, no game API or VM call.

## Pre-registration (written 2026-11-29 before any re-clear or history result was computed)

Inputs at gate for delivery day D (all known by D-1 12:00 UTC):
- `dav(D,h)` = solar DA view in GW. This is the auction blend `DA_WEIGHTS["solar"]` of the providers' lead-1 runs (issued D-1 11:00).
- `p1(D,h)` = provider-1 lead-1 run, in GW.
- `m21(D,h)` = mean of `dav` over D-21..D-1, same hour (min 7 days). `q90` = the 0.9 quantile over the same window. D-1's dav is a pre-gate forecast for D-1, so it is legal at D's gate.

Legs, in MW at 180 MW (R2 60 MW days use 1/3 of the leg):
- **S8:** `active = q90 > 1 GW`; `q = clip(-8·(dav - m21), ±50)` where active, else 0.
- **S16:** as S8 but `-16`, clip ±100.
- **P:** `q = clip(-20·(p1 - dav), ±50)`.
- **SP:** `S8 + P`, clip ±100.

Season gate: delivery month 4–9 only. Winter is reported for information and is not part of the decision.

Execution: the leg is a separate market order added to the logged live book (`runs/live/pnl.jsonl`). It is clipped so that `q_own + leg` stays within the cap. Released curves are used with our book stripped, and the book plus the leg is re-cleared. Δ vs the re-cleared own book uses `q·(rt − k·(q − q_own) − cp)`, with k 0.02 primary and k 0.028 as a check.

Windows:
- summer 2026: 05-06..09-30, 60 MW, re-clear;
- summer 2027: 04-01..09-30, 180 MW, re-clear;
- newest 60 summer days: 2027-08-02..09-30;
- history 2023 and 2024 summers: standalone leg, linear proxy K 0.0195 and 0.03. There is no book, and dav comes from the archive lead-1 runs blended with DA_WEIGHTS.

Decision:
- This is a new leg, so **Tier A** applies: Δ > 0 in each of summer 2026, summer 2027 and the history summers; ex-top-5 > 0 in both re-clear summers; newest-60 > 0.
- Tier B (z = Σt/√n over the 3 eras ≥ 2) is reported, but on its own it does not justify switching the leg on.
- Placebo for anything that passes: day-permuted leg within summer, 200 draws.

Prior work: `research/reclear3_solarfade` (provider-mean vs D-15..D-2, all months) was HOLD after a July 2027 OOS loss (re-clear Δ −1.7k/d, t −1.1). The curves now reach 2027-12-19, so August and September 2027 are new out-of-sample data for that family.

## Results (k 0.02; k 0.028 gives the same conclusions, see `out_score.txt`)

Re-clear self-check: re-clearing OWN reproduces our fill in 99.8 % of 13,992 hours (2026-04-01..2027-12-19). The newest-60 window has 51 days with curves.

| config | summer 2026 60 MW (n148) | summer 2027 180 MW (n174) | newest-60 08-02..09-30 (n51) | history summers 2023+24 (n275, proxy) | z (3 eras) | verdict |
|---|---|---|---|---|---|---|
| **S8** | +273 t 1.64, ex5 +24, worst −10.5k | +835 t 1.26, ex5 +96, worst −33.1k | **−140 t −0.11, ex5 −1.7k** | +610 t 1.77 (2023 −260 t −0.6; 2024 +1,050 t 2.25) | **2.70** | Tier A FAIL, Tier B pass on paper → **HOLD** |
| S16 | +541 t 1.62, ex5 +45 | +1,466 t 1.13, ex5 +59 (k.028: −2) | −402 t −0.16, ex5 −3.5k | +1,180 t 1.71 | 2.57 | KILL (same t as S8, twice the tail) |
| P | +252 t 0.75, ex5 −212 | +674 t 0.51, ex5 −572, worst −77k | +1,605 t 0.69, ex5 −1.7k | −100 t −0.18 | 0.62 | KILL |
| SP | +579 t 1.27, ex5 −104 | +1,432 t 0.87, ex5 −87, worst −74k | +1,587 t 0.50, ex5 −2.7k | +470 t 0.58 | 1.57 | KILL |

S8 month means, 2027 Apr..Sep (k/d): +3.4 +0.6 +3.0 **−1.8** +0.9 **−1.7**. For 2026 May..Sep: +0.8 +0.5 −0.0 +0.1 +0.1.

Placebo for S8 (leg circularly shifted by 5..59 days, 19 shifts, re-clear on summer 2026+2027): real t +1.58 vs placebo median −0.79, max +1.14; 0/19 beat the real leg. The placebo mean is −322/d, so the timing carries information.

Season gate check. The ungated leg is informative for the gate rule, not for the decision:
- History 2023-24: S8 in winter is stronger than in summer (+1.15k t 4.6).
- R3 winter 26/27: +376 t 0.7.
- R3 Oct–Dec 2027: −1,453 t −1.8.
The months 4–9 gate is therefore not clearly supported, but switching the leg on year-round is worse on the newest R3 data.

S8 size at 180 MW in summer 2027: mean |leg| 5.2 MW over all hours. It is non-zero in 50 % of hours, peaking at about 14 MW at 11–13 UTC and zero at 19–04.

## Verdict: HOLD. Do not switch it on at game April 1.
- S8 is the only survivor. Its signal is real (placebo 0/19), but:
  - Tier A fails: newest-60 is negative with ex5 −1.7k, and history summer 2023 is negative.
  - This is a new leg, so Tier A applies.
  - The July and September 2027 losses repeat the July 2027 OOS failure of `reclear3_solarfade`, a near-identical signal.
- Tier B (z 2.70) passes on paper only. The edge is about +0.3k/d at 60 MW and +0.8k/d at 180 MW, it is concentrated in April and June, and ex5 is about 0.

Exact rule if the user approves the Tier B route anyway (not applied):
- `SOLAR_ANOM_GAIN = 8.0` (MW per GW), `SOLAR_ANOM_CAP = 50.0`, delivery months 4–9 only.
- Per hour h of D: `anom = dav(D,h) − mean(dav(D−21..D−1, h))`, active only if `quantile0.9(dav(D−21..D−1, h)) > 1 GW`.
- `q += clip(−8·anom_GW, ±50)` MW, added after the book and before the ±180 cap. It goes in as a separate market-order leg, because re-clear was measured that way.
- Rollback: `SOLAR_ANOM_GAIN = 0.0`.
