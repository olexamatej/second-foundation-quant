# sf_conf_size: when is Ŝ reliable, and does sizing or placing by reliability pay? (research only, nothing deployed)

**Verdict: no candidate passes Tier A or a clean Tier B. Keep the live book.**
- **Best sizing candidate: C6 adapt28, z 1.17.** It shrinks to m = 0.5 on hours where the structural part disagrees with Ŝ', but only while those hours' trailing settled edge is below break-even.
- **Best placement candidate: P1'' / F20, hist t 2.12.** It puts the full q on +20 when |Ŝ'| ≥ 20. It is borderline: positive on the p60 live re-clear (t 0.97), slightly negative on the 54 actual 60 MW days (t −0.20).
- **Main finding:** in late live (07-31+), Ŝ has almost no skill at any reliability level. Hit is 0.48 / 0.52 and corr is 0.03 / 0.06, against hist 0.60 / 0.30. Of all the gate-known features, only one separates good hours from bad ones in every window:
  - **ag_sstr**: does the structural (imbalance-model) part of Ŝ_v2 have the same sign as the final Ŝ'?
  - Its sizing value changes sign by regime. Before 07-31, disagreeing hours still earn more than the break-even edge, so shrinking them costs money.

## Setup
- **Panel** (`features.py`, `table.py`): 972 complete days. 549 are history (2023-07..2024-12, archive gate briefs). 423 are live (2025-01-01..2026-02-27), on rebuilt GET briefs (caches extended to 2026-02-28 via sf_r3/fetch.py).
- **Ŝ'** = Ŝ_v2r + v2rb drift (own history, K 0.5 / hl 10 / min 5 / cap 15) + thermal (live only), exactly as sf_r3. Archive `on` matches sf_r3's r3_arch_all to 0.0.
- **Ŝ decomposition**: `sstr` = β_struct·z(s_struct) inside v2's final ridge; `rest` = Ŝ_v2 − sstr; `ov` = lag-1 overlay; `drift`; `th`.
- **Other features**:
  - provider dispersion: v1 `*_disp`, std across forecaster_1..4 per tech, in GW
  - revision size: |solar_rev| + |wind_rev| + |load_rev|
  - residual load (rl) and thermal tightness
  - hour block and weekend
  - day coherence: |ΣŜ| / Σ|Ŝ|
  - gate-legal trailing skill: hit and edge over days D−2−k..D−2 for k 7/14/28, plus the same hour block over 28 d
  - trailing spread volatility (vol14)
- **Scoring**:
  - Live proxy = sf60_refit/vs_live.py: q = sgn·min(60, m·|Ŝ'|/0.039), pnl = q·spread − 0.02q².
  - History = 550-day gate engine, sf_r3/arch_eval.py style: DA-curve re-clear + self-impact 0.0195, live ladder strategy_v2rs.ladder (v2rs + H13), m applied through cap = min(60, m·|Ŝ|/2K). Base 8258.5k vs sf_r3 `on` 8259.2k ✓.
  - Actual fills: runs/live/pnl.jsonl per-hour fills, 130 v2rs days, scaled m·pnl (linear).
  - Placement: shadow_eval live re-clear (curves to 2025-09-03).
- **Training and OOS**: parameters (bins, OLS β, rule choice) are fit on hist + L12 (2025-01..07-30); L34 (07-31..latest) is OOS.
  - Caveat: the reliability table also prints L34, so the ag_sstr rule was chosen after L34 had been seen. Treat its L34 numbers as semi-OOS.

## Reliability table (excerpt; full table in `out.txt` / `reliability.csv`)
€/h = proxy pnl per hour at the live q. Hit = sign hit.

| feature / bin | hist hit | hist €/h | L12 hit | L12 €/h | L34 hit | L34 €/h |
|---|---|---|---|---|---|---|
| \|Ŝ'\| ≤ 4.7 | .517 | 10 | .475 | 10 | .491 | −29 |
| \|Ŝ'\| 4.7–9.8 | .554 | 222 | .531 | 101 | .485 | −183 |
| \|Ŝ'\| 9.8–16 | .596 | 542 | .561 | 348 | .497 | −66 |
| \|Ŝ'\| 16–25 | .627 | 818 | .622 | 844 | .489 | −81 |
| \|Ŝ'\| > 25 | .729 | 1639 | .680 | 1209 | .540 | 339 |
| **structural part disagrees** (ag_sstr 0, ~18 % of h) | .528 | 104 | .535 | 235 | .427 | **−618** |
| structural part agrees | .618 | 740 | .593 | 632 | .515 | 116 |
| lag1 overlay disagrees / agrees | .563 / .623 | 318 / 796 | .528 / .607 | 344 / 650 | .507 / .498 | 97 / −53 |
| drift disagrees / agrees | .576 / .619 | 460 / 733 | .544 / .602 | 362 / 656 | .541 / .473 | 210 / −145 |
| `rest` (non-structural v2) disagrees / agrees | .596 / .604 | 610 / 628 | .539 / .603 | 320 / 670 | .564 / .463 | 399 / −242 |
| provider dispersion lowest / highest quintile | .622 / .577 | 541 / 567 | .486 / .597 | 110 / 653 | .435 / .539 | −395 / 350 |
| hour block 00-05 / 10-15 | .638 / .562 | 614 / 588 | .556 / .603 | 349 / 722 | .452 / .542 | −365 / 298 |
| weekend / weekday | .605 / .600 | 601 / 630 | .575 / .585 | 464 / 590 | .485 / .507 | −117 / 46 |
| trailing 14-d hit lowest / highest quintile | .594 / .608 | 646 / 781 | .556 / .627 | 332 / 869 | .501 / — | −13 / — |
| day coherence = 1 (all hours one side) | .693 | 1335 | .655 | 1041 | .474 | 13 |

How to read it:
- **|Ŝ'|** is monotone in hist and L12. In L34 only |Ŝ'| > 25 still earns money. The 60 MW cap binds on about 90 % of hours, so the only lever is m < 1.
- **Shrinking pays only below break-even.** At q = 60, cutting to m = 0.5 is worth it only where the bucket's mean edge sgn·spread is below 0.02·60·1.5 = 1.8 €/MWh. In hist and L12 nearly every bucket is above that.
- **Trailing realised skill** (7/14/28 d, per block) does not predict next-day skill in history. Neither do dispersion, revision size, rl or tightness. Dispersion in particular flips sign between hist and live.
- **Late live inverts the component signs.** In L34, the hours where lag1, drift or the non-structural part *agree* with Ŝ' are the losers. Only the structural part stays right-signed.

## Candidates (Δ vs live book, paired daily)
| cand | rule | hist engine Δk (t, ex5) | live proxy Δk (t, ex5) | L12 t | L34 OOS Δk (t) | actual fills Δk (t), 07-31+ | z | A | B |
|---|---|---|---|---|---|---|---|---|---|
| C1 sdis50 | m 0.5 if structural disagrees | −5.8 (−0.18, −42) | +30 (0.81, −10) | −0.59 | +47 (1.90) | +72 (1.12), +89 (1.42) | 0.45 | ✗ | ✗ |
| C2 sdis0 | m 0 if disagrees | −370 (−1.62, −543) | +262 (0.99, −19) | −1.25 | +496 (2.71) | +143 (1.12) | −0.45 | ✗ | ✗ |
| C3 sdis25 | m 0.25 if disagrees | +22.5 (0.30, −58) | +87 (0.97, −7) | −0.86 | +143 (2.35) | +107 (1.12) | 0.90 | ✗ | ✗ |
| C4 frac | m = clip(.25 + 1.5·frac_str, .25, 1) | +7.3 (0.10, −73) | +77 (0.84, −18) | −0.90 | +137 (2.19) | +117 (0.89) | 0.66 | ✗ | ✗ |
| C5 olsq | OLS ê on all features (fit hist + L12), m = ê/(0.04 q0) | −34.7 (−0.42, −119) | −13 (−0.12, −126) | −1.49 | +109 (1.52) | −15 (−0.31) | −0.38 | ✗ | ✗ |
| **C6 adapt28** | C1 only while the trailing 28-d edge of disagreeing hours < 1.8 € (break-even, not fitted) | +9.2 (0.38, −24) | +37 (1.27, +2.7) | −0.39 | +45 (1.96) | +70 (1.14) | **1.17** | ✗ | ✗ |
| C6 adapt42 / 56 | same, k 42 / 56 | +12 (0.46) / −9 (−0.36) | +28 (0.96) / +35 (1.24) | | | | 1.00 / 0.62 | ✗ | ✗ |
| P1 agg | placement only: agreeing hours with \|Ŝ'\| ≥ 13 put full q at +20 | +77.9 (1.95, +33) | proxy-blind | | | | | ✗ | ✗ |
| P1' aggall (F13) | same, without the agreement condition | +77.9 (1.85, +33) | live re-clear: actual 60×10 54 d −733 €/d (t −1.28); p60 177 d −106 (t −0.48) | | | | <0 | ✗ | ✗ |
| **P1'' agg20 (F20)** | full q at +20 when \|Ŝ'\| ≥ 20 | +56.1 (**2.12**, +15.5) | live re-clear: p60 +155 €/d (t 0.97, drop5 −80); actual 60×10 −84 €/d (t −0.20) | | | | 2.18 (p60) / 1.36 (actual) | ✗ | borderline |
| P2 pass | disagreeing hours drop the +20 half | +20.5 (0.55, −20) | proxy-blind | | | | | ✗ | ✗ |
| C1+P1 | both | +72.2 (1.40, +25) | | | | | | ✗ | ✗ |

Actual fills by ag_sstr (pnl.jsonl):
- L4 (11-01+): disagreeing hours lost −461 €/h at 40 MW filled; agreeing hours made +135 €/h at 50 MW.
- L1 / L2 (20 MW era): disagreeing hours were +159 / +288 €/h, agreeing +1108 / +514 €/h.

## Tier verdicts
- **Sizing (C1–C6)**: all fail.
  - History says disagreeing hours still earn more than break-even, so hist t ≤ 0.46. Only late live, and the actual fills, say shrink (L34 t 1.9–2.7). The signs disagree across windows, so z ≤ 1.17.
  - The adaptive C6 is the principled fix, because its trigger is the break-even edge and is not fitted. It cuts the hist loss but is not significant anywhere.
  - What would make C6 pass: about 3–4 more months of the current regime with disagreeing hours staying negative. Live t would need to rise to about 2.5 with hist staying ≥ 0. Alternatively, a regime gate with hist t ≥ 2, which none of the trailing-skill features gives.
- **Placement**:
  - P1 / F13 fails: hist t 1.85–1.95, but the live re-clear is negative.
  - F20 is the best candidate overall: hist t 2.12, ex5 +15.5k. On the p60 projection Tier B nominally holds (same sign, z 2.18). On the 54 actual 60 MW/10 days it is −84 €/d (t −0.2), so "live not worse" fails on the real configuration and Tier A fails.
  - Thresholds 13 and 20 were both fixed before the live re-clear ran, but F20 was added after P1 failed in the history run. About 15 variants were tested in this study, so z 2.18 is weak.
  - Do not deploy. What would make F20 pass: live curves after 09-03 (not available, VM down) showing p60 and actual Δ ≥ 0, or a forward shadow over about 40 days at 60 MW.
- **Not repeated**: sf60_conf's σ̂-ratio, coherence (coh) and asym multipliers. Coherence shows up here only as a table row: in L34, coherent days no longer earn.

## Files
- `features.py`: per-hour gate features of Ŝ (live and archive modes) → /tmp/sfcs/{live,arch}.parquet.
- `table.py`: panel, drift, trailing skill, reliability table → /tmp/sfcs/panel.parquet, `reliability.csv`.
- `eval.py`: candidates on live proxy, hist engine and actual fills → `results.csv`.
- `live_p1.py`: shadow_eval live re-clear of F13 / F20 (`SF_SNAP=/tmp/sf60f/snap`) → `out_live/summary.csv`.
- `out.txt`: all printed output.

Run order:
1. `features.py live 2025-01-01 2026-02-28 /tmp/sfcs/live.parquet`
2. `features.py arch 2023-07-01 2025-01-01 /tmp/sfcs/arch.parquet`
3. `table.py`
4. `eval.py`
5. `live_p1.py`
